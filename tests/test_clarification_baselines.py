import json

import pytest

from evaluations.quality import clarification_baselines, hard_cases
from evaluations.quality.clarification_baselines import decisions


def test_decisions_split_errors_and_count_failures_as_wrong():
    # (asked, needed, failed)
    result = decisions([(True, True, False), (True, False, False), (False, True, False), (False, False, False), (True, True, True)])
    assert result['cases'] == 5 and result['need_question'] == 3 and result['failures'] == 1
    assert (result['asked_when_needed'], result['unnecessary_question'], result['missed_question'], result['correctly_no_question']) == (1, 1, 1, 1)
    assert result['accuracy'] == 2 / 5
    assert result['always_ask_accuracy'] == 3 / 5 and result['never_ask_accuracy'] == 2 / 5


def test_trivial_parsers_score_exactly_the_baselines():
    needed = [True, True, False, False, False]
    assert decisions([(True, b, False) for b in needed])['accuracy'] == decisions([(True, b, False) for b in needed])['always_ask_accuracy']
    assert decisions([(False, b, False) for b in needed])['accuracy'] == decisions([(False, b, False) for b in needed])['never_ask_accuracy']
    assert decisions([])['accuracy'] is None


def test_saved_rq2_runs_against_baselines(tmp_path):
    sets = clarification_baselines.run(tmp_path / 'baselines.json')['sets']
    hard = sets['hard']['gemini']
    assert (hard['cases'], hard['need_question'], hard['missed_question'], hard['unnecessary_question'], hard['failures']) == (48, 18, 4, 10, 0)
    assert hard['rescored_by_app_validation'] == ['time-07']
    assert sets['test_split']['gemini']['always_ask_accuracy'] == 0.5
    assert all(p['accuracy'] > p['never_ask_accuracy'] for s in sets.values() for p in s.values())


def test_hard_cases_live_refuses_to_run_without_a_model(monkeypatch):
    monkeypatch.delenv('ROUTEMIND_MODEL', raising=False)
    monkeypatch.setattr(hard_cases, 'extract', lambda *a: pytest.fail('must not silently run the rules parser'))
    with pytest.raises(RuntimeError, match='requires'):
        hard_cases.run(live=True)


def test_hard_cases_live_failures_are_counted_and_get_no_credit(monkeypatch, tmp_path):
    monkeypatch.setenv('ROUTEMIND_MODEL', 'gemini-test-model')
    monkeypatch.setenv('ROUTEMIND_PROVIDER', 'gemini')
    monkeypatch.setenv('GEMINI_API_KEY', 'test-only')

    def unavailable(*args):
        raise TimeoutError('must-not-leak')
    monkeypatch.setattr(hard_cases, 'extract', unavailable)
    report = hard_cases.run(live=True, output=tmp_path / 'hard.json', cases='fresh_cases.json')
    assert report['model'] == 'gemini-test-model' and report['provider'] == 'gemini'
    assert report['failures'] == report['cases'] == 30
    assert report['clarification_accuracy'] == 0 and report['fully_correct'] == 0
    assert report['clarification_decisions']['failures'] == 30 and report['clarification_decisions']['accuracy'] == 0
    assert 'must-not-leak' not in json.dumps(report)
