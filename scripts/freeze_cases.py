"""Freeze the evaluation case files: record or verify their SHA256 hashes.

    python scripts/freeze_cases.py            # verify against evaluations/FROZEN.sha256
    python scripts/freeze_cases.py --update   # re-record after an agreed label change

Every report also stores its own dataset_sha256, so a result can be matched to the frozen file.
"""
import argparse
import hashlib
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MANIFEST = REPO / 'evaluations' / 'FROZEN.sha256'
FILES = ['evaluations/quality/cases.json', 'evaluations/quality/hard_cases.json', 'evaluations/quality/fresh_cases.json', 'evaluations/quality/degenerate_cases.json',
         'evaluations/rq1/pairs.json', 'evaluations/rq3/questions.json', 'evaluations/retrieval_queries.json',
         'evaluations/planning_requests.json', 'evaluations/nlp_queries.json']


def digest(path):
    return hashlib.sha256((REPO / path).read_bytes()).hexdigest()


def main(update=False):
    if update:
        MANIFEST.write_text(''.join(f'{digest(f)}  {f}\n' for f in FILES))
        print(f'Recorded {len(FILES)} files in {MANIFEST.relative_to(REPO)}')
        return 0
    recorded = dict(reversed(line.split('  ', 1)) for line in MANIFEST.read_text().splitlines() if line.strip())
    bad = [f for f in FILES if recorded.get(f) != digest(f)]
    for f in bad:
        print(f'CHANGED since freeze: {f}')
    print('All case files match the freeze.' if not bad else f'{len(bad)} file(s) differ from the freeze.')
    return 1 if bad else 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--update', action='store_true')
    sys.exit(main(parser.parse_args().update))
