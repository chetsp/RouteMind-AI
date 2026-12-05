"""End-to-end route recommendations: rules (no LLM) versus Gemini, recomputed from saved parser reports.

RQ2 scores the parsers field by field. This script asks the end-to-end question: given the same
request, does each pipeline give the planner the right first response? Each request's fields
(gold labels, rules output, Gemini output) go through the app's own validation and the same
deterministic route search (app.optimizer.search) on the seeded network. The outcome is either
a question to the user or the top recommended route (or "no feasible route").

  gold outcome   the labelled answer: a question when the label says one is needed, otherwise
                 the top route found from the gold fields
  correct        the pipeline asks when a question is needed, or recommends the same top route
  errors         unnecessary question (gold has a route, the pipeline asks), recommended without
                 a needed question, and wrong route (both recommend, different routes). The last
                 two are silent errors: the planner sees a confident recommendation.

A pipeline asks when its parser asked, or when the app would ask: a missing or unknown hub, no
pallet count, the same hub at both ends, or values the Constraints schema refuses. Follow-ups are
merged with their previous constraints before validation, as the app does. A failed model call
counts as wrong. The route search is the app's, so any difference comes from the parser alone.
It makes no model calls:

    python -m evaluations.quality.end_to_end
"""
import hashlib
import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent
OUTPUT = ROOT / 'results-end-to-end.json'
RUNS = {  # request set: (Gemini report, rules report, case file); the test split pairs both parsers in one report
    'test_split': ('results-parser-paired-test-live.json', 'results-parser-paired-test-live.json', None),
    'hard': ('results-hard-gemini-live.json', 'results-hard-rules-offline-after-open-items.json', 'hard_cases.json'),
    'fresh': ('results-fresh-gemini-live.json', 'results-fresh-rules-offline-final.json', 'fresh_cases.json'),
}


def network():
    """The seeded synthetic network, built in a throwaway SQLite file."""
    from app.database import Database
    from app.seed import seed
    folder = tempfile.mkdtemp(prefix='routemind-e2e-')
    db = Database(f"sqlite:///{Path(folder, 'e2e.db').as_posix()}")
    seed(db)
    net = db.network()
    db.engine.dispose()
    return net


def outcome(fields, asked, previous, net):
    """'ask', 'no_route' or the top plan id, applying the app's validate step and route search."""
    from pydantic import ValidationError
    from app.optimizer import search
    from app.parser import normalize_hub
    from app.schemas import Constraints
    from app.seed import SCENARIO_START
    if asked:
        return 'ask'
    raw = {**(previous or {}), **(fields or {})}
    for key in ('origin', 'destination'):
        raw[key] = normalize_hub(raw.get(key), net[0]) if raw.get(key) else None
        if not raw[key]:
            return 'ask'
    if not raw.get('pallets') or raw['origin'] == raw['destination']:
        return 'ask'
    raw['ready_at'] = raw.get('ready_at') or SCENARIO_START
    try:
        c = Constraints.model_validate({k: v for k, v in raw.items() if k in Constraints.model_fields})
    except ValidationError:
        return 'ask'
    plans, _, _ = search(net, c)
    return plans[0]['plan_id'] if plans else 'no_route'


def rows(report, parser, cases):
    """(id, gold fields, needs question, previous, predicted fields, parser asked, failed) per request."""
    if report['samples'] and 'rules' in report['samples'][0]:  # paired test-split report
        key = 'model' if parser == 'gemini' else 'rules'
        return [(s['id'], s['expected_fields'], s['expected_clarification'], None, s[key]['fields'],
                 s[key]['clarification'], s[key]['error'] is not None) for s in report['samples']]
    return [(s['id'], s['expected'], s['expected_clarification'], cases[s['id']].get('previous_constraints'),
             s['predicted'], s['clarification'], s['error'] is not None) for s in report['samples']]


def score(samples, net):
    counts = dict(cases=len(samples), gold_questions=0, gold_routes=0, gold_no_route=0, correct=0, failures=0,
                  unnecessary_question=0, recommended_without_needed_question=0, wrong_route=0)
    details = []
    for sid, gold_fields, needs, previous, predicted, asked, failed in samples:
        gold = 'ask' if needs else outcome(gold_fields, False, previous, net)
        got = 'failed' if failed else outcome(predicted, asked, previous, net)
        counts['gold_questions' if gold == 'ask' else 'gold_no_route' if gold == 'no_route' else 'gold_routes'] += 1
        if got == 'failed':
            counts['failures'] += 1
            kind = 'failure'
        elif got == gold:
            counts['correct'] += 1
            kind = 'correct'
        elif got == 'ask':
            counts['unnecessary_question'] += 1
            kind = 'unnecessary_question'
        elif gold == 'ask':
            counts['recommended_without_needed_question'] += 1
            kind = 'recommended_without_needed_question'
        else:
            counts['wrong_route'] += 1
            kind = 'wrong_route'
        details.append({'id': sid, 'gold': gold, 'pipeline': got, 'result': kind})
    counts['accuracy'] = counts['correct'] / counts['cases'] if counts['cases'] else None
    counts['silent_errors'] = counts['recommended_without_needed_question'] + counts['wrong_route']
    return counts, details


def run(output=OUTPUT):
    net = network()
    result = {'design': __doc__.split('    python -m')[0].strip(), 'sources': {}, 'sets': {}, 'outcomes': {}}
    for name, (gemini_file, rules_file, case_file) in RUNS.items():
        cases = {c['id']: c for c in json.loads((ROOT / case_file).read_bytes())['cases']} if case_file else {}
        result['sets'][name], result['outcomes'][name] = {}, {}
        for parser, file in (('rules', rules_file), ('gemini', gemini_file)):
            raw = (ROOT / file).read_bytes()
            result['sources'][file] = hashlib.sha256(raw).hexdigest()
            counts, details = score(rows(json.loads(raw), parser, cases), net)
            result['sets'][name][parser] = counts
            result['outcomes'][name][parser] = details
    Path(output).write_bytes((json.dumps(result, indent=1) + '\n').encode())
    for name, parsers in result['sets'].items():
        for parser, c in parsers.items():
            print(f"{name:10} {parser:6} correct {c['correct']}/{c['cases']} ({c['accuracy']:.2f})  "
                  f"unnecessary question {c['unnecessary_question']}  recommended without needed question "
                  f"{c['recommended_without_needed_question']}  wrong route {c['wrong_route']}  failures {c['failures']}")
    return result


if __name__ == '__main__':
    run()
