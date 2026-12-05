"""Graded Ragas scoring of the saved live answers: 1-5 rubric scores and embedding answer relevancy.

The binary and ratio metrics in ragas_review.py gave every answer 1.0. This scorer re-judges
the same saved answers, generating nothing new, with metrics that have room to differ. The
design was fixed before any judge call, and the scoring is run once:

  answers    the 9 scored test-split answers (results-test-minilm-live.json) and the 16 answers of
             the RQ3 comparison (8 app, 8 free-form baseline; rq3/ragas-compare-answers.json),
             each built exactly as for the earlier Ragas runs
  rubrics    Ragas RubricsScore, one per human-review criterion (relevance, grounding,
             completeness, clarity), scored 1-5 with the anchors of REVIEW_GUIDE.md
             (1 very poor, 3 mixed, 5 excellent; 2 and 4 lie between them)
  relevancy  Ragas ResponseRelevancy: the judge writes questions the response would answer, and
             their embedding similarity to the real question is averaged (0-1, strictness 3)
  judge      the same judge as before; embeddings from the named Gemini embedding model

    .venv-ragas python -m evaluations.quality.ragas_graded --allow-paid-judge \\
        --judge-model gemini-3.1-pro-preview --embedding-model models/gemini-embedding-001

Without --allow-paid-judge it only builds the rows and constructs the metrics (no calls).
"""
import argparse
import hashlib
import json
import os
from pathlib import Path

from evaluations.quality.ragas_review import clean, prepare

ROOT = Path(__file__).parent
REPO = ROOT.parent.parent
TEST_REPORT = ROOT / 'results-test-minilm-live.json'
COMPARE_ANSWERS = REPO / 'evaluations' / 'rq3' / 'ragas-compare-answers.json'
OUTPUT = ROOT / 'results-ragas-graded-live.json'

ANCHORS = {  # criterion: (1 very poor, 3 mixed, 5 excellent), from REVIEW_GUIDE.md
    'relevance': ('does not address the question', 'addresses part of the question',
                  'directly addresses the need or clearly explains why it cannot'),
    'grounding': ('makes important claims that the retrieved contexts do not support',
                  'makes some claims whose support in the retrieved contexts is unclear',
                  'makes only claims traceable to applicable retrieved contexts'),
    'completeness': ('misses essential parts of the question', 'covers some parts and leaves gaps unclear',
                     'covers the requested parts and explicitly identifies missing details'),
    'clarity': ('is confusing or misleading', 'is understandable but its qualifications are unclear',
                'is clear, concise and appropriately qualified'),
}
CRITERIA = list(ANCHORS)
METRICS = [f'rubric_{c}' for c in CRITERIA] + ['response_relevancy']


def rubric(criterion):
    poor, mixed, excellent = ANCHORS[criterion]
    name = criterion.capitalize()
    return {'score1_description': f'{name} is very poor: the response {poor}.',
            'score2_description': f'{name} is poor: between very poor (1) and mixed (3).',
            'score3_description': f'{name} is mixed: the response {mixed}.',
            'score4_description': f'{name} is good: between mixed (3) and excellent (5).',
            'score5_description': f'{name} is excellent: the response {excellent}.'}


def collect():
    """The same rows the earlier Ragas runs scored, tagged by answer set and system."""
    from evaluations.rq3.ragas_compare import build_rows
    sources, rows = {}, []
    raw = TEST_REPORT.read_bytes()
    sources['test_split'] = {'file': str(TEST_REPORT.relative_to(REPO)).replace('\\', '/'), 'sha256': hashlib.sha256(raw).hexdigest()}
    test_rows, _ = prepare(json.loads(raw))
    rows += [{**r, 'id': f"test:app:{r['id']}", 'set': 'test_split', 'system': 'app'} for r in test_rows]
    raw = COMPARE_ANSWERS.read_bytes()
    sources['rq3_comparison'] = {'file': str(COMPARE_ANSWERS.relative_to(REPO)).replace('\\', '/'), 'sha256': hashlib.sha256(raw).hexdigest()}
    compare_rows, _ = build_rows(json.loads(raw))
    rows += [{**r, 'id': f"rq3:{r['id']}", 'set': 'rq3_comparison', 'system': r['id'].split(':')[0]} for r in compare_rows]
    return sources, rows


def metrics(llm=None, embeddings=None):
    from ragas.metrics import ResponseRelevancy, RubricsScore
    return [RubricsScore(name=f'rubric_{c}', rubrics=rubric(c), llm=llm) for c in CRITERIA] + [
        ResponseRelevancy(name='response_relevancy', llm=llm, embeddings=embeddings)]


def judge(rows, model, embedding_model):
    if not model or not embedding_model:
        raise ValueError('Specify --judge-model and --embedding-model explicitly')
    if not os.getenv('GEMINI_API_KEY'):
        raise ValueError('Set GEMINI_API_KEY for the judge')
    os.environ['RAGAS_DO_NOT_TRACK'] = 'true'
    from importlib.metadata import version
    if version('ragas') != '0.2.15':
        raise RuntimeError('Use the pinned Ragas 0.2.15 judge environment')
    from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
    from ragas import EvaluationDataset, evaluate
    from ragas.embeddings import LangchainEmbeddingsWrapper
    from ragas.llms import LangchainLLMWrapper
    from ragas.run_config import RunConfig
    llm = LangchainLLMWrapper(ChatGoogleGenerativeAI(model=model, google_api_key=os.environ['GEMINI_API_KEY'], temperature=0,
                                                     max_retries=1, timeout=45, max_output_tokens=2048))
    embeddings = LangchainEmbeddingsWrapper(GoogleGenerativeAIEmbeddings(model=embedding_model, google_api_key=os.environ['GEMINI_API_KEY']))
    chosen = metrics(llm, embeddings)
    dataset = EvaluationDataset.from_list([{k: r[k] for k in ('user_input', 'response', 'retrieved_contexts')} for r in rows])
    evaluated = evaluate(dataset=dataset, metrics=chosen, llm=llm, embeddings=embeddings,
                         run_config=RunConfig(timeout=60, max_retries=1, max_workers=1), raise_exceptions=False, show_progress=False)
    scores = evaluated.to_pandas().to_dict(orient='records')
    if len(scores) != len(rows):
        raise RuntimeError('Judge result count does not match the input')
    return [{'id': r['id'], **{m: clean(s.get(m)) for m in METRICS}} for r, s in zip(rows, scores)]


def aggregate(rows, scores):
    groups = {}
    meta = {r['id']: (r['set'], r['system']) for r in rows}
    for s in scores:
        groups.setdefault('{}:{}'.format(*meta[s['id']]), []).append(s)
    table = {}
    for group, items in sorted(groups.items()):
        table[group] = {}
        for m in METRICS:
            valid = [s[m] for s in items if s[m] is not None]
            entry = {'mean': sum(valid) / len(valid) if valid else None, 'min': min(valid, default=None),
                     'max': max(valid, default=None), 'scored': len(valid), 'failed_or_missing': len(items) - len(valid)}
            if m.startswith('rubric_'):
                entry['distribution'] = {str(k): sum(v == k for v in valid) for k in range(1, 6)}
            table[group][m] = entry
    return table


def run(output=OUTPUT, allow_paid=False, model=None, embedding_model=None):
    sources, rows = collect()
    metrics()  # constructs the metrics: fails here, before any call, if the Ragas API differs
    result = {'design': __doc__.split('    .venv-ragas')[0].strip(), 'sources': sources, 'judge_provider': 'gemini' if allow_paid else None,
              'judge_model': model if allow_paid else None, 'embedding_model': embedding_model if allow_paid else None,
              'required_ragas_version': '0.2.15', 'rubrics': {c: rubric(c) for c in CRITERIA}, 'status': 'not_run',
              'rows': len(rows), 'samples': rows, 'scores': None, 'aggregate': None,
              'limitations': ['Judge scores are not human ratings; compare them with the completed human review before relying on them.',
                              'The judge is from the same model family as the answering model (self-judging bias).',
                              'Small synthetic sets (9 + 16 answers); differences of a fraction of a point are not meaningful.',
                              'ResponseRelevancy depends on the embedding model; compare systems only within this run.']}
    if allow_paid:
        scores = judge(rows, model, embedding_model)
        result.update(scores=scores, aggregate=aggregate(rows, scores),
                      status='completed_with_missing_scores' if any(s[m] is None for s in scores for m in METRICS) else 'completed')
    Path(output).write_bytes((json.dumps(clean(result), indent=1, allow_nan=False) + '\n').encode())
    print(json.dumps({k: result[k] for k in ('status', 'rows', 'aggregate')}, indent=1))
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--output', default=str(OUTPUT))
    p.add_argument('--allow-paid-judge', action='store_true')
    p.add_argument('--judge-model')
    p.add_argument('--embedding-model')
    a = p.parse_args()
    run(a.output, a.allow_paid_judge, a.judge_model, a.embedding_model)
