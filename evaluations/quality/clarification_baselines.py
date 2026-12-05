"""Clarification decisions against trivial baselines, recomputed from saved parser reports.

A parser that always asks a question scores clarification accuracy equal to the share of
requests that need one; a parser that never asks scores the share that do not. A parser
returning no fields at all behaves like "always ask" on new requests, because a missing
origin, destination or pallet count makes the app ask. Clarification accuracy is only
informative next to these two numbers, so this script reports both for every saved RQ2 run
and splits each parser's errors into missed questions and unnecessary questions.

Saved decisions are rescored with the app's own validation (app_rejects): output the app
would refuse, such as timestamps without a timezone or the same hub at both ends, makes the
app ask, so it counts as asking. The runners score this way from December 5; earlier hard-
and fresh-set reports did not, and the rescoring changes one Gemini case (hard set, time-07).
It makes no model calls:

    python -m evaluations.quality.clarification_baselines
"""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).parent
OUTPUT = ROOT / 'results-clarification-baselines.json'
RUNS = {  # request set: (Gemini report, rules report, case file); the test split pairs both parsers in one report
    'test_split': ('results-parser-paired-test-live.json', 'results-parser-paired-test-live.json', None),
    'hard': ('results-hard-gemini-live.json', 'results-hard-rules-offline-after-open-items.json', 'hard_cases.json'),
    'fresh': ('results-fresh-gemini-live.json', 'results-fresh-rules-offline-final.json', 'fresh_cases.json'),
}


def app_rejects(fields):
    """True when the app's validate step would ask instead of planning: the same hub at both ends,
    or values the Constraints schema refuses (such as 0 or 5000 pallets). Both parsers are scored
    with this rule, as the app treats them alike."""
    from app.schemas import Constraints
    from app.seed import SCENARIO_START
    if fields.get('origin') and fields.get('origin') == fields.get('destination'):
        return True
    known = {k: v for k, v in fields.items() if k in Constraints.model_fields}
    try:
        Constraints.model_validate({**known, 'ready_at': known.get('ready_at') or SCENARIO_START})
    except ValueError:
        return True
    return False


def decisions(samples):
    """samples: (asked, needed, failed) per case. A failed call is wrong whatever it returned."""
    samples = [(bool(a), bool(b), bool(f)) for a, b, f in samples]
    n = len(samples)
    needed = sum(b for _, b, _ in samples)
    ok = [(a, b) for a, b, f in samples if not f]
    share = lambda k: k / n if n else None
    return {'cases': n, 'need_question': needed, 'failures': n - len(ok),
            'asked_when_needed': sum(a and b for a, b in ok), 'missed_question': sum(b and not a for a, b in ok),
            'unnecessary_question': sum(a and not b for a, b in ok), 'correctly_no_question': sum(not a and not b for a, b in ok),
            'accuracy': share(sum(a == b for a, b in ok)),
            'always_ask_accuracy': share(needed), 'never_ask_accuracy': share(n - needed)}


def triples(report, parser, followups=()):
    """(asked, needed, failed) per case; asked includes the app's validation question (not for follow-ups)."""
    if report['samples'] and 'rules' in report['samples'][0]:  # paired test-split report
        key = 'model' if parser == 'gemini' else 'rules'
        return [(s[key]['clarification'] or (not s[key]['error'] and app_rejects(s[key]['fields'])),
                 s['expected_clarification'], s[key]['error'] is not None) for s in report['samples']]
    return [(s['clarification'] or (not s['error'] and s['id'] not in followups and app_rejects(s['predicted'])),
             s['expected_clarification'], s['error'] is not None) for s in report['samples']]


def rescored(report, parser, followups=()):
    """Cases whose saved decision was 'no question' but which the app would have asked about."""
    if report['samples'] and 'rules' in report['samples'][0]:
        key = 'model' if parser == 'gemini' else 'rules'
        return [s['id'] for s in report['samples'] if not s[key]['clarification'] and not s[key]['error'] and app_rejects(s[key]['fields'])]
    return [s['id'] for s in report['samples'] if not s['clarification'] and not s['error'] and s['id'] not in followups and app_rejects(s['predicted'])]


def run(output=OUTPUT):
    result = {'design': __doc__.split('    python -m')[0].strip(), 'sources': {}, 'sets': {}}
    for name, files in RUNS.items():
        result['sets'][name] = {}
        *reports, case_file = files
        followups = {c['id'] for c in json.loads((ROOT / case_file).read_bytes())['cases'] if c.get('previous_constraints')} if case_file else set()
        for parser, file in zip(('gemini', 'rules'), reports):
            raw = (ROOT / file).read_bytes()
            result['sources'][file] = hashlib.sha256(raw).hexdigest()
            report = json.loads(raw)
            result['sets'][name][parser] = {**decisions(triples(report, parser, followups)),
                                            'rescored_by_app_validation': rescored(report, parser, followups)}
    Path(output).write_bytes((json.dumps(result, indent=1) + '\n').encode())
    for name, parsers in result['sets'].items():
        g, r = parsers['gemini'], parsers['rules']
        print(f"{name:10} always-ask {g['always_ask_accuracy']:.2f}  never-ask {g['never_ask_accuracy']:.2f}  "
              f"gemini {g['accuracy']:.2f} (missed {g['missed_question']}, unnecessary {g['unnecessary_question']}, failures {g['failures']})  "
              f"rules {r['accuracy']:.2f} (missed {r['missed_question']}, unnecessary {r['unnecessary_question']})")
    return result


if __name__ == '__main__':
    run()
