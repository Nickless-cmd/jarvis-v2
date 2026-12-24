"""Q (24/12-2026): sen positiv render-kvittering efter terminal — samme provenance, monoton observation, ingen genåbning, intet modelkald."""
import sqlite3
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
from apps.api.jarvis_api.routes import chat_stream_v2 as route
from core.services import flade_render_ack_state as ack
from core.services.canonical_token_authority import active_generation
from core.services.flade_ack_connections import AckConnections


@pytest.fixture(autouse=True)
def headless_server_keys(monkeypatch):
    from core.services import keyring_store
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)


def _opsaetning(isolated_runtime, monkeypatch):
    import hashlib
    from core.identity import user_db, users, workspace_context
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions
    from core.services.flade_late_tickets import capture_generation, finish, initialize, issue

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    monkeypatch.setattr(ack, 'enabled', lambda: True)
    user = user_db.create_user(email='sen-positiv@example.test', name='render', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='render', workspace=workspace)
    context = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        sid = chat_sessions.create_chat_session(title='Synthetic')['id']
        surface = '```jarvis-ui\n{"type":"stats","items":[{"label":"Tal","value":"42"}]}\n```'
        chat_sessions.append_chat_message(session_id=sid, role='assistant', content=surface, run_id='run')
    finally:
        workspace_context.reset_context(context)
    scope = ack.RunScope(uid, workspace, sid, 'run')
    broker = AckConnections()
    monkeypatch.setattr(route, '_render_ack_connections', broker)
    connection = broker.open(scope)
    ticket = broker.offer(connection, 'surface', 1)
    initialize()
    assert issue(scope, connection, ticket, hashlib.sha256(surface.encode()).hexdigest(), expected_generation=capture_generation(scope))
    assert finish(scope, connection, terminal=True)
    broker.close(connection)
    auth = 'Bearer ' + issue_token(user_id=uid, role='member', canonical_generation=active_generation(uid))['token']
    return scope, connection, ticket, auth


def _obs(ticket) -> str:
    from core.runtime import db_core
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        return conn.execute('SELECT observation FROM flade_late_tickets WHERE surface_id=?', (ticket.surface_id,)).fetchone()[0]


def _antal_beskeder(sid: str) -> int:
    from core.runtime import db_core
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        return conn.execute('SELECT COUNT(*) FROM chat_messages WHERE session_id=?', (sid,)).fetchone()[0]


def test_sen_rendered_og_interactive_ready_registreres_monotont_uden_at_aabne_turen(isolated_runtime, monkeypatch):
    from core.services.flade_late_positive import record
    scope, connection, ticket, auth = _opsaetning(isolated_runtime, monkeypatch)
    foer = _antal_beskeder(scope.session)
    assert _obs(ticket) == 'unknown'
    assert record(auth, scope, connection, ticket, 'interactive_ready') == 'rejected'      # kræver rendered først
    assert _obs(ticket) == 'unknown'
    assert record(auth, scope, connection, ticket, 'rendered') == 'accepted'
    assert _obs(ticket) == 'rendered'
    assert record(auth, scope, connection, ticket, 'rendered') == 'duplicate'
    assert record(auth, scope, connection, ticket, 'interactive_ready') == 'accepted'
    assert _obs(ticket) == 'interactive_ready'
    assert record(auth, scope, connection, ticket, 'rendered') == 'duplicate'               # intet lavere trin
    assert _obs(ticket) == 'interactive_ready'
    assert _antal_beskeder(scope.session) == foer                                            # ingen ny besked, intet nyt run


def test_uaendret_provenance_afviser_forkert_nonce_forbindelse_revision_scope_og_bearer(isolated_runtime, monkeypatch):
    from core.services.flade_late_positive import record
    from core.services.flade_render_ack_state import RunScope, Ticket
    scope, connection, ticket, auth = _opsaetning(isolated_runtime, monkeypatch)
    assert record(auth, scope, connection, Ticket(ticket.surface_id, ticket.revision, 'forkert-nonce'), 'rendered') == 'rejected'
    assert record(auth, scope, 'anden-forbindelse', ticket, 'rendered') == 'rejected'
    assert record(auth, scope, connection, Ticket(ticket.surface_id, 2, ticket.nonce), 'rendered') == 'rejected'
    assert record(auth, RunScope(scope.principal, scope.workspace, scope.session, 'andet-run'), connection, ticket, 'rendered') == 'rejected'
    assert record(auth, RunScope(scope.principal, 'andet-workspace', scope.session, scope.run), connection, ticket, 'rendered') == 'rejected'
    assert record('', scope, connection, ticket, 'rendered') == 'rejected'
    assert record('Bearer ikke-et-token', scope, connection, ticket, 'rendered') == 'rejected'
    assert record(auth, scope, connection, ticket, 'render_failed') == 'rejected'            # kun positive udfald
    assert _obs(ticket) == 'unknown'


def test_udloebet_ticket_og_observeret_fejl_overskrives_ikke(isolated_runtime, monkeypatch):
    from core.runtime import db_core
    from core.services.flade_late_positive import record
    scope, connection, ticket, auth = _opsaetning(isolated_runtime, monkeypatch)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        conn.execute("UPDATE flade_late_tickets SET observation='render_failed'")
    assert record(auth, scope, connection, ticket, 'rendered') == 'rejected'
    assert _obs(ticket) == 'render_failed'
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        conn.execute("UPDATE flade_late_tickets SET observation='unknown', expires=?", (time.time() - 1,))
    assert record(auth, scope, connection, ticket, 'rendered') == 'rejected'
    assert _obs(ticket) == 'unknown'


def test_http_sen_positiv_kvitteres_204_og_registreres(isolated_runtime, monkeypatch):
    scope, connection, ticket, auth = _opsaetning(isolated_runtime, monkeypatch)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(route.router)
    body = {'session_id': scope.session, 'run_id': 'run', 'connection_id': connection, 'surface_id': 'surface',
            'revision': 1, 'nonce': ticket.nonce, 'outcome': 'rendered'}
    from core.services import run_stream_locator
    from core.services.run_stream_locator import RunStreamLocation
    monkeypatch.setattr(run_stream_locator, 'locate_run', lambda _r: RunStreamLocation(
        run_id='run', session_id=scope.session, lifecycle='terminal', producer_process='api', local_available=False, journal_status='completed'))
    with TestClient(app) as client:
        assert client.post('/chat/render-ack', headers={'Authorization': auth}, json=body).status_code == 204
    assert _obs(ticket) == 'rendered'


def test_aendret_session_autoritet_efter_udstedelse_afviser_sen_positiv(isolated_runtime, monkeypatch):
    from core.runtime import db_core
    from core.services.flade_late_positive import record
    scope, connection, ticket, auth = _opsaetning(isolated_runtime, monkeypatch)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        conn.execute('UPDATE chat_sessions SET flade_authority_epoch = flade_authority_epoch + 1 WHERE session_id=?', (scope.session,))
    assert record(auth, scope, connection, ticket, 'rendered') == 'rejected'
    assert _obs(ticket) == 'unknown'
