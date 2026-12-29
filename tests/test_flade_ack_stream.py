import json
import sqlite3
from dataclasses import replace

import pytest
from apps.api.jarvis_api.routes.flade_ack_stream import with_private_offers
from core.services.flade_ack_connections import AckConnections
from core.services.flade_render_ack_state import RunScope, Ticket


def frame(kind, payload):
    return 'event: system_event\ndata: ' + json.dumps({'type':'system_event','kind':kind,'payload':payload}) + '\n\n'


def data(frame):
    return json.loads(next(line[6:] for line in frame.splitlines() if line.startswith('data: ')))


def prove(run, surface):
    from core.services.flade_surface_provenance import provenance
    assert provenance.remember(run, surface['surface_id'], 'abcd')
    raw = [{'surface_id':surface['surface_id'], 'revision':1, 'start':0, 'end':4}]
    assert provenance.bind(run, run, 'abcd', raw, [surface])


def canonical_scope(run):
    from core.identity import user_db
    from core.runtime import db_core
    user = user_db.create_user(email=f'{run}@example.test', name='render', password='synthetic-password')
    with db_core.connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES ('session','x','x','x',?)", (user['user_id'],))
    return RunScope(user['user_id'], user['workspace'], 'session', run)


@pytest.mark.asyncio
async def test_unscoped_release_does_not_issue_unusable_offer():
    scope = RunScope('user', 'ws', 'session', 'run')
    surface = {'surface_id':'surface', 'revision':1, 'block_index':0, 'start':0, 'end':4}
    prove('run', surface)
    release = frame('flade_surface_release', {'run_id':'run', 'surfaces':[surface]})
    async def upstream():
        yield release
    assert [item async for item in with_private_offers(upstream(), scope, AckConnections())] == [release]


@pytest.mark.asyncio
async def test_foreign_or_invalid_server_event_never_issues_offer():
    scope = RunScope('user', 'ws', 'session', 'run')
    async def upstream():
        yield frame('flade_surface_release', {'run_id':'foreign', 'surfaces':[{'surface_id':'x', 'revision':1}]})
        yield frame('flade_surface_release', {'run_id':'run', 'surfaces':[{'surface_id':'x', 'revision':True}]})
    assert len([item async for item in with_private_offers(upstream(), scope, AckConnections())]) == 2


@pytest.mark.asyncio
async def test_forged_well_formed_release_has_no_producer_provenance():
    scope = RunScope('user', 'ws', 'session', 'run')
    forged = frame('flade_surface_release', {'run_id':'run', 'surfaces':[
        {'surface_id':'forged', 'revision':1, 'block_index':0, 'start':0, 'end':4}]})
    async def upstream():
        yield forged
    assert [item async for item in with_private_offers(upstream(), scope, AckConnections())] == [forged]


@pytest.mark.asyncio
async def test_deferred_binding_uses_server_message_start_and_rejects_foreign_release():
    from apps.api.jarvis_api.routes.flade_ack_stream import with_deferred_private_offers
    scope = RunScope('user', 'ws', 'session', 'pending')
    prove('run', {'surface_id':'y', 'revision':1, 'block_index':0, 'start':0, 'end':4})
    start = 'event: message_start\ndata: ' + json.dumps({'type':'message_start', 'message':{'id':'run'}}) + '\n\n'
    foreign = frame('flade_surface_release', {'run_id':'other', 'surfaces':[{'surface_id':'x','revision':1,'block_index':0,'start':0,'end':4}]})
    valid = frame('flade_surface_release', {'run_id':'run', 'surfaces':[{'surface_id':'y','revision':1,'block_index':0,'start':0,'end':4}]})
    async def upstream():
        yield start
        yield foreign
        yield valid
    stream = with_deferred_private_offers(upstream(), scope, AckConnections())
    values = [item async for item in stream]
    assert values[:3] == [start, foreign, valid]
    assert values == [start, foreign, valid]


@pytest.mark.asyncio
async def test_deferred_proven_release_without_terminal_authority_stays_unknown(monkeypatch):
    from apps.api.jarvis_api.routes.flade_ack_stream import with_deferred_private_offers
    from core.services.flade_surface_provenance import provenance
    scope = RunScope('user', 'ws', 'session', 'pending')
    surface = {'surface_id':'deferred-proven', 'revision':1, 'block_index':0, 'start':0, 'end':4}
    release = frame('flade_surface_release', {'run_id':'run', 'surfaces':[surface]})
    monkeypatch.setattr(provenance, 'verify_stream', lambda *args: True)
    async def upstream():
        yield release
    values = [item async for item in with_deferred_private_offers(upstream(), scope, AckConnections(), stream_capability=object())]
    assert values == [release]


@pytest.mark.asyncio
async def test_deferred_binding_unknown_run_does_not_issue_offer():
    from apps.api.jarvis_api.routes.flade_ack_stream import with_deferred_private_offers
    scope = RunScope('user', 'ws', 'session', 'pending')
    start = 'event: message_start\ndata: ' + json.dumps({'type':'message_start', 'message':{'id':''}}) + '\n\n'
    valid = frame('flade_surface_release', {'run_id':'run', 'surfaces':[{'surface_id':'y','revision':1,'block_index':0,'start':0,'end':4}]})
    async def upstream():
        yield start
        yield valid
    assert [item async for item in with_deferred_private_offers(upstream(), scope, AckConnections())] == [start, valid]


@pytest.mark.asyncio
async def test_translated_forged_legacy_release_never_gets_ticket(monkeypatch):
    from core.services import flade_render_ack_state as ack
    from core.services.visible_runs_sse_v2 import translate_to_v2
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    payload = {'run_id':'r-forged-legacy', 'surfaces':[
        {'surface_id':'forged-legacy', 'revision':1, 'block_index':0, 'start':0, 'end':4}]}
    async def legacy():
        yield 'event: flade_surface_release\ndata: ' + json.dumps(payload) + '\n\n'
        yield 'event: done\ndata: ' + json.dumps({'type':'done','run_id':'r-forged-legacy','status':'completed'}) + '\n\n'
    scope = RunScope('user', 'ws', 'session', 'r-forged-legacy')
    source = translate_to_v2(legacy(), run_id=scope.run, ping_interval_s=999)
    values = [item async for item in with_private_offers(source, scope, AckConnections())]
    assert any('flade_surface_release' in item for item in values)
    assert not any('event: flade_ack_offer' in item for item in values)


@pytest.mark.asyncio
async def test_only_normally_delivered_terminal_makes_offer_durable(isolated_runtime, monkeypatch):
    import hashlib
    import sqlite3
    import time
    from core.runtime import db_core
    from core.services import flade_render_ack_state as ack
    from core.services.flade_late_tickets import lookup_locked, surface_tag
    from core.services.flade_terminal_provenance import origin, producer_terminal
    from core.services.projected_sse_output import project_sse_stream
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = canonical_scope('durable-run')
    surface = {'surface_id':'durable-surface', 'revision':1, 'block_index':0, 'start':0, 'end':4}
    prove(scope.run, surface)
    release = frame('flade_surface_release', {'run_id':scope.run, 'surfaces':[surface]})
    source = origin(scope.run, scope.session, object())
    subscriber = object()
    stop = producer_terminal('event: message_stop\ndata: {"type": "message_stop"}\n\n', source, outcome='completed')
    async def upstream():
        yield release
        yield stop
    projected = project_sse_stream(upstream(), trusted_run_id=scope.run, trusted_session_id=scope.session,
                                   terminal_origin=source, terminal_subscriber=subscriber)
    values = [value async for value in with_private_offers(projected, scope, AckConnections(), terminal_subscriber=subscriber, terminal_origin=source)]
    offer = data(next(value for value in values if value.startswith('event: flade_ack_offer')))
    ticket = Ticket(offer['surface_id'], offer['revision'], offer['nonce'])
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert lookup_locked(conn, scope, offer['connection_id'], ticket, now=time.time()) == surface_tag(scope, hashlib.sha256(b'abcd').hexdigest())
    # Closing after the offer, before the terminal is yielded, must revoke it.
    projected = project_sse_stream(upstream(), trusted_run_id=scope.run, trusted_session_id=scope.session,
                                   terminal_origin=source, terminal_subscriber=subscriber)
    stream = with_private_offers(projected, scope, AckConnections(), terminal_subscriber=subscriber, terminal_origin=source)
    await anext(stream)
    other = data(await anext(stream))
    await stream.aclose()
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert lookup_locked(conn, scope, other['connection_id'], Ticket(other['surface_id'], other['revision'], other['nonce']), now=time.time()) is None


@pytest.mark.asyncio
async def test_durable_ticket_requires_same_producer_as_certified_surface(isolated_runtime, monkeypatch):
    import sqlite3
    from core.runtime import db_core
    from core.services import flade_render_ack_state as ack
    from core.services.flade_surface_provenance import provenance
    from core.services.flade_terminal_provenance import origin, producer_terminal
    from core.services.projected_sse_output import project_sse_stream

    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = canonical_scope('wire-bound-test')
    surface = {'surface_id': 'surface-bound-test', 'revision': 1, 'block_index': 0, 'start': 0, 'end': 4}
    assert provenance.remember('actual-producer', surface['surface_id'], 'abcd')
    assert provenance.bind('actual-producer', scope.run, 'abcd',
                           [{'surface_id': surface['surface_id'], 'revision': 1, 'start': 0, 'end': 4}], [surface])
    source = origin(scope.run, scope.session, object(), producer_run='other-producer')
    subscriber = object()

    async def upstream():
        yield frame('flade_surface_release', {'run_id': scope.run, 'surfaces': [surface]})
        yield producer_terminal('event: message_stop\ndata: {"type": "message_stop"}\n\n', source, outcome='completed')

    projected = project_sse_stream(upstream(), trusted_run_id=scope.run, trusted_session_id=scope.session,
                                   terminal_origin=source, terminal_subscriber=subscriber)
    values = [value async for value in with_private_offers(projected, scope, AckConnections(),
                                                            terminal_origin=source, terminal_subscriber=subscriber)]
    assert not any(value.startswith('event: flade_ack_offer') for value in values)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert conn.execute('SELECT COUNT(*) FROM flade_late_tickets WHERE run_id=?', (scope.run,)).fetchone()[0] == 0


@pytest.mark.asyncio
async def test_deletion_before_offer_cannot_recreate_a_durable_ticket(isolated_runtime, monkeypatch):
    import sqlite3
    from core.runtime import db_core
    from core.services import flade_render_ack_state as ack
    from core.services.flade_terminal_provenance import origin, producer_terminal
    from core.services.projected_sse_output import project_sse_stream

    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = canonical_scope('delete-before-offer')
    surface = {'surface_id': 'delete-before-offer-surface', 'revision': 1, 'block_index': 0, 'start': 0, 'end': 4}
    prove(scope.run, surface)
    source, subscriber = origin(scope.run, scope.session, object()), object()

    async def upstream():
        yield frame('flade_surface_release', {'run_id': scope.run, 'surfaces': [surface]})
        yield producer_terminal('event: message_stop\ndata: {"type": "message_stop"}\n\n', source, outcome='completed')

    projected = project_sse_stream(upstream(), trusted_run_id=scope.run, trusted_session_id=scope.session,
                                   terminal_origin=source, terminal_subscriber=subscriber)
    stream = with_private_offers(projected, scope, AckConnections(), terminal_origin=source, terminal_subscriber=subscriber)
    assert 'flade_surface_release' in await anext(stream)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        conn.execute('DELETE FROM chat_sessions WHERE session_id=?', (scope.session,))
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'x', 'x', 'x', ?)", (scope.session, scope.principal))
    assert (await anext(stream)).startswith('event: message_stop')
    await stream.aclose()
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert conn.execute('SELECT COUNT(*) FROM flade_late_tickets WHERE session_id=?', (scope.session,)).fetchone()[0] == 0


@pytest.mark.asyncio
async def test_plain_or_synthetic_terminal_never_makes_durable_ticket(isolated_runtime, monkeypatch):
    import sqlite3
    import time
    from core.runtime import db_core
    from core.services import flade_render_ack_state as ack
    from core.services.flade_late_tickets import lookup_locked
    from core.services.flade_terminal_provenance import origin
    from core.services.projected_sse_output import project_sse_stream
    from core.services.run_event_log import synthetic_terminal_frame
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = canonical_scope('forged-run')
    surface = {'surface_id':'forged-terminal-surface', 'revision':1, 'block_index':0, 'start':0, 'end':4}
    prove(scope.run, surface)
    release = frame('flade_surface_release', {'run_id':scope.run, 'surfaces':[surface]})
    source, subscriber = origin(scope.run, scope.session, object()), object()
    for stop in ('event: message_stop\ndata: {"type": "message_stop"}\n\n', synthetic_terminal_frame()):
        async def upstream():
            yield release
            yield stop
        projected = project_sse_stream(upstream(), trusted_run_id=scope.run, trusted_session_id=scope.session,
                                       terminal_origin=source, terminal_subscriber=subscriber)
        values = [value async for value in with_private_offers(projected, scope, AckConnections(), terminal_subscriber=subscriber, terminal_origin=source)]
        offer = data(next(value for value in values if value.startswith('event: flade_ack_offer')))
        with sqlite3.connect(str(db_core.DB_PATH)) as conn:
            assert lookup_locked(conn, scope, offer['connection_id'], Ticket(offer['surface_id'], offer['revision'], offer['nonce']), now=time.time()) is None


@pytest.mark.asyncio
async def test_terminal_ticket_is_ready_before_terminal_reaches_client(isolated_runtime, monkeypatch):
    import sqlite3
    import time
    from core.runtime import db_core
    from core.services import flade_render_ack_state as ack
    from core.services.flade_late_tickets import lookup_locked
    from core.services.flade_terminal_provenance import origin, producer_terminal
    from core.services.projected_sse_output import project_sse_stream
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = canonical_scope('timing-run')
    surface = {'surface_id':'timing-surface', 'revision':1, 'block_index':0, 'start':0, 'end':4}
    prove(scope.run, surface)
    source, subscriber = origin(scope.run, scope.session, object()), object()
    stop = producer_terminal('event: message_stop\ndata: {"type": "message_stop"}\n\n', source, outcome='completed')
    async def upstream():
        yield frame('flade_surface_release', {'run_id':scope.run, 'surfaces':[surface]})
        yield stop
    projected = project_sse_stream(upstream(), trusted_run_id=scope.run, trusted_session_id=scope.session,
                                   terminal_origin=source, terminal_subscriber=subscriber)
    stream = with_private_offers(projected, scope, AckConnections(), terminal_subscriber=subscriber, terminal_origin=source)
    await anext(stream)
    offer = data(await anext(stream))
    assert (await anext(stream)).startswith('event: message_stop')
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert lookup_locked(conn, scope, offer['connection_id'], Ticket(offer['surface_id'], offer['revision'], offer['nonce']), now=time.time())
    await stream.aclose()


@pytest.mark.asyncio
async def test_proven_stop_followed_by_another_frame_cannot_create_ticket(isolated_runtime, monkeypatch):
    import sqlite3
    import time
    from core.runtime import db_core
    from core.services import flade_render_ack_state as ack
    from core.services.flade_late_tickets import lookup_locked
    from core.services.flade_terminal_provenance import origin, producer_terminal
    from core.services.projected_sse_output import project_sse_stream
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = canonical_scope('trailing-run')
    surface = {'surface_id':'trailing-surface', 'revision':1, 'block_index':0, 'start':0, 'end':4}
    prove(scope.run, surface)
    source, subscriber = origin(scope.run, scope.session, object()), object()
    stop = producer_terminal('event: message_stop\ndata: {"type": "message_stop"}\n\n', source, outcome='completed')
    async def upstream():
        yield frame('flade_surface_release', {'run_id':scope.run, 'surfaces':[surface]})
        yield stop
        yield 'event: ping\ndata: {}\n\n'
    projected = project_sse_stream(upstream(), trusted_run_id=scope.run, trusted_session_id=scope.session,
                                   terminal_origin=source, terminal_subscriber=subscriber)
    values = [value async for value in with_private_offers(projected, scope, AckConnections(), terminal_subscriber=subscriber, terminal_origin=source)]
    offer = data(next(value for value in values if value.startswith('event: flade_ack_offer')))
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert lookup_locked(conn, scope, offer['connection_id'], Ticket(offer['surface_id'], offer['revision'], offer['nonce']), now=time.time()) is None


@pytest.mark.asyncio
async def test_stalled_tail_is_bounded_and_never_proves_terminal(isolated_runtime, monkeypatch):
    import asyncio
    import sqlite3
    import time
    from core.runtime import db_core
    from core.services import flade_render_ack_state as ack
    from core.services.flade_late_tickets import lookup_locked
    from core.services.flade_terminal_provenance import origin, producer_terminal
    from core.services.projected_sse_output import project_sse_stream
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = canonical_scope('stalled-run')
    surface = {'surface_id':'stalled-surface', 'revision':1, 'block_index':0, 'start':0, 'end':4}
    prove(scope.run, surface)
    source, subscriber = origin(scope.run, scope.session, object()), object()
    stop = producer_terminal('event: message_stop\ndata: {"type": "message_stop"}\n\n', source, outcome='completed')
    async def upstream():
        yield frame('flade_surface_release', {'run_id':scope.run, 'surfaces':[surface]})
        yield stop
        await asyncio.sleep(10)
    projected = project_sse_stream(upstream(), trusted_run_id=scope.run, trusted_session_id=scope.session,
                                   terminal_origin=source, terminal_subscriber=subscriber)
    values = await asyncio.wait_for(_collect(with_private_offers(projected, scope, AckConnections(), terminal_subscriber=subscriber, terminal_origin=source)), 1.5)
    offer = data(next(value for value in values if value.startswith('event: flade_ack_offer')))
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert lookup_locked(conn, scope, offer['connection_id'], Ticket(offer['surface_id'], offer['revision'], offer['nonce']), now=time.time()) is None


async def _collect(iterator):
    return [value async for value in iterator]


@pytest.mark.asyncio
async def test_cancel_mid_render_closes_connection_and_rejects_late_record(isolated_runtime, monkeypatch):
    """Række 30: task.cancel() efter et åbent tilbud lukker brokeren; sen record afvises."""
    import asyncio
    from core.services import flade_render_ack_state as ack
    from core.services.flade_terminal_provenance import origin
    from core.services.projected_sse_output import project_sse_stream
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = canonical_scope('cancel-run')
    surface = {'surface_id': 'cancel-surface', 'revision': 1, 'block_index': 0, 'start': 0, 'end': 4}
    prove(scope.run, surface)
    release = frame('flade_surface_release', {'run_id': scope.run, 'surfaces': [surface]})
    source = origin(scope.run, scope.session, object())
    subscriber = object()
    hang = asyncio.Event()

    async def upstream():
        yield release
        await hang.wait()  # runnet er midt i render
    projected = project_sse_stream(upstream(), trusted_run_id=scope.run, trusted_session_id=scope.session,
                                   terminal_origin=source, terminal_subscriber=subscriber)
    broker = AckConnections()
    offers, got = [], asyncio.Event()

    async def consume():
        async for value in with_private_offers(projected, scope, broker, terminal_subscriber=subscriber, terminal_origin=source):
            if value.startswith('event: flade_ack_offer'):
                offers.append(data(value))
                got.set()
    task = asyncio.create_task(consume())
    await asyncio.wait_for(got.wait(), 5)
    offer = offers[0]
    ticket = Ticket(offer['surface_id'], offer['revision'], offer['nonce'])
    assert broker._connections  # tilbuddet er levende
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert broker._connections == {}
    assert broker.record(scope, offer['connection_id'], ticket, 'rendered') == 'rejected'


# ---- event_form-falsk-positiven (24/12-2026): kun en RIGTIG release-ramme kan blive «afvist» ------------------------------------------------

def _afvisninger(monkeypatch):
    import apps.api.jarvis_api.routes.flade_ack_stream as m
    noter = []
    monkeypatch.setattr(m, '_note_render_ack', lambda event, reason, scope, **kw: noter.append((event, reason, kw)))
    return noter


async def _kør(rammer, scope=None):
    scope = scope or RunScope('user', 'ws', 'session', 'run')            # ikke kanonisk: lag ikke klar (gate=generation)
    async def upstream():
        for r in rammer:
            yield r
    return [x async for x in with_private_offers(upstream(), scope, AckConnections())]


@pytest.mark.asyncio
@pytest.mark.parametrize('type_,kind', [
    ('system_event', 'tool_result'), ('system_event', 'tool_output_delta'), ('system_event', 'working_step'),
])
async def test_en_ramme_der_blot_omtaler_ordet_er_ikke_en_afvist_release(monkeypatch, type_, kind):
    noter = _afvisninger(monkeypatch)
    omtale = ('event: system_event\ndata: ' + json.dumps({'type': type_, 'kind': kind, 'payload': {'text': 'grep flade_surface_release i core/'}}) + '\n\n')
    assert await _kør([omtale]) == [omtale]                                  # rammen sendes uændret videre
    assert [n for n in noter if n[0] == 'release afvist'] == []             # og tælles ikke som afvist release


@pytest.mark.asyncio
async def test_modeltekst_der_omtaler_ordet_er_heller_ikke_en_release(monkeypatch):
    noter = _afvisninger(monkeypatch)
    tekst = 'event: content_block_delta\ndata: ' + json.dumps({'type': 'content_block_delta', 'delta': {'text': 'kind flade_surface_release'}}) + '\n\n'
    await _kør([tekst])
    assert [n for n in noter if n[0] == 'release afvist'] == []


@pytest.mark.asyncio
async def test_en_rigtig_release_uden_klar_gate_afvises_stadig_med_aarsag(monkeypatch):
    noter = _afvisninger(monkeypatch)
    release = frame('flade_surface_release', {'run_id': 'run', 'surfaces': [{'surface_id': 's', 'revision': 1, 'block_index': 0, 'start': 0, 'end': 4}]})
    await _kør([release])
    assert ('release afvist', 'lag_ikke_klar') in [(n[0], n[1]) for n in noter]


@pytest.mark.asyncio
async def test_en_overstor_rigtig_release_uden_klar_gate_afvises_og_en_overstor_omtale_ignoreres(monkeypatch):
    noter = _afvisninger(monkeypatch)
    stor_release = frame('flade_surface_release', {'run_id': 'run', 'surfaces': [], 'fyld': 'x' * 20000})
    stor_omtale = 'event: system_event\ndata: ' + json.dumps({'type': 'system_event', 'kind': 'tool_result', 'payload': {'t': 'flade_surface_release ' * 2000}}) + '\n\n'
    await _kør([stor_release, stor_omtale])
    assert [(n[0], n[1]) for n in noter if n[0] == 'release afvist'] == [('release afvist', 'lag_ikke_klar')]   # kun den rigtige release


@pytest.mark.asyncio
async def test_kortvarig_skrivelaas_koster_ikke_turens_tilbud():
    from apps.api.jarvis_api.routes.flade_ack_stream import _forbered_gate
    kald = {'init': 0}

    def initialize():
        kald['init'] += 1
        if kald['init'] < 3:
            raise sqlite3.OperationalError('database is locked')

    assert await _forbered_gate(initialize, lambda scope: 'stamp', 'scope') == 'stamp'
    assert kald['init'] == 3


@pytest.mark.asyncio
async def test_vedvarende_laas_fejler_stadig_lukket_og_andre_fejl_genproeves_ikke():
    from apps.api.jarvis_api.routes.flade_ack_stream import _forbered_gate
    tael = {'n': 0}

    def altid_laast():
        tael['n'] += 1
        raise sqlite3.OperationalError('database is locked')
    with pytest.raises(sqlite3.OperationalError):
        await _forbered_gate(altid_laast, lambda s: None, 'scope')
    assert tael['n'] == 3

    def anden_fejl():
        tael['n'] += 100
        raise ValueError('x')
    with pytest.raises(ValueError):
        await _forbered_gate(anden_fejl, lambda s: None, 'scope')
    assert tael['n'] == 103


@pytest.mark.asyncio
async def test_offer_logges_med_klient_og_fladetype_ukendt(isolated_runtime, monkeypatch, caplog):
    """B0/ACK-log 26/12-2026: tilbuddet er naevneren. Klienten sender ingen
    identifikation og itemet baerer ingen type, saa begge logges som ukendt
    — uden indhold."""
    import logging
    from core.services import flade_render_ack_state as ack
    from core.services.flade_terminal_provenance import origin, producer_terminal
    from core.services.projected_sse_output import project_sse_stream
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    scope = canonical_scope('ack-log-run')
    surface = {'surface_id':'ack-log-surface', 'revision':1, 'block_index':0, 'start':0, 'end':4}
    prove(scope.run, surface)
    release = frame('flade_surface_release', {'run_id':scope.run, 'surfaces':[surface]})
    source = origin(scope.run, scope.session, object())
    subscriber = object()
    stop = producer_terminal('event: message_stop\ndata: {"type": "message_stop"}\n\n', source, outcome='completed')
    async def upstream():
        yield release
        yield stop
    projected = project_sse_stream(upstream(), trusted_run_id=scope.run, trusted_session_id=scope.session,
                                   terminal_origin=source, terminal_subscriber=subscriber)
    with caplog.at_level(logging.INFO, logger='apps.api.jarvis_api.routes.flade_ack_stream'):
        values = [value async for value in with_private_offers(
            projected, scope, AckConnections(), terminal_subscriber=subscriber, terminal_origin=source)]
    assert any(value.startswith('event: flade_ack_offer') for value in values)
    offer_linjer = [r.getMessage() for r in caplog.records if 'offer udstedt' in r.getMessage()]
    assert len(offer_linjer) == 1
    assert 'klient=ukendt' in offer_linjer[0]
    assert 'fladetype=ukendt' in offer_linjer[0]
    assert 'abcd' not in offer_linjer[0]
