"""Trin 2 (25/12-2026): TØR PRØVEKØRSEL af owner-identitetens overgang L → K, i et isoleret miljø (isoleret DB; piloten er kun tændt DER).

To faser mod den RIGTIGE app (alle routere, middleware): (A) baseline = legacy owner-token (`sub` = Discord-id, piloten FRA), (B) K-token fra den autoritative
login-rute (piloten TIL, med `canonical_generation`). Hver GET-rute uden path-parametre kaldes i begge faser; en afvigelse i statuskode er et FUND, og kun
dokumenterede afvigelser (`FORVENTET_AFVIGELSE`) er tilladt. Ingen produktionsflag, ingen særskilt tokenudstedelse (K-tokenet kommer fra `/api/auth/login`).

* Den ALTID-TÆNDTE del (`test_udvalgte_rutefamilier_…`) dækker repræsentative familier.
* Den BREDE del (alle ~430 GET-ruter) køres med `JARVIS_TRIN2_BRED=1` (minutter): `JARVIS_TRIN2_BRED=1 pytest tests/test_trin2_taer_proevekoersel.py -q`.
"""
import json
import os
import re
from pathlib import Path

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

pytestmark = pytest.mark.strikt_session_ejer      # den rigtige session-ejer-invariant (testmiljøet lader ellers id'et gå uændret igennem)

EKSTERN = '555000111222333'
UDELAD = re.compile(r'stream|/ws|websocket|sse|events|subscribe|tail|/live|poll|watch|long|wait|download|export|logs?$|screen|camera|mic|voice|tts|stt|audio|video|desktop', re.I)

# Dokumenterede, FORKLAREDE afvigelser (rute-præfiks → hvad der er ændret og hvorfor det er forventet/ønsket). Alt andet er et fund.
FORVENTET_AFVIGELSE: dict[str, str] = {}

KURATEREDE = [
    '/api/auth/whoami', '/api/auth/enheder', '/chat/sessions', '/chat/active-runs', '/api/routines', '/api/notifications', '/api/presence/state',
    '/mc/runtime', '/central/status', '/account/profile', '/status', '/health',
]


@pytest.fixture()
def miljoe(isolated_runtime, monkeypatch):
    from core.identity import user_db, users
    from core.runtime import db as db_users
    from core.runtime import jarvisx_auth

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user = user_db.create_user(email='dry-owner@example.test', name='Ejer', password='synthetic-password', role='owner')  # pragma: allowlist secret
    uid = user['user_id']
    user_db.set_email_verified(uid, True)
    db_users.update_user_row(uid, {'discord_id_enc': user_db._enc(uid, EKSTERN)})
    users.add_user(discord_id=EKSTERN, name='Ejer', workspace=user['workspace'], role='owner')
    from apps.api.jarvis_api.app import app
    monkeypatch.setattr(jarvisx_auth, 'auth_required', lambda: True)

    class M:
        K = uid
        L = EKSTERN
        client = TestClient(app, raise_server_exceptions=False)

        @staticmethod
        def pilot(til):
            from core.runtime.db import set_runtime_state_value
            set_runtime_state_value('canonical_token_generation_pilot', bool(til))

        @staticmethod
        def token(art):
            if art == 'legacy':
                return jarvisx_auth.issue_token(user_id=EKSTERN, role='owner')['token']
            r = M.client.post('/api/auth/login', json={'email': 'dry-owner@example.test', 'password': 'synthetic-password'})  # pragma: allowlist secret
            assert r.status_code == 200, r.text
            return r.json()['token']

    return M


def _gettes():
    from apps.api.jarvis_api.app import app
    return sorted({r.path for r in app.routes if isinstance(r, APIRoute) and 'GET' in r.methods and '{' not in r.path and not UDELAD.search(r.path)})


def _kald(m, token, sti):
    try:
        r = m.client.get(sti, headers={'Authorization': 'Bearer ' + token})
        return r.status_code
    except Exception as exc:  # noqa: BLE001 — en rute der kaster er også et udfald
        return f'EXC:{type(exc).__name__}'


def _fase(m, art, stier):
    m.pilot(art == 'k')
    tok = m.token('legacy' if art == 'legacy' else 'k')
    return {s: _kald(m, tok, s) for s in stier}


def _sammenlign(a, b):
    afvig = {s: (a[s], b[s]) for s in a if a[s] != b[s]}
    uforklaret = {s: v for s, v in afvig.items() if not any(s.startswith(p) for p in FORVENTET_AFVIGELSE)}
    return afvig, uforklaret


def _tre_faser(m, stier):
    """legacy → K → legacy: den ANDEN legacy-kørsel er den varme baseline. Lazy initialisering (tabeller, arbejdsrum) gør ellers første fase sammenligneligt dårligere
    end anden — en rækkefølge-effekt der ikke har med identitet at gøre."""
    a1 = _fase(m, 'legacy', stier)
    b = _fase(m, 'k', stier)
    a2 = _fase(m, 'legacy', stier)
    return a1, b, a2


def test_udvalgte_rutefamilier_giver_samme_svar_for_en_k_token_med_generation_som_for_en_legacy_owner_token(miljoe):
    eksisterende = set(_gettes())
    stier = [s for s in KURATEREDE if s in eksisterende]
    assert len(stier) >= 5, f'for få af de kuraterede ruter findes: {stier}'
    a1, b, a2 = _tre_faser(miljoe, stier)
    afvig, uforklaret = _sammenlign(a2, b)
    assert not uforklaret, f'uforklarede afvigelser (varm baseline, k): {uforklaret}'


@pytest.mark.skipif(not os.environ.get('JARVIS_TRIN2_BRED'), reason='bred prøvekørsel kun med JARVIS_TRIN2_BRED=1 (minutter)')
def test_bred_proevekoersel_alle_get_ruter(miljoe, tmp_path):
    stier = _gettes()
    a1, b, a = _tre_faser(miljoe, stier)
    orden = {s: (a1[s], a[s]) for s in stier if a1[s] != a[s]}
    afvig, uforklaret = _sammenlign(a, b)
    import collections
    print(f'\nTRIN2: {len(stier)} ruter, {len(afvig)} afvigelser')
    print('TRIN2 rækkefølge-effekt (legacy1 → legacy2, ikke identitet):', orden)
    print('TRIN2 baseline(varm):', dict(collections.Counter(str(v) for v in a.values())))
    print('TRIN2 k       :', dict(collections.Counter(str(v) for v in b.values())))
    for sti, (x, y) in sorted(afvig.items()):
        print(f'TRIN2 AFVIGELSE {sti}: baseline={x} k={y}')
    ud = '(stdout)'
    assert not uforklaret, f'{len(uforklaret)} uforklarede afvigelser — se {ud}'


# ---- tilstandsfulde flows (skrivende) — samme udfald for legacy-owner og K-token ---------------------------------------------------------------

def _flows(m, art):
    """Kører de identitetsfølsomme skrive-flows med et token af den givne art og returnerer udfaldet i en sammenlignelig form."""
    from core.runtime import db_devices, jarvisx_auth
    from core.services import device_pairing
    from core.services.jarvisx_bridge import bridge_registry
    import core.services.inbox_identity as ii

    m.pilot(art == 'k')
    tok = m.token('legacy' if art == 'legacy' else 'k')
    h = {'Authorization': 'Bearer ' + tok}
    ud: dict = {}
    c = m.client

    # sessioner: oprettelse, læsning, liste, omdøbning — og at ejerstemplet er den KANONISKE bruger uanset token-form
    r = c.post('/chat/sessions', headers=h, json={'title': f'dry-{art}'})
    ud['opret_session'] = r.status_code
    sid = (r.json().get('session') or {}).get('id') if r.status_code == 200 else None
    if sid:
        from core.runtime.db_core import connect
        with connect() as conn:
            ud['session_ejer_er_k'] = conn.execute('SELECT owner_user_id FROM chat_sessions WHERE session_id=?', (sid,)).fetchone()[0] == m.K
        ud['hent_session'] = c.get(f'/chat/sessions/{sid}', headers=h).status_code
        ud['liste_har_session'] = any(x.get('id') == sid for x in (c.get('/chat/sessions', headers=h).json().get('items') or []))
        ud['omdoeb'] = c.put(f'/chat/sessions/{sid}/rename', headers=h, json={'title': 'omdøbt'}).status_code

    # enheder: parring og computer-registrering
    from unittest import mock
    foer_enheder = len(db_devices.liste(m.L))
    with mock.patch.object(device_pairing, 'kraev_totp', lambda uid, code: None):
        kode = c.post('/api/auth/pair/create', headers=h, json={'totp': 'x'})
        ud['pair_create'] = kode.status_code
        if kode.status_code == 200:
            red = c.post('/api/auth/pair/redeem', json={'code': kode.json()['code'], 'navn': 'tlf'})
            ud['pair_redeem'] = red.status_code
            ud['telefon_token_gyldig'] = bool(jarvisx_auth.verify_token(red.json()['token']))
        reg = c.post('/api/auth/enheder/denne-computer', headers=h, json={'totp': 'x', 'app_id': f'app-{art}', 'navn': 'pc'})
        ud['registrer_computer'] = reg.status_code
        ud['computer_token_med_app_id'] = bool(reg.status_code == 200 and jarvisx_auth.verify_token(reg.json()['token']).get('app_id') == f'app-{art}')
    ud['nye_enheder'] = len(db_devices.liste(m.L)) - foer_enheder                 # delta: begge faser deler DB, så det absolutte tal er kumulativt
    ud['ingen_k_raekker'] = db_devices.liste(m.K) == []

    # broen: registrering med BEGGE id-former over rigtig WebSocket og rigtig token-verifikation
    bridge_registry.clear()
    ii.ryd_cache()
    for registreret in (m.L, m.K):
        try:
            with c.websocket_connect('/api/jarvisx-bridge/ws', headers=h) as ws:
                ws.send_json({'type': 'register', 'user_id': registreret, 'client_id': f'desk-{registreret[:4]}', 'client': 'desk', 'capabilities': ['operator_bash']})
                ud[f'bro_registreret_{"L" if registreret == m.L else "K"}'] = ws.receive_json().get('type')
                ud[f'bro_fundet_L_{"L" if registreret == m.L else "K"}'] = bridge_registry.get_bridge(m.L) is not None
                ud[f'bro_fundet_K_{"L" if registreret == m.L else "K"}'] = bridge_registry.get_bridge(m.K) is not None
        except Exception as exc:  # noqa: BLE001
            ud[f'bro_{registreret[:4]}'] = f'EXC:{type(exc).__name__}'
    bridge_registry.clear()

    # sidste: whoami og token-claims (formen FORVENTES at være forskellig; kun sammenlignelige felter returneres)
    cl = jarvisx_auth.verify_token(tok)
    ud['token_har_generation'] = 'canonical_generation' in cl
    ud['whoami_gyldig'] = bool(c.get('/api/auth/whoami', headers=h).json().get('valid', True)) if c.get('/api/auth/whoami', headers=h).status_code == 200 else False
    return ud


def test_tilstandsfulde_flows_giver_samme_udfald_for_legacy_owner_og_k_token(miljoe):
    legacy = _flows(miljoe, 'legacy')
    k = _flows(miljoe, 'k')
    forventet_forskel = {'token_har_generation'}              # formen af tokenet ER forskellen; alt andet skal være ens
    forskelle = {n: (legacy.get(n), k.get(n)) for n in set(legacy) | set(k) if legacy.get(n) != k.get(n) and n not in forventet_forskel}
    assert not forskelle, f'identitetsafhængige afvigelser: {forskelle}'
    assert legacy['token_har_generation'] is False and k['token_har_generation'] is True
    # og selve flowene lykkedes (en test hvor ALT fejler ens ville ellers være grøn)
    assert k['opret_session'] == 200 and k['session_ejer_er_k'] is True and k['liste_har_session'] is True
    assert k['pair_create'] == 200 and k['pair_redeem'] == 200 and k['telefon_token_gyldig'] is True
    assert k['registrer_computer'] == 200 and k['computer_token_med_app_id'] is True and k['ingen_k_raekker'] is True and k['nye_enheder'] == 2
    assert k['bro_registreret_L'] == 'registered' and k['bro_registreret_K'] == 'registered'
    assert k['bro_fundet_L_L'] and k['bro_fundet_K_L'] and k['bro_fundet_L_K'] and k['bro_fundet_K_K']


def test_kendt_blokerende_fund_nexus_jit_for_jarvis_doer_naar_piloten_er_taendt(miljoe):
    """DOKUMENTERET, IKKE LØST (plan §10): Jarvis' egne interne Nexus-kald bruger JIT-tokens uden generation. Med piloten TIL udsteder `mint` intet. Testen fastholder
    FAKTUM, så en senere løsning (en eksplicit, auditeret token-klasse) skal opdatere den bevidst — og så fundet ikke kan blive glemt."""
    from core.services import nexus_jit
    miljoe.pilot(False)
    til = nexus_jit.mint('jarvis')
    miljoe.pilot(True)
    fra = nexus_jit.mint('jarvis')
    assert til != '' and fra == ''
