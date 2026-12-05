"""Clarification decisions against trivial baselines, recomputed from saved parser reports.

A parser that always asks a question scores clarification accuracy equal to the share of
requests that need one; a parser that never asks scores the share that do not. A parser
returning no fields at all behaves like "always ask" on new requests, because a missing
origin, destination or pallet count makes the app ask. Clarification accuracy is only
informative next to these two numbers, so this script reports both for every saved RQ2 run
and splits each parser's errors into missed questions and unnecessary questions.
It makes no model calls:

    python -m evaluations.quality.clarification_baselines
"""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).parent
OUTPUT = ROOT / 'results-clarification-baselines.json'
RUNS = {  # request set: (Gemini report, rules report); the test split pairs both parsers in one report
    'test_split': ('results-parser-paired-test-live.json', 'results-parser-paired-test-live.json'),
    'hard': ('results-hard-gemini-live.json', 'results-hard-rules-offline-after-open-items.json'),
    'fresh': ('results-fresh-gemini-live.json', 'results-fresh-rules-offline-final.json'),
}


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


def triples(report, parser):
    if 'samples' in report and report['samples'] and 'rules' in report['samples'][0]:  # paired test-split report
        key = 'model' if parser == 'gemini' else 'rules'
        return [(s[key]['clarification'], s['expected_clarification'], s[key]['error'] is not None) for s in report['samples']]
    return [(s['clarification'], s['expected_clarification'], s['error'] is not None) for s in report['samples']]


def run(output=OUTPUT):
    result = {'design': __doc__.split('    python -m')[0].strip(), 'sources': {}, 'sets': {}}
    for name, files in RUNS.items():
        result['sets'][name] = {}
        for parser, file in zip(('gemini', 'rules'), files):
            raw = (ROOT / file).read_bytes()
            result['sources'][file] = hashlib.sha256(raw).hexdigest()
            result['sets'][name][parser] = decisions(triples(json.loads(raw), parser))
    Path(output).write_bytes((json.dumps(result, indent=1) + '\n').encode())
    for name, parsers in result['sets'].items():
        g, r = parsers['gemini'], parsers['rules']
        print(f"{name:10} always-ask {g['always_ask_accuracy']:.2f}  never-ask {g['never_ask_accuracy']:.2f}  "
              f"gemini {g['accuracy']:.2f} (missed {g['missed_question']}, unnecessary {g['unnecessary_question']}, failures {g['failures']})  "
              f"rules {r['accuracy']:.2f} (missed {r['missed_question']}, unnecessary {r['unnecessary_question']})")
    return result


if __name__ == '__main__':
    run()
