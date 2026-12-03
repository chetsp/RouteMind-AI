"""RQ1: does retrieval hold up when a question is paraphrased instead of copying passage wording?

Builds a deduplicated corpus from app/seed.py (the five near-identical "service note" copies of
each carrier profile merged into one passage, plus the 4 handling and 4 planning-case passages),
then scores 30 exact/paraphrased question pairs with five retrievers:

  dense         MiniLM (or hash) cosine similarity
  bm25          BM25 over the app tokenizer, which maps cargo synonyms to capability names
  bm25-plain    BM25 without that mapping (ablation: how much the synonym table helps)
  hybrid        reciprocal-rank fusion of dense + bm25 (the app's default)
  hybrid-plain  reciprocal-rank fusion of dense + bm25-plain

Metrics per retriever and question form: hit@1, hit@3 (any gold passage in the top k) and MRR,
plus the paraphrase drop (exact minus paraphrased). Offline only: no hosted model calls.

    python -m evaluations.rq1.run [--backend minilm|hash] [--output evaluations/rq1/results-minilm.json]
"""
import argparse
import hashlib
import json
import math
import os
import re
import statistics
from collections import Counter
from pathlib import Path

from app import seed
from app.rag import hash_vector, tokens

ROOT = Path(__file__).parent
REPO = ROOT.parent.parent
MODES = ["dense", "bm25", "bm25-plain", "hybrid", "hybrid-plain"]


def merged_corpus():
    """One passage per carrier instead of five copies, with the same wording the app indexes."""
    docs = [{"id": f"profile-{i}", "text": f"SYNTHETIC. {name}. {desc} Schedules, capacity and eligibility must be verified in the structured network."}
            for i, name, _, _, desc in seed.PROFILES]
    for index, cap in enumerate(["fragile", "secure", "refrigerated", "hazmat"]):
        docs.append({"id": f"handling-{cap}", "text": f"SYNTHETIC authored guidance: {cap} cargo requires an explicit {cap} capability flag. Each transfer requires the hub buffer. Descriptive similarity does not establish eligibility."})
        docs.append({"id": f"case-{index+1:03}", "text": f"SYNTHETIC planning case: {cap} cargo was routed only on verified {cap} carriers. Compare capacity and deadlines; minimize transfers only after the requested primary objective."})
    return docs


def plain_tokens(text):
    return re.findall(r"[a-z0-9]+", text.lower())


class BM25:
    def __init__(self, docs, tokenize):
        self.tokenize = tokenize
        self.docs = {d["id"]: Counter(tokenize(d["text"])) for d in docs}
        self.avg = sum(sum(c.values()) for c in self.docs.values()) / len(self.docs)

    def rank(self, query):
        n, scores = len(self.docs), {}
        for ident, counts in self.docs.items():
            score = 0.0
            for word in set(self.tokenize(query)):
                df = sum(word in c for c in self.docs.values())
                idf = math.log(1 + (n - df + .5) / (df + .5))
                tf = counts[word]
                score += idf * tf * 2.5 / (tf + 1.5 * (.25 + .75 * sum(counts.values()) / self.avg))
            scores[ident] = score
        return [i for i, s in sorted(scores.items(), key=lambda x: (-x[1], x[0])) if s > 0]


def embedder(backend):
    if backend == "hash":
        return hash_vector, "normalized-feature-hash-v2-384"
    from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2
    onnx = ONNXMiniLM_L6_V2(preferred_providers=["CPUExecutionProvider"])
    onnx.DOWNLOAD_PATH = Path(os.getenv("MODEL_CACHE_DIR", str(REPO / ".data" / "models"))) / "all-MiniLM-L6-v2"
    return (lambda text: onnx([text])[0].tolist()), "chroma-onnx-all-MiniLM-L6-v2-" + onnx._MODEL_SHA256[:12]


def rrf(*rankings):
    scores = Counter()
    for ranking in rankings:
        for rank, ident in enumerate(ranking, 1):
            scores[ident] += 1 / (60 + rank)
    return sorted(scores, key=lambda i: (-scores[i], i))


def run(backend="minilm", output=None):
    raw = (ROOT / "pairs.json").read_bytes()
    pairs = json.loads(raw)["pairs"]
    docs = merged_corpus()
    embed, model_version = embedder(backend)
    vectors = {d["id"]: embed(d["text"]) for d in docs}
    bm25, plain = BM25(docs, tokens), BM25(docs, plain_tokens)

    def dense(query):
        q = embed(query)
        sims = {i: sum(a * b for a, b in zip(q, v)) for i, v in vectors.items()}
        return sorted(sims, key=lambda i: (-sims[i], i))

    def rank(mode, query):
        if mode == "dense": return dense(query)
        if mode == "bm25": return bm25.rank(query)
        if mode == "bm25-plain": return plain.rank(query)
        if mode == "hybrid": return rrf(dense(query), bm25.rank(query))
        return rrf(dense(query), plain.rank(query))

    results, samples = {}, []
    for mode in MODES:
        per_form = {}
        for form in ("exact", "paraphrase"):
            hit1, hit3, rr = [], [], []
            for pair in pairs:
                ranked = rank(mode, pair[form])
                gold = set(pair["gold_source_ids"])
                first = next((k for k, i in enumerate(ranked, 1) if i in gold), None)
                hit1.append(first == 1)
                hit3.append(bool(first and first <= 3))
                rr.append(1 / first if first else 0)
                samples.append({"mode": mode, "form": form, "id": pair["id"], "question": pair[form],
                                "gold": sorted(gold), "top3": ranked[:3], "first_gold_rank": first})
            per_form[form] = {"hit_at_1": round(statistics.mean(hit1), 4), "hit_at_3": round(statistics.mean(hit3), 4),
                              "mrr": round(statistics.mean(rr), 4)}
        per_form["paraphrase_drop_hit_at_1"] = round(per_form["exact"]["hit_at_1"] - per_form["paraphrase"]["hit_at_1"], 4)
        per_form["paraphrase_drop_mrr"] = round(per_form["exact"]["mrr"] - per_form["paraphrase"]["mrr"], 4)
        results[mode] = per_form
    report = {"dataset_version": json.loads(raw)["version"], "dataset_sha256": hashlib.sha256(raw).hexdigest(),
              "pairs": len(pairs), "corpus_passages": len(docs), "embedding_model": model_version,
              "results": results, "samples": samples,
              "limitations": ["Synthetic corpus of 18 short passages; scores are not production retrieval accuracy.",
                              "Questions and gold sets were drafted by one author and need teammate review.",
                              "Paraphrases avoid carrier names, so BM25 cannot win by matching a name."]}
    print(f"RQ1 paraphrase robustness ({len(pairs)} pairs, {len(docs)} passages, {model_version})")
    print(f"{'mode':13} {'exact h@1':>9} {'para h@1':>9} {'drop':>6} {'exact MRR':>10} {'para MRR':>9}")
    for mode, r in results.items():
        print(f"{mode:13} {r['exact']['hit_at_1']:9.2f} {r['paraphrase']['hit_at_1']:9.2f} {r['paraphrase_drop_hit_at_1']:6.2f} "
              f"{r['exact']['mrr']:10.2f} {r['paraphrase']['mrr']:9.2f}")
    if output:
        Path(output).write_text(json.dumps(report, indent=1) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--backend", choices=["minilm", "hash"], default="minilm")
    parser.add_argument("--output")
    args = parser.parse_args()
    run(args.backend, args.output)
