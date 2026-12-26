from core.services.flade_semantic_fallback import semantic_fallback


def test_box_preserves_all_visible_children_but_refuses_unknown_or_hidden_content():
    import json
    def fence(data):
        return '```jarvis-ui\n' + json.dumps(data, ensure_ascii=False) + '\n```'
    data = {'type': 'box', 'title': 'Overblik', 'retning': 'grid', 'children': [
        {'type': 'stats', 'items': [{'label': 'Antal', 'value': '42'}]},
        {'type': 'callout', 'body': 'Færdig', 'tone': 'success'}]}
    assert semantic_fallback(fence(data)) == 'Overblik\n- Antal: 42\nSucces\nFærdig'
    assert not semantic_fallback(fence({**data, 'hidden': 'secret'}))
    assert not semantic_fallback(fence({**data, 'children': [data['children'][0], {'type': 'unknown', 'secret': 'x'}]}))
    assert not semantic_fallback(fence({**data, 'children': data['children'] * 5}))
    assert not semantic_fallback(fence({**data, 'children': [{'type': 'tabs', 'tabs': []}]}))
    child = {'type': 'stats', 'items': [{'label': 'Antal', 'value': '42'}]}
    for _ in range(3):
        child = {'type': 'box', 'children': [child]}
    assert semantic_fallback(fence(child)) == '- Antal: 42'
    assert not semantic_fallback(fence({'type': 'box', 'children': [child]}))


def test_box_fallback_uses_real_validated_release_span():
    import json
    from core.services.flade_stream_gate import FladeReleaseGate
    data = {'type': 'box', 'title': 'Overblik', 'children': [
        {'type': 'stats', 'items': [{'label': 'Antal', 'value': '42'}]},
        {'type': 'callout', 'body': 'Færdig'}]}
    fence = '```jarvis-ui\n' + json.dumps(data, ensure_ascii=False) + '\n```'
    result = FladeReleaseGate(identity_enabled=True, fail_closed=True).feed_structured(fence)
    assert len(result.surfaces) == 1
    surface = result.surfaces[0]
    assert semantic_fallback(result.text[surface.start:surface.end]) == 'Overblik\n- Antal: 42\nInformation\nFærdig'


def test_decision_alias_preserves_visible_options_without_private_prompts():
    import json
    def fence(data):
        return '```jarvis-ui\n' + json.dumps(data, ensure_ascii=False) + '\n```'
    data = {'type': 'beslutningsvalg', 'title': 'Vælg', 'options': [
        {'label': 'Første', 'prompt': 'skjult instruktion'}, {'label': 'Anden'}]}
    assert semantic_fallback(fence(data)) == 'Vælg\n- Første\n- Anden\nValgene kan ikke udføres her.'
    assert not semantic_fallback(fence({**data, 'secret': 'skjult'}))
    assert not semantic_fallback(fence({**data, 'options': [{'label': 'Første', 'hidden': 'skjult'}]}))
    assert not semantic_fallback(fence({**data, 'options': [{'label': 'x' * 121}]}))


def test_stats_preserves_explicit_title_labels_values_and_details():
    fence = '```jarvis-ui\n{"type":"stats","title":"Måling","items":[{"label":"Tid","value":"3 ms","detail":"p95"},{"label":"Andel","value":"42 %"}]}\n```'
    assert semantic_fallback(fence) == 'Måling\n- Tid: 3 ms (p95)\n- Andel: 42 %'


def test_comparison_preserves_each_column_and_value():
    fence = '```jarvis-ui\n{"type":"comparison","title":"Valg","columns":["A","B"],"rows":[{"label":"Tid","values":["1","2"]}]}\n```'
    assert semantic_fallback(fence) == 'Valg\n- Tid: A: 1; B: 2'


def test_unknown_fields_complexity_and_unsafe_markup_fail_closed():
    assert not semantic_fallback('```jarvis-ui\n{"type":"stats","items":[{"label":"x","value":"y","secret":"hidden"}]}\n```')
    assert not semantic_fallback('```jarvis-ui\n{"type":"stats","items":[{"label":"[x](https://bad)","value":"y"}]}\n```')
    assert not semantic_fallback('```jarvis-ui\n{"type":"stats","title":"$x$","items":[{"label":"x","value":"y"}]}\n```')
    assert not semantic_fallback('```jarvis-ui\n{"type":"stats","title":"x&amp;y","items":[{"label":"x","value":"y"}]}\n```')
    assert not semantic_fallback('```jarvis-ui\n{"type":"stats","title":"x\\u2028y","items":[{"label":"x","value":"y"}]}\n```')
    assert not semantic_fallback('```jarvis-ui\n{"type":"stats","items":[{"label":"x","value":42}]}\n```')
    assert not semantic_fallback('```jarvis-ui\n{"type":"unknown"}\n```')
    assert not semantic_fallback('```jarvis-ui\n' + 'x'*20001 + '\n```')


def test_fallback_rejects_fields_beyond_the_renderer_limits():
    import json
    def fence(data):
        return '```jarvis-ui\n' + json.dumps(data) + '\n```'
    assert not semantic_fallback(fence({'type': 'stats', 'items': [{'label': str(i), 'value': 'v'} for i in range(9)]}))
    assert not semantic_fallback(fence({'type': 'comparison', 'columns': ['a', 'b', 'c', 'd', 'e'], 'rows': [{'label': 'r', 'values': ['1'] * 5}]}))
    assert not semantic_fallback(fence({'type': 'comparison', 'columns': ['a', 'b'], 'rows': [{'label': str(i), 'values': ['1', '2']} for i in range(13)]}))


def test_fallback_rejects_text_that_the_renderer_would_clip_in_utf16():
    import json
    def fence(data):
        return '```jarvis-ui\n' + json.dumps(data, ensure_ascii=False) + '\n```'
    assert not semantic_fallback(fence({'type': 'stats', 'title': 'a' * 121, 'items': [{'label': 'l', 'value': 'v'}]}))
    assert not semantic_fallback(fence({'type': 'stats', 'items': [{'label': '😀' * 41, 'value': 'v'}]}))
    assert not semantic_fallback(fence({'type': 'comparison', 'columns': ['a' * 81, 'b'], 'rows': [{'label': 'r', 'values': ['1', '2']}]}))


def test_callout_and_keyvalue_preserve_only_classified_visible_fields():
    callout = '```jarvis-ui\n{"type":"callout","tone":"warning","title":"Bemærk","body":"Fristen er i morgen"}\n```'
    assert semantic_fallback(callout) == 'Advarsel\nBemærk\nFristen er i morgen'
    keyvalue = '```jarvis-ui\n{"type":"keyvalue","title":"Fakta","items":[{"key":"Status","value":"Klar","detail":"Godkendt"}]}\n```'
    assert semantic_fallback(keyvalue) == 'Fakta\n- Status: Klar (Godkendt)'
    assert not semantic_fallback(callout.replace('"tone":"warning"', '"tone":"warning","secret":"hidden"'))
    assert not semantic_fallback(keyvalue.replace('"key":"Status"', '"key":"Status","label":"hidden"'))


def test_timeline_preserves_time_title_detail_and_status():
    fence = '```jarvis-ui\n{"type":"timeline","title":"Plan","items":[{"time":"Nu","title":"Byg","detail":"Først","status":"current"},{"title":"Test","status":"next"}]}\n```'
    assert semantic_fallback(fence) == 'Plan\n- Nu: Byg (Først) — I gang\n- Test — Næste'


def test_chart_preserves_every_labeled_integer_point_and_series():
    fence = '```jarvis-ui\n{"type":"chart","title":"Forløb","kind":"bar","xLabels":["Man","Tir"],"series":[{"name":"A","values":[3,-2]},{"name":"B","values":[4,5]}]}\n```'
    assert semantic_fallback(fence) == 'Forløb\nSøjlediagram\n- A: Man: 3; Tir: -2\n- B: Man: 4; Tir: 5'


def test_timeline_and_chart_refuse_hidden_unknown_and_ambiguous_values():
    import json
    def fence(data):
        return '```jarvis-ui\n' + json.dumps(data, ensure_ascii=False) + '\n```'
    assert not semantic_fallback(fence({'type':'timeline','items':[{'title':'T','secret':'x'}]}))
    assert not semantic_fallback(fence({'type':'timeline','items':[{'title':'T'}] * 13}))
    chart = {'type':'chart','xLabels':['A','B'],'series':[{'name':'S','values':[1,2]}]}
    assert not semantic_fallback(fence({**chart, 'labels':['x','y']}))
    assert not semantic_fallback(fence({**chart, 'series':[{'name':'S','values':[1,2], 'secret':'x'}]}))
    assert not semantic_fallback(fence({**chart, 'series':[{'name':'S','values':[1,2,3]}]}))
    assert not semantic_fallback(fence({**chart, 'series':[{'name':'S','values':[1.5,2]}]}))
    assert not semantic_fallback(fence({'type':'form','fields':[{'kind':'toggle','bind':'x','label':'Test','value':True,'secret':'hidden'}]}))


def test_chart_aliases_and_renderer_caps_are_explicit():
    import json
    def fence(data):
        return '```jarvis-ui\n' + json.dumps(data) + '\n```'
    data = {'type':'chart','labels':['A','B'],'series':[{'name':'S','points':[1,2]}]}
    assert semantic_fallback(fence(data)) == 'Linjediagram\n- S: A: 1; B: 2'
    assert not semantic_fallback(fence({**data, 'series': data['series'] * 5}))
    assert not semantic_fallback(fence({**data, 'labels': ['A'] * 9, 'series':[{'name':'S','points':[1]*9}]}))
    assert not semantic_fallback(fence({**data, 'series':[{'name':'S','points':[True,2]}]}))
    assert not semantic_fallback(fence({**data, 'series':[{'name':'S','points':[2**53,2]}]}))
    assert not semantic_fallback(fence({**data, 'series':[{'name':'S','values':[1,2],'points':[1,2]}]}))


def test_progress_and_table_preserve_visible_facts_and_reject_hidden_fields():
    import json
    def fence(data):
        return '```jarvis-ui\n' + json.dumps(data, ensure_ascii=False) + '\n```'
    progress = {'type':'progress', 'title':'Status', 'items':[{'label':'Test','value':3,'max':5,'detail':'Klar'}]}
    table = {'type':'table', 'title':'Data', 'columns':['Navn','Antal'], 'rows':[['A','2'], ['B','4']]}
    assert semantic_fallback(fence(progress)) == 'Status\n- Test: 3 / 5 (Klar)'
    assert semantic_fallback(fence(table)) == 'Data\n- Navn: A; Antal: 2\n- Navn: B; Antal: 4'
    assert not semantic_fallback(fence({**progress, 'hidden':'x'}))
    assert not semantic_fallback(fence({**progress, 'items':[{'label':'Test','value':3,'secret':'x'}]}))
    assert not semantic_fallback(fence({**progress, 'items':[{'label':'Test','value':True}]}))
    assert not semantic_fallback(fence({**table, 'rows':[['A','2','hidden']]}))
    assert not semantic_fallback(fence({**table, 'columns':['x'] * 13, 'rows':[['x'] * 13]}))


def test_progress_and_table_fallback_uses_real_validated_gate_spans():
    import json
    from core.services.flade_stream_gate import FladeReleaseGate
    cases = [
        ({'type':'progress', 'items':[{'label':'Test','value':3,'max':5}]}, '- Test: 3 / 5'),
        ({'type':'table', 'columns':['A','B'], 'rows':[['1','2']]}, '- A: 1; B: 2'),
    ]
    for payload, expected in cases:
        fence = '```jarvis-ui\n' + json.dumps(payload) + '\n```'
        gate = FladeReleaseGate(identity_enabled=True, fail_closed=True)
        result = gate.feed_structured(fence)
        assert len(result.surfaces) == 1
        surface = result.surfaces[0]
        assert semantic_fallback(result.text[surface.start:surface.end]) == expected


def test_form_fallback_describes_only_initial_values_and_visible_options():
    import json
    def fence(data):
        return '```jarvis-ui\n' + json.dumps(data, ensure_ascii=False) + '\n```'
    data = {'type':'form','title':'Vælg','fields':[
        {'kind':'text','text':'Start her'},
        {'kind':'slider','bind':'amount','label':'Antal','min':0,'max':10,'step':2,'value':4},
        {'kind':'select','bind':'choice','label':'Farve','options':['Rød','Blå'],'value':'Blå'},
        {'kind':'toggle','bind':'enabled','label':'Aktiv','value':True}]}
    assert semantic_fallback(fence(data)) == ('Vælg\nStartværdier:\nStart her\n- Antal: 4 (0–10, trin 2)\n'
        '- Farve: Blå (muligheder: Rød, Blå)\n- Aktiv: Til')
    assert not semantic_fallback(fence({**data, 'hidden':'secret'}))
    assert not semantic_fallback(fence({**data, 'fields':data['fields'] + [{'kind':'toggle','bind':'amount','label':'X'}]}))
    assert not semantic_fallback(fence({**data, 'fields':[{'kind':'text','text':'{amount}'}, data['fields'][1]]}))
    assert not semantic_fallback(fence({**data, 'fields':[{'kind':'toggle','bind':'enabled','label':'Aktiv','value':True,'secret':'hidden'}]}))


def test_form_projection_uses_guard_validated_release_span():
    import json
    from core.services.flade_stream_gate import FladeReleaseGate
    payload = {'type':'form','title':'Vælg','fields':[{'kind':'toggle','bind':'active','label':'Aktiv','value':True}]}
    fence = '```jarvis-ui\n' + json.dumps(payload, ensure_ascii=False) + '\n```'
    result = FladeReleaseGate(identity_enabled=True, fail_closed=True).feed_structured(fence)
    assert len(result.surfaces) == 1
    surface = result.surfaces[0]
    assert semantic_fallback(result.text[surface.start:surface.end]) == 'Vælg\nStartværdier:\n- Aktiv: Til'


def test_quote_and_delivery_status_preserve_visible_facts():
    import json
    def fence(data): return '```jarvis-ui\n' + json.dumps(data, ensure_ascii=False) + '\n```'
    quote = {'type':'quote','title':'Citat','text':'Eksempel','source':'Kilden'}
    delivery = {'type':'leverance-status','title':'Plan','items':[{'label':'Test','status':'leveret','bevis':'Godkendt'},{'label':'Drift','status':'naeste'}]}
    assert semantic_fallback(fence(quote)) == 'Citat\nEksempel\nKilde: Kilden'
    assert semantic_fallback(fence(delivery)) == 'Plan\n- Test: Leveret (Godkendt)\n- Drift: Næste'
    assert semantic_fallback(fence({**quote, 'href':'https://example.test'})) == (
        'Citat\nEksempel\nKilde: Kilden\nKildelinket kan ikke åbnes her.'
    )
    assert not semantic_fallback(fence({**delivery, 'items':[{'label':'X','secret':'hidden'}]}))


def test_quote_link_fallback_never_exposes_link_or_invents_a_source():
    import json
    def fence(data): return '```jarvis-ui\n' + json.dumps(data, ensure_ascii=False) + '\n```'
    quote = {'type': 'quote', 'text': 'Et citat', 'source': 'Kilden',
             'href': 'https://example.test/private-token'}
    result = semantic_fallback(fence(quote))
    assert result == 'Et citat\nKilde: Kilden\nKildelinket kan ikke åbnes her.'
    assert 'private-token' not in result
    assert semantic_fallback(fence({'type': 'quote', 'text': 'Et citat', 'href': quote['href']})) == 'Et citat'
    assert not semantic_fallback(fence({**quote, 'href': {'unexpected': 'value'}}))
    assert not semantic_fallback(fence({**quote, 'href': 'x' * 501}))


def test_quote_link_fallback_uses_validated_surface_without_releasing_url():
    import json
    from core.services.flade_stream_gate import FladeReleaseGate
    data = {'type': 'quote', 'text': 'Et citat', 'source': 'Kilden',
            'href': 'https://example.test/private-token'}
    fenced = '```jarvis-ui\n' + json.dumps(data) + '\n```'
    result = FladeReleaseGate(identity_enabled=True, fail_closed=True).feed_structured(fenced)
    assert len(result.surfaces) == 1
    surface = result.surfaces[0]
    assert semantic_fallback(result.text[surface.start:surface.end]) == (
        'Et citat\nKilde: Kilden\nKildelinket kan ikke åbnes her.'
    )


def test_tree_fallback_preserves_order_depth_name_and_visible_note():
    import json
    def fence(data): return '```jarvis-ui\n' + json.dumps(data, ensure_ascii=False) + '\n```'
    data = {'type':'tree','title':'Projekt','items':[{'name':'src','kind':'dir','depth':0},{'name':'app.py','kind':'file','depth':1,'note':'Klar'}]}
    assert semantic_fallback(fence(data)) == 'Projekt\n- Mappe: src\n  - Fil: app.py (Klar)'
    assert not semantic_fallback(fence({**data, 'items':[{'name':'X','depth':9}]}))
    assert not semantic_fallback(fence({**data, 'items':[{'name':'X','secret':'hidden'}]}))


def test_time_series_alias_projects_only_classified_chart_fields():
    import json
    def fence(data): return '```jarvis-ui\n' + json.dumps(data, ensure_ascii=False) + '\n```'
    data = {'type':'maaling-over-tid','title':'Målinger','xLabels':['A','B'],'series':[{'name':'S','values':[1,2]}]}
    assert semantic_fallback(fence(data)) == 'Målinger\nLinjediagram\n- S: A: 1; B: 2'
    assert not semantic_fallback(fence({**data, 'hidden':'secret'}))


def test_choices_fallback_lists_only_visible_labels_and_marks_actions_unavailable():
    import json
    def fence(data): return '```jarvis-ui\n' + json.dumps(data, ensure_ascii=False) + '\n```'
    data = {'type':'choices','title':'Vælg','options':[{'label':'Første','prompt':'SYNTHETIC-HIDDEN'}, {'label':'Andet','prompt':'ANOTHER-HIDDEN'}]}
    assert semantic_fallback(fence(data)) == 'Vælg\n- Første\n- Andet\nValgene kan ikke udføres her.'
    assert not semantic_fallback(fence({**data, 'options':[{'label':'Første','prompt':'hidden','secret':'x'}]}))
    assert not semantic_fallback(fence({**data, 'options':[{'label':'Første'}]}))


def test_location_and_tool_labels_fallback_without_private_arguments():
    import json
    def fence(data): return '```jarvis-ui\n' + json.dumps(data, ensure_ascii=False) + '\n```'
    location = {'type':'location', 'title':'Sted', 'address':'Torvet 4'}
    tool = {'type':'tool', 'title':'Handling', 'tool':'internal-action', 'label':'Kør', 'arguments':{'private':'SYNTHETIC-SECRET'}}
    assert semantic_fallback(fence(location)) == 'Sted\nTorvet 4\nKortet kan ikke åbnes her.'
    assert semantic_fallback(fence(tool)) == 'Handling\nKør\nHandlingen kan ikke udføres her.'
    assert not semantic_fallback(fence({**tool,'unexpected':'hidden'}))
    with_coordinates = {**location, 'latitude':55.1, 'longitude':12.1}
    assert semantic_fallback(fence(with_coordinates)) == 'Sted\nTorvet 4\nKortet kan ikke åbnes her.'
    assert not semantic_fallback(fence({**location, 'latitude':91, 'longitude':12.1}))
    assert not semantic_fallback(fence({**location, 'latitude':True, 'longitude':12.1}))
    assert not semantic_fallback(fence({**location, 'latitude':55.1}))
    assert not semantic_fallback(fence({**location, 'latitude':55.1, 'longitude':12.1, 'hidden':'private'}))
    from core.services.flade_stream_gate import FladeReleaseGate
    released = FladeReleaseGate(identity_enabled=True, fail_closed=True).feed_structured(fence(with_coordinates))
    assert len(released.surfaces) == 1
    surface = released.surfaces[0]
    assert semantic_fallback(released.text[surface.start:surface.end]) == 'Sted\nTorvet 4\nKortet kan ikke åbnes her.'


def test_fence_meta_giver_kun_sikker_type_og_titel():
    from core.services.flade_semantic_fallback import fence_meta
    f = lambda body: '```jarvis-ui\n' + body + '\n```'
    assert fence_meta(f('{"type":"comparison","title":"A mod B","columns":["A"]}')) == {'type': 'comparison', 'title': 'A mod B'}
    assert fence_meta(f('{"type":"stats","title":"**fed**"}')) == {'type': 'stats'}                # markup i titel udelades, typen bevares
    for daarlig in ('{"type":"Stats"}', '{"type":"x y"}', '{"type":5}', '{"title":"x"}', '[1]', '{"type":"a","type":"b"}', 'ikke json'):
        assert fence_meta(f(daarlig)) == {}
    assert fence_meta('ingen fence') == {} and fence_meta(None) == {} and fence_meta(f('{"type":"stats"}' + ' ' * 20_000)) == {}
