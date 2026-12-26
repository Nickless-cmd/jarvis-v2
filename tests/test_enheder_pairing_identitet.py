"""Trin 1.3 (25/12-2026): enheder og pairing under begge identitets-former (L = ekstern/kontekst, K = kanonisk token-principal).

Enheds-rækkerne (`enheder`, push m.fl.) er nøglet på KONTEKST-id'et (L) og læses via middlewarens binding; tokens udstedes for kalderens EGEN `sub`
(med generation). Testene kører mod rigtig isoleret DB med rigtig login/middleware/route; piloten er kun tændt i test-DB'en.
"""
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

EKSTERN = '555000111222333'


@pytest.fixture()
def miljoe(isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes.auth import router as auth_router
    from apps.api.jarvis_api.routes.auth_enheder import router as enheder_router
    from core.identity import user_db, users
    from core.runtime import db as db_users
    from core.runtime import jarvisx_auth
    from core.services import device_pairing

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    monkeypatch.setattr(jarvisx_auth, 'auth_required', lambda: True)
    monkeypatch.setattr(device_pairing, 'kraev_totp', lambda uid, code: None)
    user = user_db.create_user(email='ejer-enhed@example.test', name='Ejer', password='synthetic-password', role='owner')  # pragma: allowlist secret
    uid = user['user_id']
    user_db.set_email_verified(uid, True)
    db_users.update_user_row(uid, {'discord_id_enc': user_db._enc(uid, EKSTERN)})
    users.add_user(discord_id=EKSTERN, name='Ejer', workspace=user['workspace'], role='owner')
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(auth_router)
    app.include_router(enheder_router)

    class M:
        K = uid
        L = EKSTERN
        client = TestClient(app)

        @staticmethod
        def pilot(til):
            from core.runtime.db import set_runtime_state_value
            set_runtime_state_value('canonical_token_generation_pilot', bool(til))

        @staticmethod
        def k_token():
            r = M.client.post('/api/auth/login', json={'email': 'ejer-enhed@example.test', 'password': 'synthetic-password'})  # pragma: allowlist secret
            assert r.status_code == 200, r.text
            return r.json()['token']

        @staticmethod
        def legacy_token():
            return jarvisx_auth.issue_token(user_id=EKSTERN, role='owner')['token']

        @staticmethod
        def hdr(t):
            return {'Authorization': 'Bearer ' + t}

    return M


def _par(m, token):
    kode = m.client.post('/api/auth/pair/create', headers=m.hdr(token), json={'totp': 'x'})
    assert kode.status_code == 200, kode.text
    r = m.client.post('/api/auth/pair/redeem', json={'code': kode.json()['code'], 'navn': 'telefon'})
    assert r.status_code == 200, r.text
    return r.json()


def test_k_token_med_generation_kan_pare_en_telefon_der_nogles_paa_kontekst_id_og_baerer_principalen(miljoe):
    from core.runtime import db_devices, jarvisx_auth
    m = miljoe
    m.pilot(True)
    tok = m.k_token()
    gen = jarvisx_auth.verify_token(tok)['canonical_generation']
    svar = _par(m, tok)
    claims = jarvisx_auth.verify_token(svar['token'])
    assert claims['sub'] == m.K and claims['canonical_generation'] == gen and svar['user_id'] == m.K     # tokenets egen principal
    assert [e['id'] for e in db_devices.liste(m.L)] == [svar['enhed']] and db_devices.liste(m.K) == []  # enheds-ejer = kontekst-id, ingen dublet
    assert db_devices.maa_bruge_kode(m.L, enhed=svar['enhed']) is True
    # telefonens egne anmodninger (K-token) ser samme enhed via middlewaren
    r = m.client.get('/api/auth/enheder', headers=m.hdr(svar['token']))
    assert r.status_code == 200 and [e['id'] for e in r.json()['enheder']] == [svar['enhed']]


def test_legacy_owner_token_parer_uaendret_og_giver_en_legacy_telefon_token(miljoe):
    from core.runtime import db_devices, jarvisx_auth
    m = miljoe
    m.pilot(False)
    svar = _par(m, m.legacy_token())
    claims = jarvisx_auth.verify_token(svar['token'])
    assert claims['sub'] == m.L and 'canonical_generation' not in claims and svar['user_id'] == m.L
    assert [e['id'] for e in db_devices.liste(m.L)] == [svar['enhed']] and db_devices.liste(m.K) == []


def test_k_token_uden_generation_pilot_slukket_kan_ogsaa_pare_og_giver_samme_enheds_raekke(miljoe):
    """Før trin 1.3 gav `sub != kontekst-id` en 401 for enhver bruger hvis token bærer det kanoniske id (fx medlemmerne)."""
    from core.runtime import db_devices, jarvisx_auth
    m = miljoe
    m.pilot(False)
    tok = m.k_token()
    assert 'canonical_generation' not in jarvisx_auth.verify_token(tok)
    svar = _par(m, tok)
    assert jarvisx_auth.verify_token(svar['token'])['sub'] == m.K
    assert [e['id'] for e in db_devices.liste(m.L)] == [svar['enhed']]
    # begge former ser den SAMME liste via ruten
    for t in (tok, m.legacy_token()):
        assert [e['id'] for e in m.client.get('/api/auth/enheder', headers=m.hdr(t)).json()['enheder']] == [svar['enhed']]


def test_pairing_afviser_en_generation_der_ikke_hoerer_til_principalen(miljoe):
    from core.services import device_pairing
    m = miljoe
    m.pilot(True)
    from core.runtime import jarvisx_auth
    gen = jarvisx_auth.verify_token(m.k_token())['canonical_generation']
    assert device_pairing.create_pairing(m.L, 'owner', canonical_generation=gen)['status'] == 'error'                 # L er ikke generationens principal
    assert device_pairing.create_pairing(m.L, 'owner', canonical_generation=gen, principal='fremmed')['status'] == 'error'
    assert device_pairing.create_pairing(m.L, 'owner', canonical_generation=gen, principal=m.K)['status'] == 'ok'


def test_pairing_kode_er_engangs_og_en_slettet_principal_giver_ingen_telefon(miljoe):
    from core.runtime import db_devices
    from core.runtime.db_core import connect
    from core.services import device_pairing
    m = miljoe
    m.pilot(True)
    from core.runtime import jarvisx_auth
    gen = jarvisx_auth.verify_token(m.k_token())['canonical_generation']
    kode = device_pairing.create_pairing(m.L, 'owner', canonical_generation=gen, principal=m.K)['code']
    with connect() as c:
        c.execute('DELETE FROM users WHERE user_id=?', (m.K,))
    assert device_pairing.redeem(kode) is None and db_devices.liste(m.L) == []


def test_registrering_af_computer_udsteder_token_for_kalderens_egen_sub_med_generation_og_app_id(miljoe):
    from core.runtime import db_devices, jarvisx_auth
    m = miljoe
    m.pilot(True)
    tok = m.k_token()
    gen = jarvisx_auth.verify_token(tok)['canonical_generation']
    r = m.client.post('/api/auth/enheder/denne-computer', headers=m.hdr(tok), json={'totp': 'x', 'app_id': 'desk-app-1', 'navn': 'Min computer'})
    assert r.status_code == 200, r.text
    ny = jarvisx_auth.verify_token(r.json()['token'])
    assert ny['sub'] == m.K and ny['canonical_generation'] == gen and ny['app_id'] == 'desk-app-1'
    assert db_devices.maa_bruge_kode(m.L, app_id='desk-app-1') is True and db_devices.liste(m.K) == []
    # legacy-owner: token for L (uændret adfærd)
    m.pilot(False)
    r2 = m.client.post('/api/auth/enheder/denne-computer', headers=m.hdr(m.legacy_token()), json={'totp': 'x', 'app_id': 'desk-app-2', 'navn': 'Gammel'})
    assert r2.status_code == 200 and jarvisx_auth.verify_token(r2.json()['token'])['sub'] == m.L


def test_refresh_bevarer_owner_rollen_for_en_kanonisk_principal_og_tilbagekaldelse_rammer_begge_former(miljoe):
    from core.runtime import jarvisx_auth, refresh_tokens
    m = miljoe
    m.pilot(True)
    gen = jarvisx_auth.verify_token(m.k_token())['canonical_generation']
    rt = refresh_tokens.issue_refresh_token(m.K, canonical_generation=gen)
    ud = refresh_tokens.rotate_refresh_token(rt)
    assert ud['ok'] and jarvisx_auth.verify_token(ud['access_token'])['role'] == 'owner'      # før: «member» fordi K ikke er et Discord-id
    assert refresh_tokens.revoke_all(m.L) >= 1                                                  # tilbagekaldelse via den ANDEN id-form
    assert refresh_tokens.verify_refresh_token(ud['refresh_token']) is None
