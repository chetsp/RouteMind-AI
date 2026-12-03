"""RQ3 gate analysis: which rule decided each policy question, and was the decision right?

Runs the policy questions through the app's retrieval (the same filters as
POST /api/v1/policies/questions) and two versions of the evidence gate:

  v1  the original gate: drops every word found in any carrier name and compares
      the threshold with similarity that includes the carrier name
  v2  the current gate: drops only words that occur nowhere but in names, and
      compares the threshold with name-free similarity (app/evidence.py)

For every question it records the deciding rule:

  no_content_terms   nothing left in the question after names and stop words: refused
  term_overlap       a passage shares a content word with the question: passed
  semantic_similarity no shared word, but a passage is at or above the 0.55 threshold: passed
  below_gate         no shared word and every passage under the threshold: refused

The gate passes or refuses; a pass is scored correct for an answerable question and a
refusal for an unanswerable one. This measures relevance screening, not answer quality.
Offline only: no hosted model calls.

    python -m evaluations.rq3.run [--backend minilm|hash] [--questions evaluations/rq3/questions.json]
                                  [--output evaluations/rq3/results-minilm.json]
"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from fastapi.testclient import TestClient
from app.evidence import assess_evidence
from app.main import create_app

ROOT = Path(__file__).parent
REPO = ROOT.parent.parent


def deciding_rule(assessment):
    if not assessment['query_terms'] and not assessment['evidence']:
        return 'no_content_terms'
    bases = {e['relevance_basis'] for e in assessment['evidence']}
    if 'term_overlap' in bases: return 'term_overlap'
    if 'semantic_similarity' in bases: return 'semantic_similarity'
    return 'below_gate'


def run(backend='minilm', questions=ROOT / 'questions.json', output=None):
    raw = Path(questions).read_bytes()
    data = json.loads(raw)
    cases = data.get('questions') or data.get('policies')
    env = {'DATA_DIR': tempfile.mkdtemp(prefix='routemind-rq3-'), 'EMBEDDING_BACKEND': backend, 'ROUTEMIND_MODEL': '',
           'MODEL_CACHE_DIR': str(Path(os.getenv('MODEL_CACHE_DIR', REPO / '.data' / 'models')).resolve())}
    report = {'dataset_version': data.get('version'), 'dataset_sha256': hashlib.sha256(raw).hexdigest(), 'cases': len(cases)}
    with patch.dict(os.environ, env), TestClient(create_app()) as client:
        retriever = client.app.state.retriever
        _, carriers, _ = retriever.db.network()
        names = [c['name'] for c in carriers.values()]
        report['embedding_model'] = retriever.model_version
        variants = {
            'v1': lambda q, cands: assess_evidence(q, cands, carrier_names=names, vocabulary=set()),
            'v2': lambda q, cands: retriever.assess(q, cands),
        }
        summary, samples = {}, []
        for name, gate in variants.items():
            correct, rules, confusion = 0, Counter(), Counter()
            for case in cases:
                cands = [e for e in retriever.query(case['question'], k=len(retriever.docs), carrier_ids=case['carrier_ids'] or None)
                         if e['document_type'] != 'planning_case']
                assessment = gate(case['question'], cands)
                passed = assessment['status'] != 'insufficient_evidence'
                rule = deciding_rule(assessment)
                ok = passed == case['answerable']
                correct += ok
                rules[rule] += 1
                confusion[('answerable' if case['answerable'] else 'unanswerable') + '_' + ('passed' if passed else 'refused')] += 1
                best = max((e.get('gate_similarity') or e.get('content_similarity') or e.get('dense_similarity') or 0
                            for e in assessment['evidence'] or cands), default=None)
                samples.append({'gate': name, 'id': case['id'], 'question': case['question'], 'answerable': case['answerable'],
                                'passed': passed, 'correct': ok, 'rule': rule, 'query_terms': assessment['query_terms'],
                                'evidence': [e['source_id'] for e in assessment['evidence']][:5],
                                'best_similarity': round(best, 4) if best is not None else None})
            summary[name] = {'gate_accuracy': round(correct / len(cases), 4), 'correct': correct,
                             'rules': dict(rules), 'confusion': dict(confusion)}
    report.update(gates=summary, samples=samples, limitations=[
        'Relevance screening only: a passed question may still be unanswered by the passage.',
        'Synthetic passages and one author\'s labels; the hash backend has no semantic rule, so only term overlap decides.'])
    print(f"RQ3 gate analysis ({len(cases)} questions, {report['embedding_model']})")
    for name, s in summary.items():
        print(f"  {name}: accuracy {s['gate_accuracy']:.2f}  rules {s['rules']}  {s['confusion']}")
    for s in samples:
        if not s['correct']:
            print(f"  WRONG {s['gate']} {s['id']}: {'passed' if s['passed'] else 'refused'} by {s['rule']}  terms={s['query_terms']}  sim={s['best_similarity']}")
    if output:
        Path(output).write_text(json.dumps(report, indent=1, default=str) + '\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--backend', choices=['minilm', 'hash'], default='minilm')
    parser.add_argument('--questions', default=str(ROOT / 'questions.json'))
    parser.add_argument('--output')
    args = parser.parse_args()
    run(args.backend, args.questions, args.output)
