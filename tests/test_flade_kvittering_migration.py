"""Kvitteringer fra før nodenøglen: migration, rollback, genstart og samtidighed.

Alt går gennem HTTP-ruten med rigtig SQLite, i én proces. "Gammel server"
efterligner kaldesekvensen fra 1267d3f8a med den nuværende kvitteringskode;
"gammel pilot" gentager de kald piloten lavede før effektbindingen (``claim``
på klientens actionId). Rigtig gammel kode og rigtige nye processer:
test_flade_kvittering_proces.py.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.services import flade_action_receipt as receipts
from core.services.flade_deferred_turn import gammel_handlings_noegle
from tests.test_flade_deferred_turn_standard import TOOL, press, runtime  # noqa: F401

ARGS = {'location': 'A'}
SCOPE = ('owner', 'ws', 'c1')
GAMMEL = gammel_handlings_noegle('m1', 'weather', ARGS)


def _payload(revision):
    return {'sourceMessageId': 'm1', 'tool': 'weather', 'arguments': ARGS,
            'contentRevision': revision}


def gammel_server(client_revision=0, outcome='delivered'):
    """Et tryk på den gamle server; ``outcome=None`` er et afbrudt kald."""
    current = receipts.revision(*SCOPE, GAMMEL)
    if client_revision != current:
        return 'stale'
    state, _ = receipts.claim(*SCOPE, f'{GAMMEL}{current}', _payload(current))
    if state == 'claimed' and outcome:
        receipts.finish(*SCOPE, f'{GAMMEL}{current}', outcome)
    return state


def two_buttons():
    """Gem to identiske knapper og returnér deres node-id'er."""
    from core.runtime import db_core
    from core.services.flade_deferred_turn import erklaerede_handlinger
    content = '```jarvis-ui\n' + json.dumps({'type': 'box', 'children': [TOOL, TOOL]}) + '\n```'
    with db_core.connect() as conn:
        conn.execute("UPDATE chat_messages SET content=? WHERE message_id='m1'", (content,))
    return [h['id'] for h in erklaerede_handlinger(content, 'm1')]


def restarted(client):
    """Ny app og klient; kun SQLite overlever."""
    app = FastAPI()
    app.include_router(_route().router)
    return TestClient(app)


def _route():
    from apps.api.jarvis_api.routes import flade_deferred_turn
    return flade_deferred_turn


def test_legacy_key_format_is_frozen():
    assert gammel_handlings_noegle('m1', 'weather', ARGS) == 'std:' + hashlib.sha256(
        b'["m1","weather",{"location":"A"}]').hexdigest()[:32] + ':'


def test_migration_delivered_receipt_rejects_the_repeated_call(runtime):
    client, calls, _ = runtime
    assert gammel_server() == 'claimed'
    for instance in two_buttons():  # den gamle kvittering kan ikke pege på én af dem
        repeat = press(client, instance=instance).json()
        assert (repeat['code'], repeat['address']['contentRevision']) == ('stale_revision', 1)
    assert calls == []
    # Et bevidst nyt tryk på den viste revision virker som før opdateringen.
    assert press(client, revision=1).json()['status'] == 'delivered'
    assert press(client, revision=1).json()['code'] == 'stale_revision'
    assert len(calls) == 1


@pytest.mark.parametrize('outcome', [None, 'unknown'])
def test_unknown_legacy_outcome_is_never_executable(runtime, outcome):
    client, calls, _ = runtime
    gammel_server(outcome=outcome)
    buttons = two_buttons()
    for current in (client, restarted(client)):
        for instance in buttons:
            for revision in (0, 1, 2):
                answer = press(current, revision=revision, instance=instance).json()
                assert answer['status'] == 'unknown' or answer['code'] == 'stale_revision'
                assert answer['address']['contentRevision'] in (0, revision)
    assert calls == []


@pytest.mark.parametrize('card, expected', [
    ({'status': 'pending'}, 'approval_required'),
    ({'status': 'approved', 'tool_status': 'timeout'}, 'unknown'),
    ({'status': 'approved', 'tool_status': 'ok'}, 'stale'),
])
def test_legacy_approval_card_still_governs_its_receipt(runtime, monkeypatch, card, expected):
    client, calls, _ = runtime
    route = _route()
    gammel_server(outcome=None)
    card_id = route._kort_id(*SCOPE, f'{GAMMEL}0')
    import core.services.visible_runs as visible_runs
    monkeypatch.setattr(visible_runs, '_get_visible_approval_state',
                        lambda i: dict(card) if i == card_id else None)
    monkeypatch.setattr('core.services.visible_runs_approvals._er_udloebet', lambda _: False)
    answer = press(client).json()
    if expected == 'approval_required':
        assert (answer['status'], answer['approvalId']) == ('approval_required', card_id)
    elif expected == 'unknown':
        assert answer['status'] == 'unknown'
    else:
        assert (answer['code'], answer['address']['contentRevision']) == ('stale_revision', 1)
    assert calls == []


def test_rollback_old_server_sees_delivered_actions_from_the_new_one(runtime):
    client, calls, _ = runtime
    assert press(client).json()['status'] == 'delivered'
    assert gammel_server(0) == 'stale'
    assert len(calls) == 1
    # Og frem igen: det gamle servers tryk tæller med.
    assert gammel_server(1) == 'claimed'
    assert press(client, revision=1).json()['code'] == 'stale_revision'


def test_rollback_keeps_an_unknown_outcome_blocked(runtime):
    client, _, behaviour = runtime

    def timeout():
        raise TimeoutError('effect may have happened')

    behaviour['run'] = timeout
    assert press(client).json()['status'] == 'unknown'
    assert gammel_server(0) == 'unknown'
    assert receipts.revision(*SCOPE, GAMMEL) == 0


def test_identical_buttons_keep_separate_receipts_and_share_a_cautious_legacy_slot(runtime):
    client, calls, behaviour = runtime
    first, second = two_buttons()
    behaviour['run'] = lambda: (_ for _ in ()).throw(TimeoutError())
    assert press(client, instance=first).json()['status'] == 'unknown'
    behaviour['run'] = lambda: {'status': 'ok'}
    assert press(client, instance=second).json()['status'] == 'delivered'
    # Den ene er afgjort, den anden ikke: en tilbagerullet server må ikke udføre.
    assert gammel_server(0) == 'unknown'
    assert receipts.revision(*SCOPE, GAMMEL) == 0
    assert press(client, instance=first).json()['status'] == 'unknown'
    assert press(client, instance=second).json()['code'] == 'stale_revision'
    assert len(calls) == 2


def test_restart_keeps_protection_for_new_receipts(runtime):
    client, calls, _ = runtime
    assert press(client).json()['status'] == 'delivered'
    receipts.migrate()
    assert press(restarted(client)).json()['code'] == 'stale_revision'
    assert len(calls) == 1


@pytest.mark.parametrize('history', [0, 1])
def test_concurrent_clients_on_one_node_execute_once(runtime, history):
    client, calls, behaviour = runtime
    if history:
        gammel_server()
    release = threading.Event()
    behaviour['run'] = lambda: (release.wait(5), {'status': 'ok'})[1]
    barrier = threading.Barrier(8)

    def one(_):
        barrier.wait(5)
        return press(restarted(client), revision=history).json()

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(one, i) for i in range(8)]
        for _ in range(500):
            if sum(f.done() for f in futures) == 7:
                break
            threading.Event().wait(0.01)
        release.set()
        statuses = [f.result()['status'] for f in futures]
    assert statuses.count('delivered') == 1
    assert len(calls) == 1


def test_failed_mirroring_leaves_no_partial_claim(runtime, monkeypatch):
    client, calls, _ = runtime
    from core.runtime import db_core
    receipts.migrate()
    with db_core.connect() as conn:
        conn.execute("CREATE TRIGGER fail_mirror BEFORE INSERT ON flade_action_receipts "
                     "WHEN NEW.action_id LIKE 'mirror:%' BEGIN SELECT RAISE(ABORT, 'x'); END")
    assert press(client).status_code == 503
    with db_core.connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM flade_action_receipts').fetchone()[0] == 0
    assert calls == []


# --- Pilotkvitteringer og effektidentitet ---------------------------------

SIDE = {'type': 'tool', 'tool': 'list_side_tasks', 'arguments': {}, 'label': 'Vis'}
EFFEKT = gammel_handlings_noegle('m1', 'list_side_tasks', {})


@pytest.fixture
def flader(runtime, monkeypatch):
    """Samme rute og database med en pilot-egnet knap; ``pilot(True)`` slår flaget til."""
    client, calls, behaviour = runtime
    from core.runtime import db_core
    from core.services import attachment_authorization, flade_action_manifest
    route = _route()
    content = '```jarvis-ui\n' + json.dumps({'type': 'box', 'children': [SIDE, TOOL]}) + '\n```'
    with db_core.connect() as conn:
        conn.execute("UPDATE chat_messages SET content=? WHERE message_id='m1'", (content,))
    monkeypatch.setattr(route, 'get_tool_definitions', lambda scope=None: [
        {'function': {'name': name}} for name in ('weather', 'list_side_tasks')])
    monkeypatch.setattr(route, '_authorise_manifest', lambda *_: None)
    monkeypatch.setattr(route, '_revalidate_token', lambda *_: None)
    monkeypatch.setattr(attachment_authorization, 'verified_principal', lambda _: 'owner')
    behaviour['run'] = lambda: {'status': 'ok', 'side_tasks': []}
    flag = {'on': False}
    monkeypatch.setattr(flade_action_manifest, 'enabled', lambda: flag['on'])

    def pilot(on):
        flag['on'] = on

    return client, calls, behaviour, pilot


def pilot_press(client, action_id, revision=0):
    return client.post('/chat/flade/deferred-turn', json={
        'actionId': action_id, 'tool': 'list_side_tasks', 'arguments': {},
        'address': {'conversationId': 'c1', 'sourceMessageId': 'm1',
                    'widgetInstanceId': 'manifest', 'contentRevision': revision}})


def side_press(client, revision=0):
    return press(client, revision=revision, tool='list_side_tasks', arguments={}).json()


def old_pilot(action_id, outcome='delivered', conversation='c1'):
    """Et tryk på pilotkoden før effektbindingen; ``outcome=None`` er afbrudt."""
    scope = ('owner', 'ws', conversation)
    state, _ = receipts.claim(*scope, action_id, {
        'address': {'sourceMessageId': 'm1'}, 'tool': 'list_side_tasks', 'arguments': {}})
    if state == 'claimed' and outcome:
        receipts.finish(*scope, action_id, outcome)
    return state


def test_pilot_to_standard_delivered_receipt_blocks_the_repeat(flader):
    client, calls, _, _ = flader
    old_pilot('uuid-old')
    repeat = side_press(client)
    assert (repeat['code'], repeat['address']['contentRevision']) == ('stale_revision', 1)
    assert calls == []
    assert side_press(client, 1)['status'] == 'delivered'
    assert side_press(client, 1)['code'] == 'stale_revision'
    assert len(calls) == 1


@pytest.mark.parametrize('outcome', [None, 'unknown'])
def test_unresolved_pilot_receipt_tombstones_both_paths_across_restart(flader, outcome):
    client, calls, _, pilot = flader
    old_pilot('uuid-old', outcome)
    for current in (client, restarted(client)):
        for revision in (0, 1, 2):
            pilot(False)
            answer = side_press(current, revision)
            assert answer['status'] == 'unknown' or answer['code'] == 'stale_revision'
            pilot(True)
            assert pilot_press(current, f'uuid-new-{revision}', revision).json()['status'] == 'unknown'
    assert calls == []


def test_pilot_tombstone_stays_inside_its_conversation_and_effects(flader):
    client, calls, _, _ = flader
    old_pilot('uuid-other', None, conversation='c2')
    assert side_press(client)['status'] == 'delivered'
    weather = press(client).json()
    assert weather['status'] == 'delivered'
    assert len(calls) == 2


def test_standard_to_pilot_rollback_keeps_delivered_effect(flader):
    client, calls, _, pilot = flader
    assert side_press(client)['status'] == 'delivered'
    pilot(True)
    repeat = pilot_press(client, 'uuid-new').json()
    assert (repeat['code'], repeat['address']['contentRevision']) == ('stale_revision', 1)
    assert pilot_press(client, 'uuid-new', 1).json()['status'] == 'delivered'
    pilot(False)  # og frem igen
    assert side_press(client, 1)['code'] == 'stale_revision'
    assert len(calls) == 2


def test_standard_to_pilot_rollback_keeps_unknown_effect_blocked(flader):
    client, calls, behaviour, pilot = flader
    behaviour['run'] = lambda: (_ for _ in ()).throw(TimeoutError())
    assert side_press(client)['status'] == 'unknown'
    pilot(True)
    for revision in (0, 1):
        assert pilot_press(restarted(client), f'uuid-{revision}', revision).json()['status'] == 'unknown'
    assert len(calls) == 1


def test_rolled_back_pilot_code_is_fenced_once_effect_receipts_exist(flader):
    client, _, _, pilot = flader
    old_pilot('uuid-old')
    assert side_press(client, 1)['status'] == 'delivered'
    with pytest.raises(sqlite3.IntegrityError, match='require upgraded workers'):
        old_pilot('uuid-after-rollback')  # ruten svarer 503 og udfører intet
    assert old_pilot('uuid-old') == 'complete'  # genforsøg besvares stadig


def test_rolled_back_standard_code_sees_new_pilot_receipts(flader):
    client, _, _, pilot = flader
    pilot(True)
    assert pilot_press(client, 'uuid-new').json()['status'] == 'delivered'
    assert receipts.revision(*SCOPE, EFFEKT) == 1


@pytest.mark.parametrize('history', [0, 1])
def test_independent_clients_with_different_transport_ids_execute_once(flader, history):
    client, calls, behaviour, pilot = flader
    if history:
        old_pilot('uuid-old')
    pilot(True)
    release = threading.Event()
    behaviour['run'] = lambda: (release.wait(5), {'status': 'ok', 'side_tasks': []})[1]
    barrier = threading.Barrier(8)

    def one(number):
        barrier.wait(5)
        return pilot_press(restarted(client), f'uuid-client-{number}', history).json()

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(one, i) for i in range(8)]
        for _ in range(500):
            if sum(f.done() for f in futures) == 7:
                break
            threading.Event().wait(0.01)
        release.set()
        statuses = [f.result()['status'] for f in futures]
    assert sorted(statuses) == ['delivered'] + ['unknown'] * 7
    # En sen klient med den gamle visning udfører heller ikke.
    assert pilot_press(client, 'uuid-late', history).json()['code'] == 'stale_revision'
    assert len(calls) == 1


def test_failed_effect_reservation_leaves_no_partial_pilot_claim(flader):
    client, calls, _, pilot = flader
    from core.runtime import db_core
    receipts.migrate()
    with db_core.connect() as conn:
        conn.execute("CREATE TRIGGER fail_slot BEFORE INSERT ON flade_action_receipts "
                     "WHEN NEW.action_id LIKE 'std:%' BEGIN SELECT RAISE(ABORT, 'x'); END")
    pilot(True)
    assert pilot_press(client, 'uuid-new').status_code == 503
    with db_core.connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM flade_action_receipts').fetchone()[0] == 0
    assert calls == []
