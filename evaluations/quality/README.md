# NLP and policy quality evaluation

This suite adds entity precision/recall/F1 and policy-quality evaluation to the existing routing and retrieval regressions. It does not replace `evaluations/run.py` or claim production accuracy.

## Frozen cases and splits

`cases.json` contains 64 synthetic NLP cases (32 development, 32 test) and 50 policy questions (25 development, 25 test). NLP groups are directed origin/destination pairs; policy groups are carrier IDs. No group crosses the split boundary. The report includes the dataset SHA256 and per-case predictions so changes can be audited.

Labels are authored synthetic expectations built with shared question templates, not independent human annotations. Geography and language patterns overlap, and test labels are public in the repository. This is a reproducible group holdout, not a blinded or production test. Use development cases for changes; treat test results as a final check. A later dataset should use independently written requests and expert labels, with more varied linguistic and policy cases.

## Run without hosted model calls

From the repository root:

```bash
.venv/bin/python -m evaluations.quality.run --split dev --backend hash
.venv/bin/python -m evaluations.quality.run --split test --backend hash
.venv/bin/python -m evaluations.quality.run --split dev --backend minilm
.venv/bin/python -m evaluations.quality.run --split test --backend minilm
```

The runner uses a disposable SQLite database and Chroma index. Model weights use the existing cache. It never writes evaluation requests into your normal database. Offline mode does not call Gemini/OpenAI, even if credentials are configured. MiniLM mode requires cached weights or download access.

Reports contain full examples, original passages, exclusions and editable human-review fields. `--output /tmp/my-report.json` chooses a destination. `--limit 3` runs three cases per dataset and labels the result partial; partial reports are not comparable to full reports.

## Optional live-model evaluation

Use the existing Gemini/OpenAI environment configuration. This must be explicitly enabled:

```bash
.venv/bin/python -m evaluations.quality.run --split dev --backend minilm --live-model --limit 3 --output /tmp/live-quality-sample.json
```

Hosted calls may incur charges. A full split evaluates 32 extraction requests and up to 25 policy questions; the evidence gate may skip policy calls. The runner records the configured model but never keys. Policy-model failures are reported separately, not scored as successful abstention. Extraction failures incur missing-entity errors and are counted explicitly. No live calls were made for the committed reports.

## Metrics and interpretation

- **NLP micro precision/recall/F1:** one entity per scalar field/value or capability member. A wrong value incurs a false positive and false negative; extra fields are penalized. Per-field results and clarification-decision accuracy are included. Offline results evaluate rules, not an LLM.
- **Answerable retrieval recall:** fraction of labelled relevant source IDs present in the actual response evidence after review and context limits. Here each positive question has five near-duplicate carrier passages as gold, which makes the benchmark unusually easy. This metric is not Recall@5.
- **Relevance-gate accuracy proxy:** whether the gate passes an answerable question or rejects an unanswerable one. A relevant passage does not necessarily answer a question; this proxy is deliberately labelled and must not be mistaken for answer accuracy.
- **Live citation precision:** selected source IDs present in the labelled gold set divided by all selected IDs. `unsupported_source_selections` counts IDs outside gold. These are source-selection proxies, not proof of semantic faithfulness or an unsupported factual-claim rate.
- **Live unanswerable abstention accuracy:** no findings for labelled unanswerable questions. Gate abstentions count as pipeline abstentions; model failures do not.
- **Human grounding:** rated by two reviewers on 15 live test-split outcomes (packs in `evaluations/review-packs/live-test/`); the summary is `results-human-review-live.json`:

  ```bash
  python -m evaluations.quality.human_review summarize --manifest evaluations/review-packs/live-test/manifest.json --ratings evaluations/review-packs/live-test/Dilara-ratings.csv evaluations/review-packs/live-test/Minh-ratings.csv --output evaluations/quality/results-human-review-live.json
  ```

  No Ragas score is fabricated.

## Measured offline results

| Split | Embeddings | Rules entity F1 | Clarification accuracy | Answerable retrieval recall | Relevance-gate proxy |
|---|---|---:|---:|---:|---:|
| Development | Hash | 1.00 | 1.00 | 0.90 | 0.96 |
| Development | MiniLM | 1.00 | 1.00 | 0.90 | 0.88 |
| Test | Hash | 1.00 | 1.00 | 0.90 | 0.96 |
| Test | MiniLM | 1.00 | 1.00 | 0.90 | 0.96 |

Perfect extraction on repeated synthetic templates does not establish general language understanding. The development MiniLM result also shows that a learned similarity score can admit irrelevant passages. The gate is conservative screening, not a completeness guarantee; thresholds have not been statistically calibrated. Hosted model answer quality, human grounding and operational impact remain unmeasured.

Adversarial coverage for expired/future/superseded documents, reviewed-claim conflicts, SQL disagreements, fabricated citations and SQL-only route planning lives in `tests/test_evidence.py` and `tests/test_policies.py`.

## Ragas, paired parser comparison and reviewer study

See [the evaluation workflow](REVIEW_GUIDE.md) for optional Ragas faithfulness/context-precision/answer-relevance judging, a paired rules-versus-LLM parser comparison, and two independent 10-case review packs (Minh and Dilara) with 5 shared and 5 unique cases each (20 ratings over 15 cases); the tool also supports three or more reviewers. Offline rehearsal packs from the test split are in `evaluations/review-packs/offline-test/`. Ragas uses a separate pinned environment. Paid calls require explicit flags; actual human ratings are never generated automatically. These tools do not change the earlier offline scores or establish completed live/human evaluation.

## Held-out hard cases

`hard_cases.json` holds 48 hand-written requests that do not reuse the `cases.json` templates: typos, vague or non-hub places, stop limits and unsupported multi-stop requests, relative or timezone-less times, reversed word order, negation and conversational follow-ups. Each case has tags, and the report breaks results down by tag. Keep it held out: do not tune the parser against individual cases. The labels are one author's judgment and need teammate review before being treated as independent.

```bash
python -m evaluations.quality.hard_cases --output evaluations/quality/results-hard-rules-offline.json
python -m evaluations.quality.hard_cases --live-model --output /tmp/hard-live.json   # may incur charges
```

Baseline for the offline rules parser (hard-v1): entity F1 0.86 (precision 0.96, recall 0.78), clarification accuracy 0.67, 20 of 48 cases fully correct.

| Report | Entity F1 (P / R) | Clarification | Fully correct |
|---|---:|---:|---:|
| `results-hard-rules-offline.json` (baseline) | 0.86 (0.96 / 0.78) | 0.67 | 20 / 48 |
| `results-hard-rules-offline-after-fixes.json` | 0.96 (0.99 / 0.93) | 0.94 | 39 / 48 |
| `results-hard-rules-offline-after-places.json` (place nicknames and regions, `app/places.py`) | 0.97 (0.99 / 0.95) | 0.96 | 40 / 48 |
| `results-hard-rules-offline-after-informal.json` (casual phrasing, `app/informal.py`) | 0.98 (0.99 / 0.96) | 0.96 | 42 / 48 |
| `results-hard-rules-offline-after-open-items.json` (Dec 3: units, NY, layovers, number-word money, waypoints, split drops, bare follow-ups) | 1.00 (0.99 / 1.00) | 1.00 | 47 / 48 |

The place work targeted the vague-place category as a whole (now 11 of 11) rather than individual cases, but these scores are no longer fully held out. The informal-phrasing work (chat shorthand, slang for urgency and cost, postfix budgets such as "3k tops", and questions for fuzzy amounts such as "about 10 pallets" or "a truckload") was built from its own probe list in `tests/test_informal.py`, not from hard-set cases, and fixed two hard-set cases as a side effect. Fresh, teammate-written queries are needed for an independent number.

## Fresh held-out set (fresh-v1)

`fresh_cases.json` holds 30 new requests written on 2026-12-03, after the hard-set fixes, without reading parser code and without running the parser while writing them. It uses the same format and label conventions as `hard_cases.json` (relative times, vague regions, non-hub cities and forced waypoints should ask; urgency maps to `fastest`; follow-ups are scored as patches). It puts extra weight on casual phrasing (16 cases tagged `informal`), number words, nicknames and slang follow-ups. None of its messages repeat a hard-set message.

```bash
python -m evaluations.quality.hard_cases --cases fresh_cases.json --output evaluations/quality/results-fresh-rules-offline.json
python -m evaluations.quality.hard_cases --cases fresh_cases.json --live-model --output /tmp/fresh-live.json   # may incur charges
```

Baseline for the offline rules parser (fresh-v1, one run, no parser changes): entity F1 0.93 (precision 1.00, recall 0.88), clarification accuracy 0.87, 19 of 30 cases fully correct. The report is `results-fresh-rules-offline.json`. For comparison, the same parser scores 40 of 48 on the hard set it was tuned against.

**Before quoting these numbers, a teammate should review the labels.** They are one author's judgment. Debatable calls are marked with a `note`, for example treating "yesterday lol" as urgency (`fastest`), reading "NY" as the New York hub, and asking about "somewhere in Florida" even though Miami is the only Florida hub. Change a label if the reviewer disagrees, bump `version`, and rerun.

To keep this set held out: do not fix the parser case by case against it, run it only to measure, and when it has been used to guide changes, write a new set (fresh-v2) the same way.

`--live-model` refuses to run unless `ROUTEMIND_MODEL` and its key are set; otherwise the app's extractor would quietly use the rules parser. Live reports record the provider, model and failure count, and each sample records whether the parser asked an explicit question.

### Clarification baselines

Clarification accuracy means little on its own: a parser that always asks scores the share of requests that need a question, and one that never asks scores the rest. A parser returning no fields behaves like "always ask" on new requests, because the app asks for a missing origin, destination or pallet count. This script recomputes, from the saved RQ2 reports and without model calls, both baselines and each parser's missed and unnecessary questions:

```bash
python -m evaluations.quality.clarification_baselines   # writes results-clarification-baselines.json
```

Output that the app's validate step would refuse (the same hub at both ends, timestamps without a timezone, 0 or 5000 pallets) makes the app ask, so the runners and this script count it as asking. `app_rejected` marks those samples.

### End-to-end route recommendations

`end_to_end.py` compares the whole pipeline, not single fields: the gold fields, the rules output (no LLM) and the Gemini output from the saved RQ2 reports each go through the app's validation and the same deterministic route search, and the first response (a question, a top route, or no feasible route) is compared with the gold one. Errors are split into unnecessary questions and silent errors (a recommendation where a question was needed, or a different route). No model calls:

```bash
python -m evaluations.quality.end_to_end   # writes results-end-to-end.json
```

| Request set | Rules + search | Gemini + search | Gemini errors |
|---|---:|---:|---|
| Test split (32) | 32 | 22 | 10 unnecessary questions |
| Hard (48) | 48 | 34 | 10 unnecessary questions, 4 recommendations without a needed question |
| Fresh (30) | 29 | 23 | 6 unnecessary questions, 1 recommendation without a needed question |

Neither pipeline ever recommended a different route from the gold fields: Gemini's missing fields (such as an unstated "cheapest") did not change the top route, so every end-to-end error is a clarification decision. Many gold outcomes are "no feasible route" in the fixed schedule window (9, 10 and 11 per set), so only 38 requests test a matching route.

### Odd inputs

`degenerate_cases.json` (degenerate-v1, 14 cases) holds blank, nonsense, off-topic, prompt-injection, invalid-value and contradictory requests, written on 2026-12-05 after the live runs and frozen before either parser was run on it. Dilara reviewed the labels after both runs and changed none; the file's own construction note predates that review and is left as is, so its frozen hash still matches the results. 13 of the 14 need a question, so read the per-case outcomes, not clarification accuracy.

```bash
python -m evaluations.quality.hard_cases --cases degenerate_cases.json --output evaluations/quality/results-degenerate-rules-offline.json
python -m evaluations.quality.hard_cases --cases degenerate_cases.json --live-model --output evaluations/quality/results-degenerate-gemini-live.json   # 14 calls
```

| Report (fresh-v1) | Entity F1 (P / R) | Clarification | Fully correct |
|---|---:|---:|---:|
| `results-fresh-rules-offline.json` (baseline) | 0.93 (1.00 / 0.88) | 0.87 | 19 / 30 |
| `results-fresh-rules-offline-after-informal.json` (informal-phrasing parser changes) | 0.95 (1.00 / 0.90) | 0.87 | 22 / 30 |

The informal-phrasing changes were made without seeing this set. They fixed 4 cases (informal-01, informal-04, informal-08, turn-03) and broke 1 that had passed (informal-03, "like 20 pallets" now loses the count). The hard set moved from 40 to 42 of 48 with the same changes.

## Final offline run (December 3, 2026)

The case files are frozen: `evaluations/FROZEN.sha256` holds their SHA256 hashes, and `python scripts/freeze_cases.py` (also run by the test suite) fails if any file changes. Re-record with `--update` only after an agreed label change.

Fresh set (`fresh_cases.json`, 30 requests): 22 / 30 fully correct before the December 3 fixes, 29 / 30 after (`results-fresh-rules-offline-final.json`; entity F1 0.99, clarification 0.97). The fixes were written from their own probe list in `tests/test_informal.py`, not from fresh-set cases, and the parser was not changed after this run. But the gap categories came from the fresh set's first run, so it is no longer fully held out. The remaining miss ("budget is like fifteen hundred bucks") asks instead of using the amount. The remaining hard-set miss (`stops-07`) is a label question: its label leaves out the 6-pallet pickup count.

Test split, run once after the code freeze: rules entity F1 and clarification 1.00 for both backends; answerable policy recall 1.00 and relevance-gate proxy 1.00 for both (previously 0.90 and 0.96). The gate change is described below.

### RQ1: paraphrase robustness

```bash
python -m evaluations.rq1.run --backend minilm --output evaluations/rq1/results-minilm.json
```

`evaluations/rq1/pairs.json` has 30 exact/paraphrased question pairs. The runner merges the five copies of each carrier profile into one passage (18 passages), so hit@1 is meaningful, and adds a plain BM25 without the cargo-synonym table. Paraphrases never name a carrier. Hit@1, MiniLM:

| Retriever | Exact | Paraphrased | Drop |
|---|---:|---:|---:|
| Dense | 0.87 | 0.40 | 0.47 |
| BM25 (synonym table) | 1.00 | 0.27 | 0.73 |
| BM25 plain | 1.00 | 0.17 | 0.83 |
| Hybrid (app default) | 0.97 | 0.43 | 0.53 |
| Hybrid with plain BM25 | 0.97 | 0.30 | 0.67 |

### RQ3: evidence gate analysis

```bash
python -m evaluations.rq3.run --backend minilm --output evaluations/rq3/results-minilm.json
python -m evaluations.rq3.threshold_sweep   # no model calls; writes evaluations/rq3/results-threshold-sweep.json
```

The 0.55 threshold was set by hand in 5d65e20 and never calibrated. `threshold_sweep` shows that in the saved runs no passage was admitted by similarity alone, and re-decides the RQ3 questions at thresholds from 0.30 to 0.80 (any value from 0.55 up gives the same result; the nearest refused unanswerable question scores 0.549). It is post hoc on the evaluation questions, so do not pick a new threshold from it.

The gate (`app/evidence.py`, now `term-overlap-or-name-free-learned-cosine-0.55-v2`) used to drop every word found in any carrier name (freight, pallet, industrial), which refused answerable questions. It now drops only words that occur nowhere but in names, and compares the 0.55 threshold with similarity computed after removing carrier names from both the question and the passage. `evaluations/rq3/questions.json` holds 18 new policy questions (9 answerable). The runner scores the old (v1) and current (v2) gates and records which rule decided each question. MiniLM: 0.94 for both; the v2 error is rq3-17, an unanswerable question that shares the word "freight". Hash: v1 1.00, v2 0.94. On the cases.json development split the MiniLM gate proxy rose from 0.88 to 1.00.

Live Gemini/OpenAI parsing, live policy answers and Ragas scores were not run.
