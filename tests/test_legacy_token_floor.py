"""Vedvarende iat-graense for legacy-tokens (plan §7): rollback af piloten genaktiverer ikke tokens graensen har dræbt.

Maaler mod rigtig sqlite og den rigtige app: graensen sat/ikke sat/ugyldig, manglende og ugyldige iat, genstart (ny proces), samtidige
heavninger, rollback af piloten, fornyelse og opaque refresh. Hver afvisning tjekkes paa sin egen aarsag.
"""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import threading
import time

import jwt
import pytest
from fastapi.testclient import TestClient

from core.runtime import db_core, jarvisx_auth
from core.services import legacy_token_floor as lf

EKSTERN = "1246415163603816499"


@pytest.fixture()
def m(isolated_runtime, monkeypatch):
    monkeypatch.setenv('JARVIS_ENABLE_RUNTIME_SERVICES', '0')
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    monkeypatch.setattr(jarvisx_auth, 'auth_required', lambda: True)
    from core.identity import user_db, users
    user = user_db.create_user(email='floor-owner@example.test', name='Ejer', password='synthetic-password', role='owner')  # pragma: allowlist secret
    user_db.set_email_verified(user['user_id'], True)
    db_core.update_user_row(user['user_id'], {'discord_id_enc': user_db._enc(user['user_id'], EKSTERN)}) if hasattr(db_core, 'update_user_row') else None
    users.add_user(discord_id=EKSTERN, name='Ejer', workspace=user['workspace'], role='owner')

    class M:
        K = user['user_id']

        @staticmethod
        def pilot(til):
            db_core.set_runtime_state_value('canonical_token_generation_pilot', bool(til))

        @staticmethod
        def token(iat, *, sub=EKSTERN, gen=None, **over):
            now = int(time.time())
            claims = {'sub': sub, 'role': 'owner', 'iss': jarvisx_auth._ISSUER, 'iat': iat, 'exp': now + 3600, 'jti': 'j' + str(iat)}
            if gen is not None:
                claims['canonical_generation'] = gen
            claims.update(over)
            return jwt.encode({k: v for k, v in claims.items() if v is not None}, jarvisx_auth._read_secret(), algorithm='HS256')

        @staticmethod
        def ok(token):
            try:
                jarvisx_auth.verify_token(token, allow_service_principal=True)
                return None
            except jarvisx_auth.AuthError as exc:
                return str(exc)

    return M


def _gen(m):
    from core.services.canonical_token_authority import active_generation
    return active_generation(m.K)


def test_uden_graense_er_adfaerden_uaendret(m):
    assert lf.read_floor() is None
    assert m.ok(m.token(1000)) is None  # et meget gammelt legacy-token er stadig gyldigt


@pytest.mark.parametrize('pilot', [False, True])
def test_legacy_under_graensen_afvises_med_og_uden_pilot_og_stemplet_overlever(m, pilot):
    now = int(time.time())
    lf.raise_floor(now, reason='t', actor='t')
    m.pilot(pilot)
    gammelt = m.token(now - 100)
    assert m.ok(gammelt) == ('token predates the legacy floor' if not pilot else 'account generation unavailable')
    if pilot:
        stemplet = m.token(now - 100, sub=m.K, gen=_gen(m))
        assert m.ok(stemplet) is None  # samme iat, men stemplet: ikke omfattet


def test_rollback_genaktiverer_ikke_et_gammelt_legacy_token_men_nye_er_gyldige(m):
    now = int(time.time())
    gammelt = m.token(now - 100)
    m.pilot(True)
    lf.raise_floor(now, reason='pilot taendt', actor='t')
    m.pilot(False)  # rollback
    assert m.ok(gammelt) == 'token predates the legacy floor'
    nyt = jarvisx_auth.issue_token(user_id=EKSTERN, role='owner', ttl_days=1)['token']
    assert m.ok(nyt) is None
    assert m.ok(m.token(now)) is None  # iat == graensen er gyldigt (graensen er en NEDRE graense)


@pytest.mark.parametrize('iat', ['abc', None, -5, 0, True, float('nan'), 4_000_000_000])
def test_manglende_og_ugyldige_iat_afvises_naar_graense_er_sat(m, iat):
    lf.raise_floor(int(time.time()) - 10, reason='t', actor='t')
    now = int(time.time())
    claims = {'sub': EKSTERN, 'role': 'owner', 'iss': jarvisx_auth._ISSUER, 'exp': now + 3600, 'jti': 'x'}
    if iat is not None:
        claims['iat'] = iat
    try:
        token = jwt.encode(claims, jarvisx_auth._read_secret(), algorithm='HS256')
    except Exception:
        pytest.skip('PyJWT udsteder ikke dette token — kan heller ikke forekomme')
    assert m.ok(token) is not None  # afvist af PyJWT (manglende/ugyldigt) eller af graensen (fremtid) — aldrig accepteret


@pytest.mark.parametrize('vaerdi', ['"abc"', '0', '-5', 'true', '1.5', 'null', '[1]', '{bad json'])
def test_graense_der_er_sat_men_ugyldig_afviser_legacy_men_ikke_stemplede(m, vaerdi):
    with db_core.connect() as conn:
        conn.execute("INSERT INTO runtime_state_kv (key,value_json,updated_at) VALUES (?,?,?)", (lf.KEY, vaerdi, 'x'))
    db_core.clear_runtime_state_cache()
    with pytest.raises(ValueError):
        lf.read_floor()
    assert m.ok(m.token(int(time.time()))) == 'token floor unavailable'
    m.pilot(True)
    assert m.ok(m.token(int(time.time()), sub=m.K, gen=_gen(m))) is None
    with pytest.raises(ValueError, match='invalid'):
        lf.raise_floor(int(time.time()), reason='t', actor='t')
    lf.lower_floor(None, expected_old='invalid', bekraeft=lf.bekraeftelse('<x>', None), reason='reparation', actor='t')  # den eksplicitte, reviderede vej repararer
    assert lf.read_floor() is None


def test_graensen_er_monoton_og_revideret(m):
    now = int(time.time())
    lf.raise_floor(now - 50, reason='a', actor='x')
    assert lf.raise_floor(now - 50, reason='igen', actor='x')['old'] == now - 50  # idempotent
    with pytest.raises(ValueError, match='only be raised'):
        lf.raise_floor(now - 60, reason='b', actor='x')
    with pytest.raises(ValueError, match='future'):
        lf.raise_floor(now + 3600, reason='b', actor='x')
    for bad in (0, -1, 1.5, True, '5'):
        with pytest.raises(ValueError):
            lf.raise_floor(bad, reason='b', actor='x')
    for reason, actor in (('', 'x'), ('r', ''), ('  ', 'x')):
        with pytest.raises(ValueError, match='required'):
            lf.raise_floor(now, reason=reason, actor=actor)
    assert lf.read_floor() == now - 50
    lf.lower_floor(now - 500, expected_old=now - 50, bekraeft=lf.bekraeftelse(now - 50, now - 500), reason='bevidst saenkning', actor='bjorn')
    assert lf.read_floor() == now - 500
    audit = json.loads(db_core.connect().execute('SELECT value_json FROM runtime_state_kv WHERE key=?', (lf.AUDIT_KEY,)).fetchone()[0])
    assert [(e['action'], e['old'], e['new'], e['actor']) for e in audit] == [
        ('raise', None, now - 50, 'x'), ('raise', now - 50, now - 50, 'x'), ('lower', now - 50, now - 500, 'bjorn')]
    assert all(e['reason'] and e['at'] for e in audit)


def test_graensen_overlever_genstart_ny_proces_ser_den(m):
    now = int(time.time())
    lf.raise_floor(now, reason='t', actor='t')
    kode = ("import sys; from core.runtime import db_core; db_core.DB_PATH=__import__('pathlib').Path(sys.argv[1]); "
            "from core.services import legacy_token_floor as lf; print(lf.read_floor())")
    ud = subprocess.run([sys.executable, '-c', kode, str(db_core.DB_PATH)], capture_output=True, text=True, timeout=60,
                        cwd=str(__import__('pathlib').Path(__file__).resolve().parents[1]))
    assert ud.returncode == 0, ud.stderr
    assert ud.stdout.strip().splitlines()[-1] == str(now)


def test_samtidige_haevninger_giver_hoejeste_vaerdi_og_en_gyldig_revisionskaede(m):
    now = int(time.time())
    vaerdier = [now - 200 + i for i in range(40)]
    fejl: list[Exception] = []

    def go(v):
        try:
            lf.raise_floor(v, reason='samtidig', actor=f't{v}')
        except ValueError:
            pass  # at blive overhalet er et lovligt udfald
        except Exception as exc:  # noqa: BLE001
            fejl.append(exc)

    traade = [threading.Thread(target=go, args=(v,)) for v in reversed(vaerdier)]
    [t.start() for t in traade]
    [t.join() for t in traade]
    assert not fejl, fejl
    assert lf.read_floor() == max(vaerdier)
    raa = db_core.connect().execute('SELECT value_json FROM runtime_state_kv WHERE key=?', (lf.AUDIT_KEY,)).fetchone()[0]
    kaede = json.loads(raa)
    assert kaede and all((e['old'] or 0) <= e['new'] for e in kaede)
    assert all(a['new'] == b['old'] for a, b in zip(kaede, kaede[1:], strict=False))  # ingen tabt opdatering
    assert kaede[-1]['new'] == max(vaerdier)


def test_serviceprincipal_token_er_undtaget_graensen(m):
    from core.services import nexus_jit
    lf.raise_floor(int(time.time()), reason='t', actor='t')
    assert m.ok(nexus_jit.mint('jarvis')) is None


def test_fornyelse_kan_ikke_genoplive_et_token_under_graensen(m):
    from core.runtime.token_renewal import renew
    now = int(time.time())
    gammelt = m.token(now - 1000, exp=now - 10)  # udloebet, i naadevinduet
    assert renew(gammelt)['ok'] is True  # baseline: uden graense fornyes et udloebet token i naadevinduet
    lf.raise_floor(now, reason='t', actor='t')
    afvist = renew(gammelt)
    assert afvist == {'ok': False, 'reason': 'token predates the legacy floor'}


def test_opaque_refresh_kan_ikke_omgaa_graensen(m):
    from core.runtime import refresh_tokens as rt
    ny_foer = rt.issue_refresh_token(EKSTERN)
    now = int(time.time())
    # En post uden issued_at (fra foer feltet fandtes) og en post med et issued_at under graensen:
    uden = rt.issue_refresh_token(EKSTERN)
    h = rt._hash(uden)
    get, set_ = rt._kv()
    rec = json.loads(get(rt._DB_PREFIX + h, ''))
    rec.pop('issued_at')
    set_(rt._DB_PREFIX + h, json.dumps(rec))
    assert rt.verify_refresh_token(uden) == EKSTERN  # ingen graense endnu
    time.sleep(1.1)
    lf.raise_floor(int(time.time()), reason='t', actor='t')
    assert rt.verify_refresh_token(ny_foer) is None
    assert rt.verify_refresh_token(uden) is None
    assert rt.rotate_refresh_token(ny_foer) == {'ok': False, 'reason': 'invalid_or_expired'}
    efter = rt.issue_refresh_token(EKSTERN)
    assert rt.verify_refresh_token(efter) == EKSTERN
    r = rt.rotate_refresh_token(efter)
    assert r['ok'] is True and m.ok(r['access_token']) is None


def test_http_et_gammelt_legacy_token_faar_401_med_aarsag_et_nyt_virker(m):
    from apps.api.jarvis_api.app import app
    now = int(time.time())
    gammelt = m.token(now - 100)
    nyt = m.token(now)
    lf.raise_floor(now, reason='t', actor='t')
    with TestClient(app, raise_server_exceptions=False) as c:
        r_gammelt = c.get('/chat/sessions', headers={'Authorization': 'Bearer ' + gammelt})
        r_nyt = c.get('/chat/sessions', headers={'Authorization': 'Bearer ' + nyt})
    assert r_gammelt.status_code == 401 and r_gammelt.json()['error'] == 'token predates the legacy floor'
    assert r_nyt.status_code == 200, r_nyt.text


def test_floor_read_error_returns_503_and_does_not_invalidate_login(m, monkeypatch):
    """An unreadable authority must block access without claiming the token was rejected."""
    from apps.api.jarvis_api.app import app
    token = m.token(int(time.time()))
    m.pilot(False)
    headers = {'Authorization': 'Bearer ' + token}
    client = TestClient(app, raise_server_exceptions=False)
    assert client.get('/api/whoami', headers=headers).status_code == 200

    def unreadable():
        raise sqlite3.OperationalError('synthetic floor read error')

    with monkeypatch.context() as patch:
        patch.setattr(lf, '_connect', unreadable)
        response = client.get('/api/whoami', headers=headers)
        protected = client.get('/chat/sessions', headers=headers)
        renewal = client.post('/api/auth/renew', headers=headers)
        self_check = client.get('/api/auth/whoami-token', headers=headers)
    assert response.status_code == 503
    assert response.json()['error'] == 'token floor unavailable'
    assert protected.status_code == 503
    assert renewal.status_code == 503
    assert self_check.status_code == 503
    assert client.get('/api/whoami', headers=headers).status_code == 200


def test_lower_floor_er_beskyttet_mod_utilsigtet_saenkning(m):
    now = int(time.time())
    lf.raise_floor(now - 10, reason='t', actor='t')
    ok_tekst = lf.bekraeftelse(now - 10, now - 100)
    with pytest.raises(TypeError):
        lf.lower_floor(now - 100, reason='r', actor='a')  # uden forudsaetning og bekraeftelse
    with pytest.raises(ValueError, match='expected_old'):
        lf.lower_floor(now - 100, expected_old=now - 11, bekraeft=ok_tekst, reason='r', actor='a')  # forkert/forældet forudsaetning
    with pytest.raises(ValueError, match='confirmation'):
        lf.lower_floor(now - 100, expected_old=now - 10, bekraeft='ja', reason='r', actor='a')
    with pytest.raises(ValueError, match='expected_old'):
        lf.lower_floor(now - 100, expected_old=None, bekraeft=ok_tekst, reason='r', actor='a')
    assert lf.read_floor() == now - 10  # intet af forsoegene aendrede noget
    lf.lower_floor(now - 100, expected_old=now - 10, bekraeft=ok_tekst, reason='r', actor='a')
    with pytest.raises(ValueError, match='expected_old'):  # samme forudsaetning kan ikke bruges to gange (compare-and-set)
        lf.lower_floor(now - 100, expected_old=now - 10, bekraeft=ok_tekst, reason='r', actor='a')
    assert lf.read_floor() == now - 100


def test_cli_plan_aendrer_intet_og_lower_kraever_bekraeftelse(m, capsys):
    from scripts import legacy_floor as cli
    now = int(time.time())
    lf.raise_floor(now - 10, reason='t', actor='t')
    assert cli.main(['plan', '--to', str(now - 200)]) == 0
    tekst = capsys.readouterr().out.split('bekraeft med: ')[1].strip()
    assert lf.read_floor() == now - 10
    assert cli.main(['lower', '--to', str(now - 200), '--expect', str(now - 10), '--confirm', 'x', '--reason', 'r', '--actor', 'a']) == 2
    assert lf.read_floor() == now - 10
    assert cli.main(['lower', '--to', str(now - 200), '--expect', str(now - 10), '--confirm', tekst, '--reason', 'r', '--actor', 'a']) == 0
    assert lf.read_floor() == now - 200


def test_kun_cli_og_tests_kalder_lower_floor():
    import ast
    from pathlib import Path
    rod = Path(__file__).resolve().parents[1]
    kaldere = set()
    for f in list((rod / 'apps').rglob('*.py')) + list((rod / 'core').rglob('*.py')) + list((rod / 'scripts').rglob('*.py')):
        if '__pycache__' in f.parts:
            continue
        for n in ast.walk(ast.parse(f.read_text(encoding='utf-8'))):
            if isinstance(n, ast.Call) and getattr(n.func, 'attr', getattr(n.func, 'id', '')) == 'lower_floor':
                kaldere.add(str(f.relative_to(rod)))
    assert kaldere == {'scripts/legacy_floor.py'}
