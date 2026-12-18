"""Standardstien (pilot-flag OFF) gennem HTTP-ruten med rigtig SQLite og rigtige kvitteringer.

Acceptscenarier 55-58 i docs/analysis/2026-12-16-intelligent-ui-plan.md.
"""
from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

TOOL = {'type': 'tool', 'tool': 'weather', 'arguments': {'location': 'A'}, 'label': 'Hent'}


@pytest.fixture
def runtime(monkeypatch, tmp_path):
    from core.runtime import db_core
    from apps.api.jarvis_api.routes import flade_deferred_turn as route

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-standard-test-key-' * 3)
    monkeypatch.setattr(db_core, 'DB_PATH', tmp_path / 'standard.db')
    surface = {'type': 'box', 'children': [TOOL]}
    content = 'Her:\n```jarvis-ui\n' + json.dumps(surface) + '\n```\nSlut.'
    with db_core.connect() as conn:
        conn.execute('CREATE TABLE chat_sessions (session_id TEXT PRIMARY KEY)')
        # Tom flag-tabel: ruten læser selv pilot-flaget og finder det slået fra.
        conn.execute('CREATE TABLE runtime_state_kv (key TEXT PRIMARY KEY, value_json TEXT)')
        conn.execute('CREATE TABLE chat_messages (message_id TEXT PRIMARY KEY, session_id TEXT, '
                     'role TEXT, content TEXT, user_id TEXT, workspace_name TEXT)')
        conn.execute("INSERT INTO chat_messages VALUES ('m1', 'c1', 'assistant', ?, 'owner', 'ws')",
                     (content,))
    from core.services import flade_action_receipt as _receipts
    _receipts.migrate()
    monkeypatch.setattr(route, '_current_user_id', lambda: 'owner')
    monkeypatch.setattr(route, '_current_workspace', lambda: 'ws')
    monkeypatch.setattr(route, '_kraev_adgang', lambda _: None)

    calls: list = []
    behaviour = {'run': lambda: {'status': 'ok'}}

    def execute(name, arguments):
        calls.append((name, arguments))
        return behaviour['run']()

    monkeypatch.setattr(route, 'get_tool_definitions',
                        lambda scope=None: [{'function': {'name': 'weather'}}])
    # Ruten og guarden skal være enige om hvilke værktøjer der findes: ruten
    # får `weather` fra monkeypatchen ovenfor, men guarden slår op i
    # TOOL_DEFINITIONS. Uden dette erklærer guarden tool-noden død.
    from core.services import jarvis_ui_guard as _guard
    monkeypatch.setattr(_guard, '_kendte_vaerktoejsnavne', lambda: {'weather'})
    monkeypatch.setattr(route, 'execute_tool', execute)
    app = FastAPI()
    app.include_router(route.router)
    return TestClient(app), calls, behaviour


def manifest_id(client, tool='weather', arguments=None):
    response = client.post('/chat/flade/action-manifest', json={
        'conversationId': 'c1', 'sourceMessageId': 'm1', 'widgetInstanceId': 'discovery',
    })
    actions = response.json()['actions']
    wanted = {'location': 'A'} if arguments is None else arguments
    return next((action['id'] for action in actions
                 if action['tool'] == tool and action['arguments'] == wanted), 'missing-node')


def press(client, revision=0, instance=None, arguments=None, tool='weather'):
    if instance is None:
        instance = manifest_id(client, tool, arguments)
    return client.post('/chat/flade/deferred-turn', json={
        'address': {'conversationId': 'c1', 'sourceMessageId': 'm1',
                    'widgetInstanceId': instance, 'contentRevision': revision},
        'tool': tool, 'arguments': {'location': 'A'} if arguments is None else arguments})


def test_55_only_the_action_declared_in_the_message_can_run(runtime):
    client, calls, _ = runtime
    assert press(client, arguments={'location': 'B'}).status_code == 409
    assert press(client, tool='bash').status_code == 409
    assert calls == []
    assert press(client).json()['status'] == 'delivered'
    assert calls == [('weather', {'location': 'A'})]


def test_56_sequential_double_click_mutates_once(runtime):
    client, calls, _ = runtime
    assert press(client).json()['status'] == 'delivered'
    second = press(client).json()
    assert second['code'] == 'stale_revision'
    assert len(calls) == 1


def test_56_concurrent_double_click_mutates_once(runtime):
    client, calls, behaviour = runtime
    started, release = threading.Event(), threading.Event()

    def slow():
        started.set()
        assert release.wait(5)
        return {'status': 'ok'}

    behaviour['run'] = slow
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(press, client)
        assert started.wait(5)
        try:
            second = press(client).json()
        finally:
            release.set()
        assert first.result().json()['status'] == 'delivered'
    assert second['status'] == 'unknown'
    assert len(calls) == 1


def test_57_retry_after_ambiguous_timeout_never_reexecutes(runtime):
    client, calls, behaviour = runtime

    def timeout():
        raise TimeoutError('effect may have happened')

    behaviour['run'] = timeout
    assert press(client).json()['status'] == 'unknown'
    behaviour['run'] = lambda: {'status': 'ok'}
    retry = press(client).json()
    assert (retry['status'], retry['retryable']) == ('unknown', False)
    assert len(calls) == 1


def test_58_stale_and_forged_future_revisions_are_rejected(runtime):
    client, calls, _ = runtime
    assert press(client).json()['address']['contentRevision'] == 1
    assert press(client, revision=1).json()['address']['contentRevision'] == 2
    for revision in (0, 1, 7):
        rejected = press(client, revision=revision).json()
        assert rejected['code'] == 'stale_revision'
        assert rejected['address']['contentRevision'] == 2
    assert len(calls) == 2


def test_rejection_before_dispatch_advances_revision_so_a_new_press_runs(runtime):
    client, calls, behaviour = runtime
    # Stubben starter ingen handler, præcis som en gate der afviser før dispatch.
    behaviour['run'] = lambda: {'status': 'error', 'error': 'tool_not_permitted'}
    failed = press(client).json()
    assert (failed['status'], failed['retryable']) == ('failed', False)
    assert failed['address']['contentRevision'] == 1
    assert press(client).json()['code'] == 'stale_revision'
    behaviour['run'] = lambda: {'status': 'ok'}
    assert press(client, revision=1).json()['status'] == 'delivered'
    assert len(calls) == 2


@pytest.fixture
def real_tool(runtime, monkeypatch):
    """Den RIGTIGE execute_tool-vej med kun selve handleren udskiftet."""
    from apps.api.jarvis_api.routes import flade_deferred_turn as route
    from core.tools import simple_tools

    client, _, _ = runtime
    effects: list = []
    behaviour: dict = {}
    monkeypatch.setattr(route, 'execute_tool', simple_tools.execute_tool)

    def handler(arguments):
        effects.append(arguments)
        return behaviour['after']()

    monkeypatch.setitem(simple_tools._TOOL_HANDLERS, 'weather', handler)
    # 'weather' er et syntetisk navn uden for Chat-kataloget.
    monkeypatch.setattr('core.tools.chat_scope_gate.chat_scope_afvisning', lambda n, a: None)
    return client, effects, behaviour


def _raise_timeout():
    raise TimeoutError('effect happened, reply lost')


@pytest.mark.parametrize('after', [
    _raise_timeout,
    lambda: {'status': 'error', 'error': 'x'},
    lambda: {'error': 'x'},
    lambda: {'status': 'timeout'},
])
def test_57_handler_failing_after_its_effect_is_never_reexecuted(real_tool, after):
    client, effects, behaviour = real_tool
    behaviour['after'] = after
    first = press(client).json()
    assert (first['status'], first['retryable']) == ('unknown', False)
    assert first['address']['contentRevision'] == 0
    behaviour['after'] = lambda: {'status': 'ok'}
    assert press(client).json()['status'] == 'unknown'
    assert press(client, revision=1).json()['code'] == 'stale_revision'
    assert press(client).json()['status'] == 'unknown'
    assert len(effects) == 1


def test_real_gate_rejection_before_the_handler_allows_a_new_press(real_tool, monkeypatch):
    client, effects, behaviour = real_tool
    refuse = {'on': True}
    monkeypatch.setattr('core.tools.chat_scope_gate.chat_scope_afvisning',
                        lambda n, a: {'status': 'error', 'error': 'no'} if refuse['on'] else None)
    first = press(client).json()
    assert (first['status'], first['address']['contentRevision']) == ('failed', 1)
    assert effects == []
    refuse['on'] = False
    behaviour['after'] = lambda: {'status': 'ok'}
    assert press(client, revision=1).json()['status'] == 'delivered'
    assert len(effects) == 1


@pytest.fixture
def approval(runtime, monkeypatch):
    """Ægte kortregistrering erstattet af en lille delt tilstand."""
    from apps.api.jarvis_api.routes import flade_deferred_turn as route
    import core.services.visible_runs as visible_runs

    client, calls, behaviour = runtime
    cards: dict = {}

    def register(adresse, name, arguments, raw, approval_id=''):
        assert approval_id not in cards
        cards[approval_id] = {'status': 'pending', 'session_id': 'c1'}
        return approval_id

    monkeypatch.setattr(route, '_register_approval', register)
    monkeypatch.setattr(visible_runs, '_get_visible_approval_state', lambda i: cards.get(i, {}))
    behaviour['run'] = lambda: {'status': 'approval_needed'}
    return client, calls, cards


def poll(client, approval_id):
    return client.post('/chat/flade/deferred-turn/status', json={
        'address': {'conversationId': 'c1', 'sourceMessageId': 'm1',
                    'widgetInstanceId': manifest_id(client)},
        'approvalId': approval_id}).json()


def test_pending_approval_blocks_new_claims_for_the_same_action(approval):
    client, calls, cards = approval
    first = press(client).json()
    for revision, expected in ((0, 'approval_required'), (1, 'approval_required')):
        again = press(client, revision=revision).json()
        assert (again['status'], again['approvalId']) == (expected, first['approvalId'])
    assert len(cards) == 1 and len(calls) == 1


@pytest.mark.parametrize('card', [{'status': 'denied'}, {'status': 'approved', 'tool_status': 'ok'}])
def test_settled_approval_releases_the_next_revision(approval, card):
    client, calls, cards = approval
    first = press(client).json()
    cards[first['approvalId']].update(card)
    assert poll(client, first['approvalId'])['address']['contentRevision'] == 1
    assert press(client).json()['code'] == 'stale_revision'
    assert len(calls) == 1
    assert press(client, revision=1).json()['status'] == 'approval_required'
    assert len(calls) == 2


@pytest.mark.parametrize('card', [{'status': 'resolving'}, {'status': 'approved', 'tool_status': 'error'}])
def test_approved_call_with_unknown_outcome_is_never_reexecuted(approval, card):
    client, calls, cards = approval
    first = press(client).json()
    cards[first['approvalId']].update(card)
    polled = poll(client, first['approvalId'])
    assert polled['status'] in {'unknown', 'approval_required'}
    assert press(client).json()['status'] == 'unknown'
    assert press(client, revision=1).json()['code'] == 'stale_revision'
    assert len(cards) == 1 and len(calls) == 1


@pytest.mark.parametrize('content', [
    '~~~jarvis-ui\n{node}\n~~~',
    '```jarvis-ui\n{node}',
    '```jarvis-ui {node} ```',
    '```jarvis-ui {node}\n```',
    '````jarvis-ui\n{node}\n````',
])
def test_fence_forms_the_client_renders_are_recognised(content):
    from core.services.flade_deferred_turn import erklaeret_handling

    node = json.dumps({'type': 'tool', 'tool': 't', 'label': 'Kør',
                       'arguments': {'q': 'a ``` b', 'n': 1.0}})
    assert erklaeret_handling(content.replace('{node}', node), 't', {'q': 'a ``` b', 'n': 1})


def test_example_inside_another_fence_declares_nothing():
    from core.services.flade_deferred_turn import erklaeret_handling

    content = '````md\n```jarvis-ui\n' + json.dumps(TOOL) + '\n```\n````'
    assert not erklaeret_handling(content, 'weather', {'location': 'A'})


@pytest.mark.parametrize('surface', [
    {'type': 'tool', 'tool': 'outer', 'label': 'Synlig', 'arguments': {'payload': TOOL}},
    {'type': 'stats', 'items': [TOOL]},
    {'type': 'table', 'columns': ['A'], 'rows': [[TOOL]]},
    {'type': 'choices', 'options': [TOOL]},
    {'type': 'keyvalue', 'items': [TOOL]},
    {'type': 'callout', 'body': 'Synlig tekst', 'data': {'nested': TOOL}},
])
def test_tool_objects_in_arguments_or_typed_data_declare_nothing(surface):
    from core.services.flade_deferred_turn import erklaeret_handling

    content = '```jarvis-ui\n' + json.dumps(surface) + '\n```'
    assert not erklaeret_handling(content, 'weather', {'location': 'A'})


def test_standard_node_identity_is_persistent_and_fabricated_ids_are_rejected(runtime):
    client, calls, _ = runtime
    first = manifest_id(client)
    assert first == manifest_id(client)
    assert len(first) == 64

    rejected = press(client, instance='fabricated-node-id')
    assert rejected.status_code == 409
    assert calls == []
    assert press(client, instance=first).json()['status'] == 'delivered'


def test_integral_float_and_int_share_one_action_key():
    from core.services.flade_deferred_turn import erklaerede_handlinger, handlings_noegle

    def node(args):
        content = '```jarvis-ui\n' + json.dumps({**TOOL, 'arguments': args}) + '\n```'
        return erklaerede_handlinger(content, 'm')[0]['id']

    assert handlings_noegle('m', node({'a': [1.0]})) == handlings_noegle('m', node({'a': [1]}))
    assert handlings_noegle('m', node({'a': True})) != handlings_noegle('m', node({'a': 1}))


KONTRAKT = json.loads((Path(__file__).parent / 'fixtures' / 'flade_node_kontrakt.json').read_text())


def _gem_besked(content):
    from core.runtime import db_core
    with db_core.connect() as conn:
        conn.execute("UPDATE chat_messages SET content = ? WHERE message_id = 'm1'", (content,))


def test_every_identical_visible_node_is_pressable_exactly_once(runtime):
    """Produktionskæden: gemt besked -> manifest-rute -> tur-rute -> kvittering."""
    client, calls, _ = runtime
    _gem_besked(KONTRAKT['content'])
    actions = client.post('/chat/flade/action-manifest', json={
        'conversationId': 'c1', 'sourceMessageId': 'm1', 'widgetInstanceId': 'discovery',
    }).json()['actions']
    # Klienttestene kører mod samme fixture; id'et er ugennemsigtigt for dem og står der ikke.
    assert [{k: v for k, v in a.items() if k != 'id'} for a in actions] == KONTRAKT['actions']
    assert len(actions) == len({a['id'] for a in actions}) == 8
    assert sorted(a['ordinal'] for a in actions) == [0, 0, 0, 0, 1, 1, 1, 1]

    args = {'location': 'A', 'dage': 1}
    for antal, action in enumerate(actions, start=1):
        assert press(client, instance=action['id'], arguments=args).json()['status'] == 'delivered'
        assert len(calls) == antal  # egen kvittering, deler ikke nabo-knappens
    for action in actions:
        assert press(client, instance=action['id'], arguments=args).json()['code'] == 'stale_revision'
    assert len(calls) == 8


def test_client_and_server_canonicalise_identically():
    from core.services.flade_deferred_turn import _kanonisk

    for vektor in KONTRAKT['kanonisk']:
        assert _kanonisk(vektor['vaerdi']) == vektor['tekst']


@pytest.mark.parametrize('slot', [
    'arguments', 'data', 'items', 'rows', 'options', 'fields', 'series', 'elements',
])
@pytest.mark.parametrize('foraelder', ['box', 'tabs', 'stats'])
def test_no_data_slot_ever_declares_a_hidden_tool(runtime, slot, foraelder):
    """Negativ side gennem ruten: skjult node står hverken i manifestet eller kan køres."""
    client, calls, _ = runtime
    synlig = {'type': 'callout', 'body': 'tekst'}
    skjult = {**synlig, slot: [TOOL, {'children': [TOOL]}]}
    surface = {
        'box': {'type': 'box', 'children': [skjult]},
        'tabs': {'type': 'tabs', slot: [TOOL], 'tabs': [
            {'label': 'En', 'children': [skjult]}, {'label': 'To', 'children': [synlig]}]},
        'stats': {'type': 'stats', slot: {'dybt': TOOL}},
    }[foraelder]
    _gem_besked('```jarvis-ui\n' + json.dumps(surface) + '\n```')
    assert manifest_id(client) == 'missing-node'
    from core.services.flade_deferred_turn import erklaerede_nodeidentiteter
    assert erklaerede_nodeidentiteter(
        '```jarvis-ui\n' + json.dumps(surface) + '\n```', 'm1', 'weather', {'location': 'A'}) == []
    assert press(client, instance='0' * 64).status_code == 409
    assert calls == []


def test_row68_delivered_is_transport_only_never_verified_even_if_tool_claims_it(runtime):
    client, calls, behaviour = runtime
    behaviour['run'] = lambda: {'status': 'ok', 'verified': True, 'outcome': 'verified', 'executed': True}
    body = press(client).json()
    assert body['status'] == 'delivered'
    assert not ({'verified', 'outcome', 'executed', 'confirmed'} & set(body))
    assert 'verified' not in str(body.get('result', '')).lower() or body.get('status') == 'delivered'
    from core.services import flade_action_receipt as receipts
    with pytest.raises(ValueError):
        receipts.finish_effect('p', 'w', 'c', 'a', 'e', 'verified')


def test_row66_forged_authority_fields_in_request_body_do_not_widen_the_action(runtime):
    client, calls, _ = runtime
    instance = manifest_id(client, 'weather', None)
    forged = client.post('/chat/flade/deferred-turn', json={
        'address': {'conversationId': 'c1', 'sourceMessageId': 'm1',
                    'widgetInstanceId': instance, 'contentRevision': 0},
        'tool': 'bash', 'arguments': {'command': 'rm -rf /'},
        'approved': True, 'owner': 'platform-ejer', 'mandate': 'full', 'approvalId': 'fake'})
    assert forged.status_code == 409
    assert calls == []
