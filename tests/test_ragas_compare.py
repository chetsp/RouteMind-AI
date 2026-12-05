from evaluations.rq3.ragas_compare import build_rows, outcomes


def row(ident, answerable, app_status, baseline_answered, quote='Careful loading and padded handling.'):
    evidence = [{'source_id': 'profile-C10-1', 'text': 'SYNTHETIC. ' + quote}]
    app = {'status': app_status, 'mode': 'model-assisted-extractive' if app_status in {'answered', 'not_documented'} else 'retrieval-only',
           'evidence': evidence, 'findings': [{'source_id': 'profile-C10-1', 'quote': evidence[0]['text']}] if app_status == 'answered' else []}
    return {'id': ident, 'question': 'Does Juniper Care pad fragile goods?', 'answerable': answerable, 'app': app,
            'baseline': {'answered': baseline_answered, 'answer': 'Yes, it uses padded handling.' if baseline_answered else 'Not said.',
                         'error': None, 'contexts': evidence}}


def test_both_systems_are_scored_by_the_same_abstention_rule():
    report = {'live_model': True, 'rows': [row('q1', True, 'answered', True), row('q2', False, 'insufficient_evidence', True),
                                           row('q3', False, 'not_documented', False), row('q4', True, 'related_documents', None)]}
    rows, excluded = build_rows(report)
    assert sorted(r['id'] for r in rows) == ['app:q1', 'baseline:q1', 'baseline:q2']
    reasons = {e['id']: e['reason'] for e in excluded}
    assert reasons['baseline:q3'] == 'abstention_not_scored_as_an_answer'
    assert reasons['baseline:q4'] == 'model_failure'
    table = outcomes(report)
    assert table['app'] == {'answerable_answered': 1, 'answerable_refused': 0, 'unanswerable_answered': 0,
                            'unanswerable_refused': 2, 'failures': 1}
    assert table['baseline'] == {'answerable_answered': 1, 'answerable_refused': 0, 'unanswerable_answered': 1,
                                 'unanswerable_refused': 1, 'failures': 1}


def test_an_offline_report_is_never_scored():
    rows, excluded = build_rows({'live_model': False, 'rows': [row('q1', True, 'answered', True)]})
    assert rows == [] and len(excluded) == 2
