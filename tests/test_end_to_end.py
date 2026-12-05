from evaluations.quality import end_to_end
from evaluations.quality.end_to_end import outcome, score


def test_outcome_applies_the_app_validation_before_searching():
    net = end_to_end.network()
    assert outcome({'origin': 'FRE', 'destination': 'AUS', 'pallets': 15}, True, None, net) == 'ask'
    assert outcome({'origin': 'FRE', 'destination': 'AUS'}, False, None, net) == 'ask'
    assert outcome({'origin': 'FRE', 'destination': 'FRE', 'pallets': 15}, False, None, net) == 'ask'
    assert outcome({'origin': 'FRE', 'destination': 'AUS', 'pallets': 5000}, False, None, net) == 'ask'
    # The seeded known optimum: 15 pallets Fremont to Austin, cheapest via Phoenix.
    assert outcome({'origin': 'FRE', 'destination': 'AUS', 'pallets': 15}, False, None, net) == 'plan-S001-S002'
    # A follow-up is merged with its previous constraints.
    assert outcome({'optimization_goal': 'fastest'}, False, {'origin': 'FRE', 'destination': 'AUS', 'pallets': 15}, net) == 'plan-S003'


def test_score_separates_silent_errors_from_questions():
    net = end_to_end.network()
    good = {'origin': 'FRE', 'destination': 'AUS', 'pallets': 15}
    samples = [('a', good, False, None, good, False, False),                                   # correct route
               ('b', good, False, None, good, True, False),                                    # unnecessary question
               ('c', good, True, None, good, False, False),                                    # recommended without a needed question
               ('d', good, False, None, {**good, 'optimization_goal': 'fastest'}, False, False),  # wrong route
               ('e', good, False, None, good, False, True)]                                    # failed call
    counts, _ = score(samples, net)
    assert (counts['correct'], counts['unnecessary_question'], counts['recommended_without_needed_question'],
            counts['wrong_route'], counts['failures'], counts['silent_errors']) == (1, 1, 1, 1, 1, 2)


def test_saved_runs_end_to_end(tmp_path):
    sets = end_to_end.run(tmp_path / 'e2e.json')['sets']
    summary = {name: {p: (c['correct'], c['cases'], c['wrong_route']) for p, c in parsers.items()} for name, parsers in sets.items()}
    assert summary == {'test_split': {'rules': (32, 32, 0), 'gemini': (22, 32, 0)},
                       'hard': {'rules': (48, 48, 0), 'gemini': (34, 48, 0)},
                       'fresh': {'rules': (29, 30, 0), 'gemini': (23, 30, 0)}}
    assert sets['hard']['gemini']['recommended_without_needed_question'] == 4
