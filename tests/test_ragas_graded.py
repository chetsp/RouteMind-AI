from evaluations.quality.ragas_graded import CRITERIA, aggregate, collect, rubric


def test_rubrics_follow_the_human_review_scale():
    assert CRITERIA == ['relevance', 'grounding', 'completeness', 'clarity']
    for criterion in CRITERIA:
        levels = rubric(criterion)
        assert sorted(levels) == [f'score{i}_description' for i in range(1, 6)]
        assert 'very poor' in levels['score1_description'] and 'excellent' in levels['score5_description']


def test_graded_scoring_reuses_the_saved_live_answers():
    sources, rows = collect()
    assert set(sources) == {'test_split', 'rq3_comparison'}
    groups = {(r['set'], r['system']) for r in rows}
    assert groups == {('test_split', 'app'), ('rq3_comparison', 'app'), ('rq3_comparison', 'baseline')}
    assert len({r['id'] for r in rows}) == len(rows)


def test_aggregate_keeps_missing_scores_apart():
    rows = [{'id': 'a', 'set': 's', 'system': 'app'}, {'id': 'b', 'set': 's', 'system': 'app'}]
    scores = [{'id': 'a', 'rubric_relevance': 4, 'rubric_grounding': 5, 'rubric_completeness': 3, 'rubric_clarity': 5, 'response_relevancy': .8},
              {'id': 'b', 'rubric_relevance': None, 'rubric_grounding': 5, 'rubric_completeness': 5, 'rubric_clarity': 2, 'response_relevancy': None}]
    table = aggregate(rows, scores)['s:app']
    assert table['rubric_relevance'] == {'mean': 4, 'min': 4, 'max': 4, 'scored': 1, 'failed_or_missing': 1,
                                         'distribution': {'1': 0, '2': 0, '3': 0, '4': 1, '5': 0}}
    assert table['rubric_clarity']['mean'] == 3.5 and table['response_relevancy']['failed_or_missing'] == 1
