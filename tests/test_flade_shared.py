from core.services.flade_shared import shared_error


def example():
    return {'type': 'box', 'children': [
        {'type': 'control', 'fields': [{'kind':'slider','bind':'ram','min':16,'max':128,'value':32}]},
        {'type':'stats','items':[{'value':'8'}]},
    ], 'shared': {'bindings':[{'bind':'ram','owner':0}], 'derived':[{'bind':'free','expr':'ram - 24'}],
                  'projections':[{'child':1,'path':['items',0,'value'],'expr':'free'}]}}


def test_shared_contract_accepts_capacity_and_rejects_bad_dependencies():
    assert shared_error(example()) == ''
    for expr in ['missing + 1','free + 1','ram.constructor','1 / 0','pow(2,999999)']:
        data = example()
        data['shared']['derived'][0]['expr'] = expr
        assert shared_error(data)


def test_shared_rejects_duplicates_bounds_and_action_targets():
    data = example()
    data['shared']['bindings'] *= 2
    assert shared_error(data)
    data = example()
    data['children'][0]['fields'][0]['value'] = 999
    assert shared_error(data)
    data = example()
    data['shared']['projections'][0]['path'] = ['arguments','ram']
    assert shared_error(data)


def test_frozen_offline_capacity_fixture_validates():
    import json
    from pathlib import Path
    fixture = json.loads((Path(__file__).parents[1] / 'docs/analysis/iu2-s1s4/capacity-shared.json').read_text())
    assert shared_error(fixture) == ''
    assert 'Synthetic offline fixture' in fixture['title']


def test_scene_projection_outside_existing_bounds_is_rejected():
    import json
    from pathlib import Path
    from core.services.flade_shared import shared_error
    data = json.loads(Path('docs/analysis/iu2-s1s4/capacity-shared.json').read_text())
    for p in data['shared']['projections']:
        if data['children'][p['child']]['type'] == 'scene':
            p['expr'] = '1000'
    assert shared_error(data)
