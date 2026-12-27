"""425-genforsøget gennem den RIGTIGE Desk-klient (RenderAckCoordinator) mod en rigtig HTTP-server med kontrolleret timing.

Forskel fra test_flade_render_ack_route.py: der spiller testen klientens genforsøg selv. Her kører klientens egen kode
(`renderAck.ts`, via vitest) og sender over rigtig HTTP til den rigtige rute; serveren gøres terminal ved et FAST tidspunkt
efter klientens første 425. Målt: præcis ÉN accepteret observation, ingen ny ticket, én notits, ingen dobbeltleverance.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import socket
import sqlite3
import subprocess
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from fastapi import FastAPI

DESK = Path(__file__).resolve().parents[1] / 'apps' / 'jarvis-desk'
VITEST = DESK / 'node_modules' / '.bin' / 'vitest'
pytestmark = pytest.mark.skipif(not VITEST.exists() or not shutil.which('node'), reason='desk-afhængigheder ikke installeret')


@pytest.mark.parametrize("selected_owner", [False, True])
def test_rigtig_klient_genforsoeger_425_og_giver_praecis_en_observation(isolated_runtime, monkeypatch, tmp_path, selected_owner):
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes import chat_stream_v2 as route
    from core.identity import user_db, users, workspace_context
    from core.runtime import db_core
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions, flade_render_ack_state as ack
    from core.services.canonical_token_authority import active_generation
    from core.services.flade_ack_connections import AckConnections
    from core.services.flade_late_tickets import capture_generation, finish, initialize, issue

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    db_core.set_runtime_state_value('flade_render_ack_pilot', True)
    db_core.set_runtime_state_value('canonical_token_generation_pilot', False)
    assert not ack.enabled()
    if not selected_owner:
        db_core.set_runtime_state_value('canonical_token_generation_pilot', True)
        assert ack.enabled()
    role = 'owner' if selected_owner else 'member'
    from core.services import keyring_store
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='real-425@example.test', name='render', role=role, password='synthetic-password')  # pragma: allowlist secret
    uid, workspace = user['user_id'], user['workspace']
    external = '1234567890123456789' if selected_owner else uid
    users.add_user(discord_id=external, name='render', workspace=workspace, role=role)
    if selected_owner:
        from core.runtime import db, jarvisx_auth
        from core.services import flade_render_login, google_login
        db.update_user_row(uid, {'discord_id_enc': user_db._enc(uid, external)})
        user_db.set_google_email(external, 'real-425@example.test', role=role)
        legacy = issue_token(user_id=external, role=role)['token']
        db_core.set_runtime_state_value(flade_render_login.STATE_KEY, {
            'user_id': uid, 'generation': active_generation(uid)})
        assert ack.enabled()
        nonce, state = google_login.begin_login()
        google_login.complete(state, 'real-425@example.test')
        login = google_login.take_result(nonce)
        assert login['status'] == 'ok' and login['user_id'] == external
        token = login['token']
        claims = jarvisx_auth.verify_token(token)
        assert claims['sub'] == external and 'canonical_generation' not in claims
        assert flade_render_login.render_generation(claims, uid) == active_generation(uid)
        assert flade_render_login.render_generation(claims, 'other') is None
        from core.runtime import token_renewal
        fresh = token_renewal.renew(token)
        assert fresh["ok"]
        renewed = jarvisx_auth.verify_token(fresh["token"])
        assert renewed["sub"] == external
        assert flade_render_login.render_generation(renewed, uid) == active_generation(uid)
        assert flade_render_login.render_generation(jarvisx_auth.verify_token(legacy), uid) is None
        assert 'canonical_generation' not in jarvisx_auth.verify_token(legacy)
    ctx = workspace_context.set_context(workspace_name=workspace, user_id=uid, role=role)
    try:
        sid = chat_sessions.create_chat_session(title='Synthetic')['id']
        surface = '```jarvis-ui\n{"type":"comparison","title":"A mod B","columns":["A","B"],"rows":[{"label":"Pris","values":["1","2"]}]}\n```'
        chat_sessions.append_chat_message(session_id=sid, role='assistant', content=surface, run_id='run')
    finally:
        workspace_context.reset_context(ctx)
    scope = ack.RunScope(uid, workspace, sid, 'run')
    broker = AckConnections()
    monkeypatch.setattr(route, '_render_ack_connections', broker)
    connection = broker.open(scope)
    ticket = broker.offer(connection, 'surface', 1)
    initialize()
    assert issue(scope, connection, ticket, hashlib.sha256(surface.encode()).hexdigest(), expected_generation=capture_generation(scope))
    assert broker.consume_failure(scope, {'surface'}, final=True) is None          # runnet er finaliseret, men IKKE terminalt
    if not selected_owner:
        token = issue_token(user_id=uid, role=role, canonical_generation=active_generation(uid))['token']

    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(route.router)
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=port, log_level='warning'))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    assert server.started

    offer = {'type': 'flade_ack_offer', 'session_id': sid, 'run_id': 'run', 'connection_id': connection, 'surface_id': 'surface',
             'revision': 1, 'nonce': ticket.nonce, 'block_index': 0, 'start': 0, 'end': 10}
    out = tmp_path / 'ud.json'
    env = {**__import__('os').environ, 'RA_URL': f'http://127.0.0.1:{port}', 'RA_TOKEN': token,
           'RA_OFFER': json.dumps(offer), 'RA_OUT': str(out)}
    cfg = tmp_path / 'vitest.real.config.mjs'              # repoet er skrivebeskyttet under bwrap: en enkel .mjs-config kræver ingen temp-fil ved siden af
    cfg.write_text("export default { test: { environment: 'node', include: ['src/lib/renderAck.real.test.ts'] }, cacheDir: process.env.RA_CACHE }\n")
    env['RA_CACHE'] = str(tmp_path / 'vite-cache')
    env['TMPDIR'] = str(tmp_path)
    proc = subprocess.Popen([str(VITEST), 'run', '--config', str(cfg), '--root', str(DESK), 'src/lib/renderAck.real.test.ts'], cwd=DESK, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        time.sleep(1.2)        # klienten har sendt (425) og kaldt finish(); nu er serveren stadig ikke terminal
        assert not out.exists()
        assert finish(scope, connection, terminal=True)        # kontrolleret tidspunkt: terminal ca. 1,2 s efter første forsøg
        broker.close(connection)
        log = proc.communicate(timeout=60)[0]
    finally:
        server.should_exit = True
        if proc.poll() is None:
            proc.kill()
    assert proc.returncode == 0, log
    res = json.loads(out.read_text())
    statuser = [x['status'] for x in res['tidslinje']]
    print('TIDSLINJE', res['tidslinje'])
    assert statuser[0] == 425 and statuser[-1] == 204, statuser
    assert statuser.count(204) == 1 and set(statuser) <= {425, 204}, statuser            # ingen 5xx/dobbelt-accept
    assert statuser.count(425) >= 3                                                      # klienten genforsøgte hver ~100 ms mens serveren ventede
    assert res['accepteret'] == 1
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        rows = conn.execute('SELECT observation, failure_context, followup_id FROM flade_late_tickets').fetchall()
    assert len(rows) == 1 and rows[0][0] == 'render_failed' and '"via":"sen"' in rows[0][1] and rows[0][2].startswith('message-render-')
    c = workspace_context.set_context(workspace_name=workspace, user_id=uid, role=role)
    try:
        beskeder = chat_sessions.get_chat_session(sid)['messages']
    finally:
        workspace_context.reset_context(c)
    assert len(beskeder) == 2                                                            # originalen + PRÆCIS én notits

    from core.services.prompt_sections.flade_render_feedback import flade_render_feedback_section as feedback

    def note(session_id):
        ctx = workspace_context.set_context(workspace_name=workspace, user_id=uid, role=role, session_id=session_id)
        try:
            return feedback()
        finally:
            workspace_context.reset_context(ctx)

    assert not note(sid)
    db_core.set_runtime_state_value('flade_render_feedback_v1', True)
    assert not note(sid + '-other')
    assert 'status=render_failed' in note(sid)
    assert 'type=comparison' in note(sid)
    if selected_owner:
        db_core.set_runtime_state_value(flade_render_login.STATE_KEY, None)
        assert jarvisx_auth.verify_token(legacy)['sub'] == external
        assert jarvisx_auth.verify_token(token)['sub'] == external
        assert flade_render_login.render_generation(jarvisx_auth.verify_token(token), uid) is None
    db_core.set_runtime_state_value('flade_render_feedback_v1', False)
    assert not note(sid)
    db_core.set_runtime_state_value('canonical_token_generation_pilot', False)
    assert not ack.enabled()
    db_core.set_runtime_state_value('flade_render_feedback_v1', True)
    ctx = workspace_context.set_context(workspace_name=workspace, user_id=uid, role=role, session_id=sid)
    try:
        chat_sessions.append_chat_message(session_id=sid, role='user', content='Next')
        assert 'status=render_failed' in note(sid)
        chat_sessions.append_chat_message(session_id=sid, role='assistant', content='Completed', run_id='next')
        chat_sessions.append_chat_message(session_id=sid, role='user', content='Second')
    finally:
        workspace_context.reset_context(ctx)
    assert not note(sid)  # Ticketen er endnu gyldig, men næste tur er passeret.
