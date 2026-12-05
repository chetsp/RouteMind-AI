import json

from app.evidence import SEMANTIC_THRESHOLD
from evaluations.rq3 import threshold_sweep
from evaluations.rq3.threshold_sweep import passes, sweep


def test_rules_that_do_not_depend_on_the_threshold():
    assert passes({'rule': 'term_overlap', 'best_similarity': 0.1}, 0.9)
    assert not passes({'rule': 'no_content_terms', 'best_similarity': 0.9}, 0.1)
    assert passes({'rule': 'below_gate', 'best_similarity': 0.6}, 0.55)
    assert not passes({'rule': 'below_gate', 'best_similarity': 0.5494}, 0.55)


def test_sweep_reproduces_the_saved_gate_at_the_app_threshold(tmp_path):
    result = threshold_sweep.run(tmp_path / 'sweep.json')
    saved = json.loads(threshold_sweep.GATE_RESULTS.read_bytes())['gates']['v2']
    at_app = next(r for r in result['sweep'] if r['threshold'] == SEMANTIC_THRESHOLD)
    assert at_app['correct'] == saved['correct']
    # Lowering the threshold can only let more questions through.
    passed = [r['unanswerable_passed'] for r in result['sweep']]
    assert passed == sorted(passed, reverse=True)
    assert all(c['semantic_similarity'] == 0 for c in result['admissions'].values())


def test_sweep_counts_both_error_kinds():
    samples = [{'rule': 'below_gate', 'best_similarity': 0.5, 'answerable': True},
               {'rule': 'below_gate', 'best_similarity': 0.5, 'answerable': False}]
    low, high = sweep(samples, [0.4, 0.6])
    assert (low['correct'], low['unanswerable_passed'], low['answerable_refused']) == (1, 1, 0)
    assert (high['correct'], high['unanswerable_passed'], high['answerable_refused']) == (1, 0, 1)
