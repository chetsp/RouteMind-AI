"""Place nicknames map to one hub; regions and non-hub places are asked about, never guessed."""
import pytest
from app.parser import demo_extract, normalize_hub
from app.places import describe_unknown


@pytest.mark.parametrize('message,origin,destination', [
    ('8 pallets from Vegas to Salt Lake', 'LAS', 'SLC'),
    ('10 pallets Houston to Dallas-Fort Worth', 'HOU', 'DAL'),
    ('ship 4 pallets from Chi-town to Beantown', 'CHI', 'BOS'),
    ('Ship 9 pallets L.A. to Vegas', 'LAX', 'LAS'),
    ('5 pallets from Las Vegas to Salt Lake City', 'LAS', 'SLC'),
    ('10 pallets from our Phoenix warehouse to the Denver area', 'PHX', 'DEN'),
])
def test_nicknames_map_to_one_hub(network, message, origin, destination):
    fields, questions = demo_extract(message, network[0])
    assert (fields.get('origin'), fields.get('destination')) == (origin, destination) and not questions


def test_region_with_several_hubs_lists_them_and_keeps_the_role(network):
    fields, questions = demo_extract('Ship 10 pallets from Texas to Chicago', network[0])
    assert fields == {'destination': 'CHI', 'pallets': 10}
    assert questions == ['Texas covers several hubs: Austin, Dallas, Houston or San Antonio. Which one is the origin?']


def test_region_with_one_hub_is_confirmed_not_guessed(network):
    fields, questions = demo_extract('10 pallets from SoCal to Denver', network[0])
    assert 'origin' not in fields and 'Los Angeles as the origin' in questions[0]


def test_hub_name_inside_a_region_is_not_taken_as_the_hub(network):
    fields, questions = demo_extract('5 pallets from New York state to Miami', network[0])
    assert 'origin' not in fields and fields['destination'] == 'MIA' and len(questions) == 1


@pytest.mark.parametrize('message,expected', [
    ('10 pallets from SF to Dallas', 'nearest hub is Fremont. Use Fremont as the origin'),
    ('send 10 pallets to Fort Worth from Austin', 'nearest hub is Dallas. Use Dallas as the destination'),
    ('10 pallets from Fremont to Toronto', 'Toronto is not a hub in this network. Choose a supported destination hub'),
    ('6 pallets from Fremont to Kalamazoo', 'Kalamazoo is not a hub in this network'),
])
def test_places_that_are_not_hubs_are_asked_about(network, message, expected):
    fields, questions = demo_extract(message, network[0])
    assert len(questions) == 1 and expected in questions[0]
    assert set(fields) & {'origin', 'destination'} and not {'origin', 'destination'} <= set(fields)


@pytest.mark.parametrize('message', [
    '2000 sf warehouse, 5 pallets Fremont to Austin',
    'SHIP 9 PALLETS HOUSTN TO DENVER ASAP',
    'Ship 12 pallets from Fremnot to Austin',
    'I need to Ship 5 pallets from Boston to Miami',
])
def test_ordinary_words_and_typos_are_not_unknown_places(network, message):
    fields, questions = demo_extract(message, network[0])
    assert fields.get('origin') and fields.get('destination') and not questions


def test_model_extracted_places_use_the_same_rules(network):
    hubs = network[0]
    assert normalize_hub('Vegas', hubs) == 'LAS' and normalize_hub('DFW', hubs) == 'DAL'
    assert normalize_hub('Texas', hubs) is None and normalize_hub('San Francisco', hubs) is None
    assert describe_unknown('Texas', 'origin', hubs).endswith('Which one is the origin?')
    assert 'nearest hub is Fremont' in describe_unknown('SF', 'origin', hubs)


def test_region_question_reaches_the_api(client):
    body = client.post('/api/v1/plans', json={'message': 'Ship 10 pallets from Texas to Chicago'}).json()
    assert 'Texas covers several hubs' in str(body)
