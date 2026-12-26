"""Serviceprincipal-token (Nexus-JIT) under og uden `canonical_token_generation_pilot` — mod den RIGTIGE app (middleware, /nexus-montering).

Maaler HTTP-adgang (200 + et rigtigt svar paa `initialize`), tilbagekaldelse (principal og jti), vaerdierne i claims og at hver afvisning
sker af den grund vi paastaar. Piloten er kun taendt i den isolerede DB.
"""
from __future__ import annotations

import json

import jwt
import pytest
from fastapi.testclient import TestClient

HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
BODY = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                   "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}})


@pytest.fixture()
def m(isolated_runtime, monkeypatch):
    from core.runtime import jarvisx_auth
    monkeypatch.setenv('JARVIS_ENABLE_RUNTIME_SERVICES', '0')  # lifespan maa ikke starte daemoner
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    monkeypatch.setattr(jarvisx_auth, 'auth_required', lambda: True)
    from apps.api.jarvis_api.app import app
    from core.services import nexus_jit
    nexus_jit._cache.clear()

    class M:
        @staticmethod
        def pilot(til):
            from core.runtime.db import set_runtime_state_value
            set_runtime_state_value('canonical_token_generation_pilot', bool(til))

        @staticmethod
        def initialize(token, path='/nexus/'):
            with TestClient(app, raise_server_exceptions=False) as c:
                return c.post(path, content=BODY, headers={**HEADERS, 'Authorization': 'Bearer ' + token})

        @staticmethod
        def get(token, path):
            with TestClient(app, raise_server_exceptions=False) as c:
                return c.get(path, headers={'Authorization': 'Bearer ' + token})

    return M


def _besked(r):
    text = r.text
    if 'text/event-stream' in r.headers.get('content-type', ''):
        text = next(line[5:].strip() for line in text.splitlines() if line.startswith('data:'))
    return json.loads(text)


@pytest.mark.parametrize('pilot', [False, True])
def test_jit_token_giver_http_adgang_til_nexus_med_og_uden_pilot(m, pilot):
    from core.runtime.jarvisx_auth import verify_token
    from core.services import nexus_jit
    m.pilot(pilot)
    token = nexus_jit.mint('jarvis')
    claims = verify_token(token, allow_service_principal=True)
    assert claims['sub'] == 'jarvis' and claims['service_principal'] == 'jarvis' and 'canonical_generation' not in claims
    assert claims['role'] == 'owner' and 0 < claims['exp'] - claims['iat'] <= 900 and claims['jti']
    r = m.initialize(token)
    assert r.status_code == 200, r.text
    assert _besked(r)['result']['serverInfo']['name']


@pytest.mark.parametrize('pilot', [False, True])
def test_service_token_er_ikke_gyldigt_uden_for_nexus(m, pilot):
    from core.services import nexus_jit
    m.pilot(pilot)
    token = nexus_jit.mint('jarvis')
    for sti in ('/api/auth/whoami', '/chat/sessions', '/mcp', '/status'):
        r = m.get(token, sti)
        assert r.status_code == 401, (sti, r.status_code, r.text)
        assert 'not permitted here' in r.json().get('error', ''), (sti, r.text)


def test_principal_tilbagekaldelse_giver_401_paa_naeste_kald_og_mint_stopper(m):
    from core.services import nexus_collaboration as nx
    from core.services import nexus_jit
    m.pilot(True)
    token = nexus_jit.mint('jarvis')
    assert m.initialize(token).status_code == 200
    assert nx.revoke_principal('jarvis', reason='test')['status'] == 'ok'
    r = m.initialize(token)
    assert r.status_code == 401 and 'service principal not valid' in r.json()['error']
    assert nexus_jit.mint('jarvis') == ''
    nx.restore_principal('jarvis')
    assert m.initialize(token).status_code == 200


def test_jti_tilbagekaldelse_rammer_kun_det_ene_token(m):
    from core.runtime.jarvisx_auth import verify_token
    from core.runtime.token_renewal import revoke_user_tokens
    from core.services import nexus_jit
    m.pilot(True)
    token = nexus_jit.mint('jarvis', ttl_seconds=300)
    assert m.initialize(token).status_code == 200
    assert revoke_user_tokens('jarvis') >= 1
    r = m.initialize(token)
    assert r.status_code == 401 and r.json()['error'] == 'token revoked'
    with pytest.raises(Exception):
        verify_token(token, allow_service_principal=True)


def _signed(m, **over):
    from core.runtime import jarvisx_auth
    import time
    now = int(time.time())
    base = {'sub': 'jarvis', 'role': 'owner', 'iss': jarvisx_auth._ISSUER, 'iat': now, 'exp': now + 60, 'jti': 'abc123',
            'service_principal': 'jarvis', 'nexus_jit': True, 'nexus_surface': 'internal'}
    base.update(over)
    return jwt.encode({k: v for k, v in base.items() if v is not None}, jarvisx_auth._read_secret(), algorithm='HS256')


@pytest.mark.parametrize('over,fragment', [
    ({'jti': None}, 'service principal not valid'),
    ({'exp': 'plus', 'ttl': 901}, 'service principal not valid'),
    ({'service_principal': 'external:chatgpt', 'sub': 'external:chatgpt'}, 'service principal not valid'),
    ({'service_principal': 'jarvis', 'sub': 'ukendt'}, 'service principal not valid'),
    ({'canonical_generation': 1}, 'service principal not valid'),
    ({'nexus_jit': None}, 'service principal not valid'),
    ({'nexus_surface': 'external'}, 'service principal not valid'),
    ({'sub': '1246415163603816499', 'service_principal': '1246415163603816499'}, 'service principal not valid'),
])
def test_forfalskede_eller_ufuldstaendige_serviceformer_afvises_under_pilot(m, over, fragment):
    import time
    m.pilot(True)
    over = dict(over)
    if over.pop('exp', None) == 'plus':
        over['exp'] = int(time.time()) + over.pop('ttl')
    r = m.initialize(_signed(m, **over))
    assert r.status_code == 401, r.text
    assert fragment in r.json()['error']


def test_almindeligt_token_for_jarvis_uden_serviceform_afvises_stadig_af_piloten_og_af_fladen(m):
    from core.runtime.jarvisx_auth import issue_token
    m.pilot(False)
    langlivet = issue_token(user_id='jarvis', role='owner', ttl_days=30)['token']
    assert m.initialize(langlivet).status_code == 403  # ejerens form: fladen afviser
    m.pilot(True)
    r = m.initialize(langlivet)
    assert r.status_code == 401 and r.json()['error'] == 'account generation unavailable'


def test_nexus_jit_claim_alene_paa_et_almindeligt_token_er_ikke_et_bevis(m):
    from core.runtime.jarvisx_auth import issue_token
    m.pilot(False)
    smuglet = issue_token(user_id='jarvis', role='owner', ttl_days=1,
                          extra_claims={'nexus_jit': True, 'nexus_surface': 'internal', 'service_principal': 'jarvis'})['token']
    claims = jwt.decode(smuglet, options={'verify_signature': False})
    assert 'service_principal' not in claims
    assert m.initialize(smuglet).status_code == 403


def test_service_token_kan_ikke_udstedes_for_ekstern_eller_ukendt_eller_med_lang_levetid(m):
    from core.runtime.jarvisx_auth import issue_token
    m.pilot(True)
    for uid, ttl in (('external:chatgpt', 60), ('ukendt', 60), ('jarvis', 901), ('jarvis', 0)):
        with pytest.raises(ValueError, match='service principal'):
            issue_token(user_id=uid, role='owner', ttl_seconds=ttl, service_principal=uid)
    with pytest.raises(ValueError, match='service principal'):
        issue_token(user_id='jarvis', role='owner', ttl_seconds=60, service_principal='andre')


def test_pilot_rollback_goer_et_udstedt_service_token_hverken_ugyldigt_eller_bredere(m):
    from core.services import nexus_jit
    m.pilot(True)
    token = nexus_jit.mint('jarvis')
    m.pilot(False)
    assert m.initialize(token).status_code == 200
    assert m.get(token, '/status').status_code == 401


# ----------------------------------------------------------------- andre transportveje (deny-by-default)

def test_verify_token_afviser_serviceformen_som_standard_og_slipper_den_kun_igennem_ved_opt_in(m):
    from core.runtime.jarvisx_auth import AuthError, verify_token
    from core.services import nexus_jit
    m.pilot(True)
    token = nexus_jit.mint('jarvis')
    with pytest.raises(AuthError, match='not permitted here'):
        verify_token(token)
    assert verify_token(token, allow_service_principal=True)['service_principal'] == 'jarvis'


def test_kun_to_kaldesteder_opter_ind_i_serviceformen():
    import ast
    from pathlib import Path
    rod = Path(__file__).resolve().parents[1]
    fundet = set()
    for f in list((rod / 'apps').rglob('*.py')) + list((rod / 'core').rglob('*.py')):
        if '__pycache__' in f.parts:
            continue
        for n in ast.walk(ast.parse(f.read_text(encoding='utf-8'))):
            if isinstance(n, ast.keyword) and n.arg == 'allow_service_principal' and not (isinstance(n.value, ast.Constant) and n.value.value is False):
                fundet.add(str(f.relative_to(rod)))
    assert fundet == {'apps/api/jarvis_api/middleware/jarvisx_user_routing.py', 'apps/api/jarvis_api/nexus_surface.py'}


@pytest.mark.parametrize('pilot', [False, True])
def test_websocket_ruterne_afviser_serviceformen_men_slipper_et_almindeligt_stemplet_token_igennem(m, pilot):
    from starlette.websockets import WebSocketDisconnect
    from apps.api.jarvis_api.app import app
    from core.runtime import ws_auth
    from core.runtime.jarvisx_auth import issue_token
    from core.services import nexus_jit
    m.pilot(pilot)
    sp = nexus_jit.mint('jarvis')
    assert ws_auth.verificer(sp) is None
    for sti in ('/ws', '/ws/browser', '/ws/desktop', '/api/jarvisx-bridge/ws'):
        with TestClient(app) as c:
            with pytest.raises(WebSocketDisconnect):
                with c.websocket_connect(sti, headers={'Authorization': 'Bearer ' + sp}) as ws:
                    ws.receive_text()
            with pytest.raises(WebSocketDisconnect):
                with c.websocket_connect(sti, subprotocols=['jarvis-bearer', sp]) as ws:
                    ws.receive_text()


def test_en_anden_http_rute_med_egen_verificering_afviser_serviceformen(m):
    from core.services import nexus_jit
    m.pilot(True)
    token = nexus_jit.mint('jarvis')
    for sti in ('/nexus-files/workspaces', '/nexusx', '/account/profile', '/chat/active-runs'):
        r = m.get(token, sti)
        assert r.status_code == 401, (sti, r.status_code)


def test_paa_nexus_gaelder_mandat_og_vaerktoejsfladen_stadig(m):
    from apps.api.jarvis_api import nexus_surface
    from apps.api.jarvis_api.app import app
    from core.services import nexus_collaboration as nx
    from core.services import nexus_jit
    m.pilot(True)
    token = nexus_jit.mint('jarvis')
    with TestClient(app, raise_server_exceptions=False) as c:
        h = {**HEADERS, 'Authorization': 'Bearer ' + token}
        init = c.post('/nexus/', content=BODY, headers=h)
        assert init.status_code == 200
        sid = init.headers['mcp-session-id']
        h2 = {**h, 'mcp-session-id': sid}
        c.post('/nexus/', content=json.dumps({'jsonrpc': '2.0', 'method': 'notifications/initialized'}), headers=h2)
        tl = c.post('/nexus/', content=json.dumps({'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'}), headers=h2)
        navne = {t['name'] for t in _besked(tl)['result']['tools']}
        assert navne == set(nexus_surface.NEXUS_TOOLS), navne ^ set(nexus_surface.NEXUS_TOOLS)
        assert 'nexus_hand_over' not in navne and not any(n.startswith('jarvis_') for n in navne)
        # mandatet gaelder stadig: en principal der ikke laengere er aktiv i registret mister adgangen midt i sessionen
        nx.revoke_principal('jarvis', reason='test')
        efter = c.post('/nexus/', content=json.dumps({'jsonrpc': '2.0', 'id': 3, 'method': 'tools/list'}), headers=h2)
        assert efter.status_code == 401
