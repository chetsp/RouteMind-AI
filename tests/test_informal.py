"""Casual, chat-style requests: shorthand is understood, fuzzy amounts are asked about."""
import pytest
from app.language import normalize_language
from app.parser import demo_extract


@pytest.mark.parametrize('message,expected', [
    ('need 8 plts frm chi 2 atl asap', {'origin': 'CHI', 'destination': 'ATL', 'pallets': 8, 'optimization_goal': 'fastest'}),
    ('gotta move 10 plts la to phx cheap', {'origin': 'LAX', 'destination': 'PHX', 'pallets': 10, 'optimization_goal': 'cheapest'}),
    ('need 8 pallets outta boston to nyc', {'origin': 'BOS', 'destination': 'NYC', 'pallets': 8}),
    ('12 pallets denver to miami need it yesterday', {'origin': 'DEN', 'destination': 'MIA', 'pallets': 12, 'optimization_goal': 'fastest'}),
    ('no rush so cheapest is fine, 4 pallets austin to houston', {'origin': 'AUS', 'destination': 'HOU', 'pallets': 4, 'optimization_goal': 'cheapest'}),
    ('doesnt have to be cheap just quick, 4 pallets austin to houston', {'origin': 'AUS', 'destination': 'HOU', 'pallets': 4, 'optimization_goal': 'fastest'}),
    ('6 pallets austin to houston 3k tops', {'origin': 'AUS', 'destination': 'HOU', 'pallets': 6, 'max_budget_cents': 300000}),
    ('6 pallets austin to houston dont go over 3k', {'origin': 'AUS', 'destination': 'HOU', 'pallets': 6, 'max_budget_cents': 300000}),
    ("6 pallets austin to houston budget's 4k", {'origin': 'AUS', 'destination': 'HOU', 'pallets': 6, 'max_budget_cents': 400000}),
    ('5 pallets seattle to portland keep it cold', {'origin': 'SEA', 'destination': 'PDX', 'pallets': 5, 'required_capabilities': ['refrigerated']}),
    ('pallets: 7 seattle to portland', {'origin': 'SEA', 'destination': 'PDX', 'pallets': 7}),
    ('a pallet seattle to portland', {'origin': 'SEA', 'destination': 'PDX', 'pallets': 1}),
    ('5 pallets frm phx > lax', {'origin': 'PHX', 'destination': 'LAX', 'pallets': 5}),
])
def test_casual_requests_are_understood(message, expected, network):
    fields, questions = demo_extract(message, network[0])
    assert fields == expected and questions == []


@pytest.mark.parametrize('message,needle', [
    ('about 10 pallets seattle to portland', 'pallets exactly'),
    ('10-12 pallets seattle to portland', 'range of 10 to 12'),
    ('10 or 12 pallets seattle to portland', 'range of 10 to 12'),
    ('a truckload from seattle to portland', 'truckload'),
    ('6 pallets austin to houston ~$4k', 'About $4,000'),
    ('20 pallets denver to chicago, 5k or so', 'About $5,000'),
    ('5 pallets seattle to portland need it tmrw', 'timestamps'),
    ('5 pallets seattle to portland by fri', 'timestamps'),
    ('5 pallets seattle to portland fast n cheap', 'objective'),
])
def test_fuzzy_casual_requests_ask_instead_of_guessing(message, needle, network):
    fields, questions = demo_extract(message, network[0])
    assert any(needle in q for q in questions)
    assert 'pallets' not in fields or 'pallet' not in needle
    assert 'max_budget_cents' not in fields


def test_without_shorthand_keeps_the_negation(network):
    fields, _ = demo_extract('5 pallets seattle to portland w/o refrigeration', network[0])
    assert 'required_capabilities' not in fields and fields['remove_capabilities'] == ['refrigerated']
    fields, _ = demo_extract('5 pallets seattle to portland w/ reefer', network[0])
    assert fields['required_capabilities'] == ['refrigerated']


def test_casual_words_that_are_not_objectives(network):
    for message in ['quick question, can you ship 10 pallets austin to houston', '10 pallets fremont to austin no rush',
                    '10 pallets fremont to austin not in a rush', "i'd like 10 pallets from austin to houston"]:
        fields, questions = demo_extract(message, network[0])
        assert 'optimization_goal' not in fields and fields['pallets'] == 10 and not questions
    fields, _ = demo_extract('10 pallets fremont to austin up to $3,000', network[0])
    assert fields['max_budget_cents'] == 300000
    fields, _ = demo_extract('ship 2 pallets denver to chicago', network[0])
    assert fields == {'origin': 'DEN', 'destination': 'CHI', 'pallets': 2}


def test_shorthand_is_shown_in_normalized_message():
    assert normalize_language('need 8 plts frm chi 2 atl tmrw w/o reefer pls') == \
        'need 8 plts from chi 2 atl tomorrow without reefer please'


# Gaps found after the informal-phrasing pass. Written as general probes, not copied from held-out sets.
@pytest.mark.parametrize('message,expected', [
    ('can u move like 20 pallets seattle to portland', {'origin': 'SEA', 'destination': 'PDX', 'pallets': 20}),
    ('8 palettes chicago to atlanta', {'origin': 'CHI', 'destination': 'ATL', 'pallets': 8}),
    ('9 pallettes boston to miami', {'origin': 'BOS', 'destination': 'MIA', 'pallets': 9}),
    ('chi-town to ny 8 pallets', {'origin': 'CHI', 'destination': 'NYC', 'pallets': 8}),
    ('5 pallets boston to N.Y.', {'origin': 'BOS', 'destination': 'NYC', 'pallets': 5}),
    ('8 pallets chicago to atlanta no layovers', {'origin': 'CHI', 'destination': 'ATL', 'pallets': 8, 'max_stops': 0}),
    ('8 pallets chicago to atlanta, straight shot', {'origin': 'CHI', 'destination': 'ATL', 'pallets': 8, 'max_stops': 0}),
    ('8 pallets chicago to atlanta fifteen hundred bucks tops', {'origin': 'CHI', 'destination': 'ATL', 'pallets': 8, 'max_budget_cents': 150000}),
    ('8 pallets chicago to atlanta, can spend fifteen hundred', {'origin': 'CHI', 'destination': 'ATL', 'pallets': 8, 'max_budget_cents': 150000}),
    ('8 pallets chicago to atlanta, two and a half grand max', {'origin': 'CHI', 'destination': 'ATL', 'pallets': 8, 'max_budget_cents': 250000}),
    ('8 pallets chicago to atlanta dont go over 1500', {'origin': 'CHI', 'destination': 'ATL', 'pallets': 8, 'max_budget_cents': 150000}),
    ('8 pallets chicago to atlanta yesterday lol', {'origin': 'CHI', 'destination': 'ATL', 'pallets': 8, 'optimization_goal': 'fastest'}),
    ('I have 10 pallets in Denver going to Miami', {'origin': 'DEN', 'destination': 'MIA', 'pallets': 10}),
])
def test_open_item_phrasings(message, expected, network):
    fields, questions = demo_extract(message, network[0])
    assert fields == expected and questions == []


@pytest.mark.parametrize('message', ['nah make it 14', 'make that 14', 'nope, 14', '14 instead', 'bump it to 14'])
def test_bare_number_follow_up_changes_pallets(message, network):
    previous = {'origin': 'SEA', 'destination': 'PDX', 'pallets': 12}
    fields, questions = demo_extract(message, network[0], previous)
    assert fields == {'pallets': 14} and questions == []


def test_bare_number_without_context_or_with_money_is_not_pallets(network):
    assert 'pallets' not in demo_extract('make it 14', network[0])[0]
    fields, questions = demo_extract('make it $5000', network[0], {'pallets': 12})
    assert 'pallets' not in fields


@pytest.mark.parametrize('message,od,needle', [
    ('10 pallets denver to miami swing by chicago on the way', ('DEN', 'MIA'), 'Required stops'),
    ('10 pallets denver to miami via chicago', ('DEN', 'MIA'), 'Chicago'),
    ('10 pallets seattle to atlanta, stop in denver', ('SEA', 'ATL'), 'Denver'),
])
def test_waypoints_keep_origin_and_destination_and_ask(message, od, needle, network):
    fields, questions = demo_extract(message, network[0])
    assert (fields['origin'], fields['destination']) == od and fields['pallets'] == 10
    assert any(needle in q for q in questions)


def test_split_delivery_keeps_origin_and_asks(network):
    fields, questions = demo_extract('Seattle to Denver then on to Chicago, 4 pallets', network[0])
    assert fields == {'origin': 'SEA', 'pallets': 4}
    assert any('Split deliveries' in q for q in questions)


def test_relative_shift_asks_for_a_timestamp(network):
    _, questions = demo_extract('can it arrive two hours earlier?', network[0], {'origin': 'SEA'})
    assert any('timestamps' in q for q in questions)
    assert demo_extract('8 pallets chicago to atlanta, shipped yesterday', network[0])[0].get('optimization_goal') is None
    assert 'max_budget_cents' not in demo_extract('under twenty pallets chicago to atlanta', network[0])[0]
