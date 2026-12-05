"""How the evidence gate's 0.55 similarity threshold behaves, recomputed from saved results.

The threshold (app/evidence.py, SEMANTIC_THRESHOLD) was set by hand when the gate was built
(commit 5d65e20, November 2, 2026) and was never calibrated. This script makes no model calls:

  admissions  counts, in the saved policy runs, how many evidence passages the gate admitted by
              shared content words and how many by similarity alone
  sweep       re-decides the 18 RQ3 questions under the current (v2) gate at other thresholds.
              A question that shares a content word with a passage passes at any threshold and one
              with no content words is refused at any threshold; otherwise it passes when its best
              name-free similarity (saved as best_similarity) reaches the threshold.

The sweep explains the threshold; it is post hoc on the same 18 questions the RQ3 results report,
so picking a new value from it would be tuning on the evaluation data.

    python -m evaluations.rq3.threshold_sweep
"""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).parent
REPO = ROOT.parent.parent
GATE_RESULTS = ROOT / 'results-minilm.json'
POLICY_RUNS = ['evaluations/quality/results-dev-minilm-offline.json', 'evaluations/quality/results-test-minilm-offline.json',
               'evaluations/quality/results-test-minilm-live.json']
THRESHOLDS = [round(0.30 + 0.05 * i, 2) for i in range(11)]
OUTPUT = ROOT / 'results-threshold-sweep.json'


def admissions(report):
    """Evidence passages admitted by each relevance basis, over every saved policy answer."""
    counts = {'term_overlap': 0, 'semantic_similarity': 0}

    def walk(node):
        if isinstance(node, dict):
            if node.get('relevance_basis') in counts:
                counts[node['relevance_basis']] += 1
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
    walk(report)
    return counts


def passes(sample, threshold):
    if sample['rule'] == 'term_overlap':
        return True
    if sample['rule'] == 'no_content_terms':
        return False
    return (sample['best_similarity'] or 0) >= threshold


def sweep(samples, thresholds=THRESHOLDS):
    rows = []
    for t in thresholds:
        decided = [(passes(s, t), s['answerable']) for s in samples]
        rows.append({'threshold': t, 'correct': sum(p == a for p, a in decided),
                     'unanswerable_passed': sum(p and not a for p, a in decided),
                     'answerable_refused': sum(a and not p for p, a in decided)})
    return rows


def run(output=OUTPUT):
    raw = GATE_RESULTS.read_bytes()
    samples = [s for s in json.loads(raw)['samples'] if s['gate'] == 'v2']
    refused = [s for s in samples if s['rule'] == 'below_gate']
    nearest = max(refused, key=lambda s: s['best_similarity'] or 0) if refused else None
    result = {
        'design': __doc__.split('    python -m')[0].strip(),
        'sources': {str(GATE_RESULTS.relative_to(REPO)).replace('\\', '/'): hashlib.sha256(raw).hexdigest(),
                    **{f: hashlib.sha256((REPO / f).read_bytes()).hexdigest() for f in POLICY_RUNS}},
        'admissions': {f: admissions(json.loads((REPO / f).read_bytes())) for f in POLICY_RUNS},
        'rq3_questions': len(samples),
        'rq3_rules': {rule: sum(s['rule'] == rule for s in samples) for rule in sorted({s['rule'] for s in samples})},
        'nearest_refused': {k: nearest[k] for k in ('id', 'question', 'answerable', 'best_similarity')} if nearest else None,
        'sweep': sweep(samples),
    }
    Path(output).write_bytes((json.dumps(result, indent=1) + '\n').encode())
    for f, counts in result['admissions'].items():
        print(f"{Path(f).name}: admitted by shared words {counts['term_overlap']}, by similarity alone {counts['semantic_similarity']}")
    print('nearest refused:', result['nearest_refused'])
    for row in result['sweep']:
        print(f"  threshold {row['threshold']:.2f}: correct {row['correct']}/{len(samples)}, "
              f"unanswerable passed {row['unanswerable_passed']}, answerable refused {row['answerable_refused']}")
    return result


if __name__ == '__main__':
    run()
