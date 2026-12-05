"""Held-out hard-case NLP benchmark: typos, vague places, multi-stop, relative times.

Scores the offline rules parser by default; --live-model scores the configured
Gemini/OpenAI parser instead (may incur charges). Metrics match quality/run.py:
micro entity precision/recall/F1 plus clarification accuracy, broken down by tag.

    python -m evaluations.quality.hard_cases [--live-model] [--cases fresh_cases.json] [--output report.json]

--cases picks the dataset (default hard_cases.json; relative names resolve next to this file).
"""
import argparse
import ast
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from app.language import resolve_operations
from app.parser import demo_extract, extract, llm_configuration, normalize_hub
from evaluations.quality.clarification_baselines import app_rejects, decisions

ROOT = Path(__file__).parent
REPO = ROOT.parent.parent


def network_hubs():
    """Hub aliases exactly as app/seed.py writes them, without building a database."""
    source = (REPO/'app'/'seed.py').read_text()
    rows = ast.literal_eval(re.search(r'HUBS = (\[.*?\n\])', source, re.S)[1])
    return {i: {'name': n, 'aliases': json.dumps(a+[i.lower()])} for i, n, _, a in rows}


def entities(fields):
    norm = lambda v: v.astimezone(timezone.utc).isoformat() if isinstance(v, datetime) else v
    return {(k, json.dumps(norm(x), sort_keys=True)) for k, v in fields.items() if v is not None
            for x in (v if isinstance(v, list) else [v])}


def prf(tp, fp, fn):
    return {'precision': tp/(tp+fp) if tp+fp else None, 'recall': tp/(tp+fn) if tp+fn else None,
            'f1': 2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None, 'tp': tp, 'fp': fp, 'fn': fn}


def parse(case, hubs, live):
    previous = case.get('previous_constraints')
    if live:
        fields, questions, _ = extract(case['message'], hubs, previous)
        for key in ['origin', 'destination']:
            if fields.get(key): fields[key] = normalize_hub(fields[key], hubs)
    else:
        fields, questions = demo_extract(case['message'], hubs, previous)
    fields, more, _ = resolve_operations(fields, previous or {}, None)
    if previous:  # A follow-up is scored as a patch: values that merely repeat prior ones are not new.
        fields = {k: v for k, v in fields.items() if previous.get(k) != v}
    rejected = not previous and app_rejects(fields)  # follow-ups are patches; the app validates them merged
    clarify = bool(questions+more) or rejected or (not previous and any(not fields.get(k) for k in ('origin', 'destination', 'pallets')))
    return fields, clarify, bool(questions+more), rejected


def run(live=False, output=None, cases='hard_cases.json'):
    config = llm_configuration()
    if live and not config['configured']:
        # Without a configured model, extract() would quietly run the rules parser under a live-model label.
        raise RuntimeError('--live-model requires configured Gemini/OpenAI credentials (ROUTEMIND_MODEL and its key)')
    raw = (ROOT/cases).read_bytes()
    data = json.loads(raw); hubs = network_hubs()
    samples, totals, tags = [], [0, 0, 0], defaultdict(lambda: [0, 0, 0, 0, 0])
    for case in data['cases']:
        error = None
        try: fields, clarify, asked, rejected = parse(case, hubs, live)
        except Exception: fields, clarify, asked, rejected, error = {}, False, False, False, 'model_or_parser_failure'
        actual, gold = entities(fields), entities(case['expected_fields'])
        counts = [len(actual & gold), len(actual-gold), len(gold-actual)]
        exact = actual == gold and not error
        clarify_ok = clarify == case['needs_clarification'] and not error
        for i in range(3): totals[i] += counts[i]
        for tag in case['tags']:
            t = tags[tag]
            for i in range(3): t[i] += counts[i]
            t[3] += exact and clarify_ok; t[4] += 1
        samples.append({'id': case['id'], 'tags': case['tags'], 'message': case['message'],
            'predicted': json.loads(json.dumps(fields, default=lambda v: v.isoformat())),
            'expected': case['expected_fields'], 'clarification': clarify,
            'expected_clarification': case['needs_clarification'], 'explicit_question': asked, 'app_rejected': rejected, 'exact_fields': exact,
            'clarification_correct': clarify_ok, 'fully_correct': exact and clarify_ok,
            'false_positives': sorted(actual-gold), 'false_negatives': sorted(gold-actual), 'error': error})
    n = len(samples)
    report = {'dataset_sha256': hashlib.sha256(raw).hexdigest(), 'dataset_version': data['version'],
        'parser': 'live-model' if live else 'rules', 'provider': config['provider'] if live else None,
        'model': config['model'] if live else None, 'cases': n, 'failures': sum(s['error'] is not None for s in samples),
        **prf(*totals),
        'exact_field_accuracy': sum(s['exact_fields'] for s in samples)/n,
        'clarification_accuracy': sum(s['clarification_correct'] for s in samples)/n,
        'fully_correct': sum(s['fully_correct'] for s in samples)/n,
        'clarification_decisions': decisions([(s['clarification'], s['expected_clarification'], s['error'] is not None) for s in samples]),
        'by_tag': {k: {**prf(*v[:3]), 'cases': v[4], 'fully_correct': v[3]} for k, v in sorted(tags.items())},
        'samples': samples}
    if output: Path(output).write_text(json.dumps(report, indent=2)+'\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--live-model', action='store_true')
    parser.add_argument('--output')
    parser.add_argument('--cases', default='hard_cases.json', help='dataset file (default: hard_cases.json)')
    args = parser.parse_args()
    r = run(args.live_model, args.output, args.cases)
    print(f"{r['parser']} on {r['dataset_version']}: {r['cases']} cases, entity F1 {r['f1']:.2f} (P {r['precision']:.2f} / R {r['recall']:.2f}), "
          f"clarification {r['clarification_accuracy']:.2f}, fully correct {r['fully_correct']:.2f}")
    for tag, m in r['by_tag'].items():
        print(f"  {tag:18} n={m['cases']:2}  F1={m['f1'] if m['f1'] is None else round(m['f1'],2)}  fully correct {m['fully_correct']}/{m['cases']}")
    for s in r['samples']:
        if not s['fully_correct']:
            print(f"  FAIL {s['id']}: extra={s['false_positives']} missing={s['false_negatives']} "
                  f"clarify={s['clarification']} (expected {s['expected_clarification']})")
