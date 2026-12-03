from app.parser import demo_extract
from app.rag import hash_vector


def test_parser_no_budget_from_stops(network):
    fields, questions=demo_extract('15 pallets Fremont to Austin at most 1 stop',network[0])
    assert fields['max_stops']==1 and 'max_budget_cents' not in fields
    assert not questions


def test_parser_currency_and_dates(network):
    fields, questions=demo_extract('15 pallets Fremont to Austin budget $2,100.50 ready 2026-11-01T06:00:00Z by 2026-11-03T12:00:00-06:00',network[0])
    assert fields['max_budget_cents']==210050 and not questions
    assert fields['ready_at'].utcoffset().total_seconds()==0
    assert fields['delivery_deadline'].utcoffset().total_seconds()==-21600


def test_hash_repeatability():
    assert hash_vector('fragile electronics')==hash_vector('fragile electronics')
    assert abs(sum(v*v for v in hash_vector('secure trailers'))-1)<1e-8


def test_rag_ids_metadata_and_no_pruning(client):
    r=client.app.state.retriever
    for mode in ['dense','bm25','hybrid','reranked']:
        hits=r.query('Cobalt fragile electronics secure sealed trailers',mode=mode)
        assert hits and hits[0]['carrier_id']=='C01'
        assert all(h['source_id'] in r.by_id and h['version']==1 for h in hits)
    filtered=r.query('fragile secure',carrier_ids={'C04'})
    assert all(h['carrier_id'] in {None,'C04'} for h in filtered)


def test_hub_roles_follow_cues_not_position(network):
    for message in ['10 pallets to Austin from Fremont', 'Austin from Fremont, 10 pallets', '10 pallets out of Fremont going to Austin']:
        fields, questions = demo_extract(message, network[0])
        assert (fields['origin'], fields['destination']) == ('FRE', 'AUS') and not questions
    fields, questions = demo_extract('10 pallets from Fremont from Austin', network[0])
    assert 'origin' not in fields and questions


def test_budget_phrasings_are_parsed_or_asked(network):
    for message in ['15 pallets Fremont to Austin. Budget: $4,000.', '15 pallets Fremont to Austin for less than $4000',
                    '15 pallets Fremont to Austin, no more than $4,000', '15 pallets Fremont to Austin, budget is 4,000 USD']:
        fields, questions = demo_extract(message, network[0])
        assert fields['max_budget_cents'] == 400000 and not questions, message
    fields, questions = demo_extract('15 pallets Fremont to Austin for $4000', network[0])
    assert 'max_budget_cents' not in fields and any('budget' in q for q in questions)


def test_stop_and_direct_phrasings(network):
    fields, _ = demo_extract('10 pallets Fremont to Austin with 1 stop max', network[0])
    assert fields['max_stops'] == 1
    fields, _ = demo_extract('10 pallets Fremont to Austin, direct if possible', network[0])
    assert fields['prefer_direct'] and 'max_stops' not in fields


def test_shared_cargo_vocabulary_and_negation(network):
    from app.rag import tokens
    fields, _ = demo_extract('10 pallets of frozen food Fremont to Austin', network[0])
    assert fields['required_capabilities'] == ['refrigerated']
    fields, _ = demo_extract('10 pallets of lithium batteries Fremont to Austin', network[0])
    assert fields['required_capabilities'] == ['hazmat']
    fields, _ = demo_extract('10 pallets Fremont to Austin, non-hazardous', network[0])
    assert 'required_capabilities' not in fields and fields['remove_capabilities'] == ['hazmat']
    assert 'refrigerated' in tokens('frozen goods') and 'hazmat' in tokens('lithium batteries')


def test_relative_deadline_needs_a_start_time(network):
    from app.language import resolve_operations
    fields, questions = demo_extract('10 pallets Fremont to Austin within 3 days', network[0])
    assert fields['deadline_within_hours'] == 72 and not questions
    resolved, more, _ = resolve_operations(fields, {}, None)
    assert 'delivery_deadline' not in resolved and more
    fields, _ = demo_extract('10 pallets Fremont to Austin, 2-day delivery, ready 2026-11-01T06:00:00Z', network[0])
    resolved, more, assumptions = resolve_operations(fields, {}, None)
    assert resolved['delivery_deadline'].startswith('2026-11-03T06:00') and not more and assumptions


def test_typos_in_hubs_and_cargo_are_corrected(network):
    from app.parser import normalize_hub
    fields, questions = demo_extract('12 pallets from Fremnot to Austn, fragle', network[0])
    assert (fields['origin'], fields['destination'], fields['required_capabilities']) == ('FRE', 'AUS', ['fragile']) and not questions
    fields, _ = demo_extract('5 pallets from San Antonoi to Huoston, refridgerated', network[0])
    assert (fields['origin'], fields['destination'], fields['required_capabilities']) == ('SAT', 'HOU', ['refrigerated'])
    assert normalize_hub('Seatle', network[0]) == 'SEA' and normalize_hub('Fremont, CA', network[0]) == 'FRE'


def test_ordinary_words_and_distant_typos_are_not_guessed(network):
    fields, questions = demo_extract('10 pallets from Fremont to Austin and settle on a dedicated carrier', network[0])
    assert (fields['origin'], fields['destination']) == ('FRE', 'AUS') and 'required_capabilities' not in fields and not questions
    fields, questions = demo_extract('10 pallets from Poland to Austin', network[0])
    assert 'origin' not in fields and any('Portland' in q for q in questions)


def test_typo_equally_close_to_two_hubs_is_asked():
    import json
    from app.fuzzy import correct_hubs
    hubs = {'AAA': {'name': 'Marion', 'aliases': json.dumps([])}, 'BBB': {'name': 'Marlon', 'aliases': json.dumps([])}}
    _, fixes, questions = correct_hubs('ship to marjon', hubs)
    assert not fixes and questions and 'Marion' in questions[0] and 'Marlon' in questions[0]
