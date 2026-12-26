"""Den fulde server-side ACK-kæde i et ISOLERET miljø med generation-piloten tændt DER (test-DB) — uden produktionsflag og uden særskilt tokenudstedelse.

Tokenet kommer fra den eksisterende autoritative login-rute (`/api/auth/login`) med `canonical_token_generation_pilot` tændt i den isolerede DB. Resten er
de rigtige komponenter: middleware, `/chat/render-ack`, ticket-lageret, sen positiv kvittering (Q), sen fejl og næste-tur-noten. 25/12-2026.
"""
import hashlib
import json
import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
from apps.api.jarvis_api.routes import chat_stream_v2 as route
from apps.api.jarvis_api.routes.auth import router as auth_router
from core.services import flade_render_ack_state as ack
from core.services.flade_ack_connections import AckConnections

SURFACE = '```jarvis-ui\n{"type":"stats","items":[{"label":"Tal","value":"42"}]}\n```'


@pytest.fixture(autouse=True)
def headless_server_keys(monkeypatch):
    from core.services import keyring_store
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)


class Miljoe:
    """Bruger + session + login-token via den autoritative rute; piloten er tændt KUN i den isolerede DB."""

    def __init__(self, isolated_runtime, monkeypatch, navn='ack-kaede'):
        from core.identity import user_db, users, workspace_context
        from core.runtime.db import set_runtime_state_value
        from core.services import chat_sessions
        monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
        set_runtime_state_value('flade_render_ack_pilot', True)                   # kun isoleret test-DB
        set_runtime_state_value('canonical_token_generation_pilot', True)          # isoleret test-DB, ikke produktion
        self.broker = AckConnections()
        monkeypatch.setattr(route, '_render_ack_connections', self.broker)
        user = user_db.create_user(email=f'{navn}@example.test', name='render', password='synthetic-password')  # pragma: allowlist secret
        user_db.set_email_verified(user['user_id'], True)
        self.uid, self.workspace = user['user_id'], user['workspace']
        users.add_user(discord_id=self.uid, name='render', workspace=self.workspace)
        ctx = workspace_context.set_context(workspace_name=self.workspace, user_id=self.uid, role='member')
        try:
            self.sid = chat_sessions.create_chat_session(title='Synthetic')['id']
            chat_sessions.append_chat_message(session_id=self.sid, role='assistant', content=SURFACE, run_id='run')
        finally:
            workspace_context.reset_context(ctx)
        app = FastAPI()
        app.include_router(auth_router)
        app.middleware('http')(jarvisx_user_routing_middleware)
        app.include_router(route.router)
        self.client = TestClient(app)
        self.token = self.login(f'{navn}@example.test')
        self.scope = ack.RunScope(self.uid, self.workspace, self.sid, 'run')

    def login(self, email):
        r = self.client.post('/api/auth/login', json={'email': email, 'password': 'synthetic-password'})  # pragma: allowlist secret
        assert r.status_code == 200, r.text
        return r.json()['token']

    def hdr(self, token=None):
        return {'Authorization': 'Bearer ' + (token or self.token)}

    def tilbud(self, flade='surface'):
        from core.services.flade_late_tickets import capture_generation, initialize, issue
        if not hasattr(self, 'connection'):
            self.connection = self.broker.open(self.scope)
        t = self.broker.offer(self.connection, flade, 1)
        initialize()
        assert issue(self.scope, self.connection, t, hashlib.sha256(SURFACE.encode()).hexdigest(), expected_generation=capture_generation(self.scope))
        return t

    def post(self, t, outcome, *, token=None, revision=1):
        return self.client.post('/chat/render-ack', headers=self.hdr(token), json={
            'session_id': self.sid, 'run_id': 'run', 'connection_id': self.connection, 'surface_id': t.surface_id,
            'revision': revision, 'nonce': t.nonce, 'outcome': outcome})

    def terminal(self):
        from core.services.flade_late_tickets import finish
        assert finish(self.scope, self.connection, terminal=True)
        self.broker.close(self.connection)


def _obs(surface_id):
    from core.runtime import db_core
    with sqlite3.connect(str(db_core.DB_PATH)) as c:
        return c.execute('SELECT observation FROM flade_late_tickets WHERE surface_id=?', (surface_id,)).fetchone()[0]


def test_tokenet_fra_login_baerer_generation_kun_naar_piloten_er_taendt_i_den_isolerede_db(isolated_runtime, monkeypatch):
    from core.runtime import jarvisx_auth
    m = Miljoe(isolated_runtime, monkeypatch)
    claims = jarvisx_auth.verify_token(m.token)
    assert isinstance(claims.get('canonical_generation'), int) and claims['sub'] == m.uid


def test_legacy_login_faar_ingen_ack_offer_og_nyt_login_kraever_generation(isolated_runtime, monkeypatch):
    from types import SimpleNamespace
    from core.runtime import jarvisx_auth
    from core.runtime.db import set_runtime_state_value

    m = Miljoe(isolated_runtime, monkeypatch)
    t = m.tilbud()
    set_runtime_state_value('canonical_token_generation_pilot', False)
    legacy = m.login('ack-kaede@example.test')
    assert 'canonical_generation' not in jarvisx_auth.verify_token(legacy)
    assert not ack.enabled()
    source = object()
    request = SimpleNamespace(headers={'X-Jarvis-Render-Ack': 'v1'}, state=SimpleNamespace())
    assert route._render_offer_stream(source, request, m.sid, 'run') is source
    assert m.post(t, 'rendered', token=legacy).status_code == 404
    assert m.post(t, 'render_failed', token=legacy).status_code == 404
    assert _obs('surface') == 'unknown'

    set_runtime_state_value('canonical_token_generation_pilot', True)
    assert ack.enabled()
    assert m.post(t, 'rendered', token=legacy).status_code == 401
    assert _obs('surface') == 'unknown'
    fresh = m.login('ack-kaede@example.test')
    assert isinstance(jarvisx_auth.verify_token(fresh).get('canonical_generation'), int)
    assert m.post(t, 'rendered', token=fresh).status_code == 204
    assert _obs('surface') == 'rendered'


def test_aktiv_kvittering_foer_terminal_og_interactive_ready(isolated_runtime, monkeypatch):
    m = Miljoe(isolated_runtime, monkeypatch)
    t = m.tilbud()
    assert m.post(t, 'interactive_ready').status_code in (404, 409, 425)          # kræver rendered først — intet registreret
    assert _obs('surface') == 'unknown'
    assert m.post(t, 'rendered').status_code == 204
    assert _obs('surface') == 'rendered'
    assert m.post(t, 'interactive_ready').status_code == 204
    assert _obs('surface') == 'interactive_ready'


def test_aktiv_render_fejl_persisteres_en_gang_ved_genforsoeg(isolated_runtime, monkeypatch):
    from core.runtime import db_core

    m = Miljoe(isolated_runtime, monkeypatch)
    t = m.tilbud()
    assert m.post(t, 'render_failed').status_code == 204
    assert m.post(t, 'render_failed').status_code == 204
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        rows = conn.execute('SELECT observation, failure_context FROM flade_late_tickets WHERE surface_id=?',
                            (t.surface_id,)).fetchall()
    assert rows == [('render_failed', None)]


def test_sen_positiv_efter_terminal_registreres_og_naeste_tur_faar_noten(isolated_runtime, monkeypatch):
    from core.services import run_stream_locator
    from core.services.flade_sene_kvitteringer import notice
    from core.services.run_stream_locator import RunStreamLocation
    m = Miljoe(isolated_runtime, monkeypatch)
    t = m.tilbud()
    m.terminal()
    monkeypatch.setattr(run_stream_locator, 'locate_run', lambda _r: RunStreamLocation(
        run_id='run', session_id=m.sid, lifecycle='terminal', producer_process='api', local_available=False, journal_status='completed'))
    assert m.post(t, 'rendered').status_code == 204
    assert _obs('surface') == 'rendered'
    assert m.post(t, 'interactive_ready').status_code == 204
    assert _obs('surface') == 'interactive_ready'
    naeste = ack.RunScope(m.uid, m.workspace, m.sid, 'naeste-tur')
    assert 'interactive_ready' in notice(naeste, aktuelt_run='naeste-tur')


def test_sen_render_fejl_efter_terminal_tilfoejer_en_besked_uden_at_aabne_turen(isolated_runtime, monkeypatch):
    from core.runtime import db_core
    m = Miljoe(isolated_runtime, monkeypatch)
    t = m.tilbud()
    m.terminal()
    def antal():
        with sqlite3.connect(str(db_core.DB_PATH)) as c:
            return c.execute('SELECT COUNT(*) FROM chat_messages WHERE session_id=?', (m.sid,)).fetchone()[0]
    foer = antal()
    assert m.post(t, 'render_failed').status_code == 204
    assert m.post(t, 'render_failed').status_code == 204                                  # idempotent
    assert antal() == foer + 1                                                          # præcis ÉN opfølgende besked, intet nyt run


def test_negative_kontroller_forkert_ejer_generation_revision_og_tilbagekaldt_token(isolated_runtime, monkeypatch):
    from core.identity import user_db, users
    from core.runtime import db_core, jarvisx_auth
    m = Miljoe(isolated_runtime, monkeypatch)
    t = m.tilbud()
    # forkert ejer: en anden gyldig bruger kan ikke kvittere for min flade
    anden = user_db.create_user(email='anden@example.test', name='anden', password='synthetic-password')  # pragma: allowlist secret
    user_db.set_email_verified(anden['user_id'], True)
    users.add_user(discord_id=anden['user_id'], name='anden', workspace=anden['workspace'])
    token_b = m.login('anden@example.test')
    assert m.post(t, 'rendered', token=token_b).status_code in (401, 403, 404)
    assert _obs('surface') == 'unknown'
    # forkert revision
    assert m.post(t, 'rendered', revision=2).status_code in (400, 404, 422)
    assert _obs('surface') == 'unknown'
    # ændret session-generation (autoritets-epoke) efter udstedelsen
    with sqlite3.connect(str(db_core.DB_PATH)) as c:
        c.execute('UPDATE chat_sessions SET flade_authority_epoch = flade_authority_epoch + 1 WHERE session_id=?', (m.sid,))
    assert m.post(t, 'rendered').status_code in (401, 403, 404)
    assert _obs('surface') == 'unknown'
    with sqlite3.connect(str(db_core.DB_PATH)) as c:
        c.execute('UPDATE chat_sessions SET flade_authority_epoch = flade_authority_epoch - 1 WHERE session_id=?', (m.sid,))
    # tilbagekaldt token: jti på blokeringslisten afvises, og en gendannet liste genaktiverer IKKE det tilbagekaldte token for kvitteringer
    jti = jarvisx_auth.verify_token(m.token).get('jti')
    assert jti, 'loginens token bærer jti'
    with sqlite3.connect(str(db_core.DB_PATH)) as c:
        c.execute('INSERT OR REPLACE INTO runtime_state_kv (key, value_json, updated_at) VALUES (?, ?, ?)',
                  (user_db._REVOKED_KEY, json.dumps([jti]), 'synthetic'))
    assert m.post(t, 'rendered').status_code in (401, 403, 404)
    assert _obs('surface') == 'unknown'


def test_rollback_af_piloten_genaktiverer_ikke_et_tilbagekaldt_token(isolated_runtime, monkeypatch):
    """Tilbagekaldelse er en liste over jti, ikke en egenskab ved piloten: slukkes piloten igen, er et tilbagekaldt token stadig afvist."""
    from core.identity import user_db
    from core.runtime import jarvisx_auth
    from core.runtime.db import set_runtime_state_value
    m = Miljoe(isolated_runtime, monkeypatch)
    jti = jarvisx_auth.verify_token(m.token).get('jti')
    assert jti
    from core.runtime import db_core
    with sqlite3.connect(str(db_core.DB_PATH)) as c:
        c.execute('INSERT OR REPLACE INTO runtime_state_kv (key, value_json, updated_at) VALUES (?, ?, ?)', (user_db._REVOKED_KEY, json.dumps([jti]), 'synthetic'))
    with pytest.raises(jarvisx_auth.AuthError):
        jarvisx_auth.verify_token(m.token)
    set_runtime_state_value('canonical_token_generation_pilot', False)                  # rollback
    with pytest.raises(jarvisx_auth.AuthError):
        jarvisx_auth.verify_token(m.token)
