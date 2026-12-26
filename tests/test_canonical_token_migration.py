"""Reader-first token generation pilot; never treats legacy subjects as deleted."""
import hashlib
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_canonical_login_pilot_token_survives_flag_rollback_but_not_row_deletion(isolated_runtime):
    from apps.api.jarvis_api.routes.auth import router
    from core.identity import user_db
    from core.runtime import jarvisx_auth, token_renewal
    from core.runtime.db import set_runtime_state_value
    from core.runtime.db_core import connect
    user = user_db.create_user(email='versioned-login@example.test', name='A', password='pw')
    uid = user['user_id']
    user_db.set_email_verified(uid, True)
    set_runtime_state_value('canonical_token_generation_pilot', True)
    app = FastAPI()
    app.include_router(router)
    response = TestClient(app).post('/api/auth/login', json={'email':'versioned-login@example.test', 'password':'pw'})
    assert response.status_code == 200
    token = response.json()['token']
    claims = jarvisx_auth.verify_token(token)
    assert isinstance(claims.get('canonical_generation'), int)
    set_runtime_state_value('canonical_token_generation_pilot', False)
    assert jarvisx_auth.verify_token(token)['sub'] == uid
    renewed = token_renewal.renew(token)
    assert renewed['ok'] is True
    assert jarvisx_auth.verify_token(renewed['token'])['canonical_generation'] == claims['canonical_generation']
    with connect() as conn:
        conn.execute('DELETE FROM users WHERE user_id=?', (uid,))
    with pytest.raises(jarvisx_auth.AuthError):
        jarvisx_auth.verify_token(token)
    assert token_renewal.renew(token)['ok'] is False
    with pytest.raises(jarvisx_auth.AuthError):
        jarvisx_auth.verify_token(renewed['token'])


def test_old_reader_ignores_generation_and_mixed_version_remains_unsafe(isolated_runtime, tmp_path):
    import importlib.util
    import subprocess
    from core.identity import user_db
    from core.runtime import jarvisx_auth
    from core.runtime.db_core import connect
    user = user_db.create_user(email='old-reader@example.test', name='A', password='pw')
    uid = user['user_id']
    with connect() as conn:
        generation = conn.execute('SELECT id FROM users WHERE user_id=?', (uid,)).fetchone()[0]
    token = jarvisx_auth.issue_token(user_id=uid, role='member', canonical_generation=generation)['token']
    with connect() as conn:
        conn.execute('DELETE FROM users WHERE user_id=?', (uid,))
    with pytest.raises(jarvisx_auth.AuthError):
        jarvisx_auth.verify_token(token)
    # En FAST, verificeret historisk «old reader»: forælderen til c0efdb051, den første commit der kender `canonical_generation`. Tidligere hentede
    # testen `HEAD:` og målte dermed den nuværende kode mod sig selv (25/12-2026: den fejlede så snart HEAD blev den nye læser).
    gammel_commit = 'ebbdec8b4e851391e438ee60f3e8c6a166a05961'  # pragma: allowlist secret
    gammel_sha256 = '77fd6a40d528ee3e'  # pragma: allowlist secret
    repo = Path(__file__).resolve().parents[1]
    old = subprocess.run(['git', '-C', str(repo), 'show', f'{gammel_commit}:core/runtime/jarvisx_auth.py'], capture_output=True)
    if old.returncode != 0:
        pytest.skip(f'den historiske commit {gammel_commit[:9]} findes ikke i dette klon (grunt historik)')
    assert hashlib.sha256(old.stdout).hexdigest().startswith(gammel_sha256), 'den historiske læser er ikke den verificerede'
    assert b'canonical_generation' not in old.stdout, 'en «old reader» må ikke kende generation'
    path = tmp_path / 'old_jarvisx_auth.py'
    path.write_bytes(old.stdout)
    spec = importlib.util.spec_from_file_location('old_jarvisx_auth', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module._read_secret = jarvisx_auth._read_secret
    assert module.verify_token(token)['sub'] == uid


def test_generation_change_and_untrusted_extra_claims_cannot_rebind_token(isolated_runtime):
    from core.identity import user_db
    from core.runtime import jarvisx_auth, token_renewal
    from core.runtime.db_core import connect
    user = user_db.create_user(email='versioned-reuse@example.test', name='A', password='pw')
    uid = user['user_id']
    with connect() as conn:
        generation = conn.execute('SELECT id FROM users WHERE user_id=?', (uid,)).fetchone()[0]
    token = jarvisx_auth.issue_token(user_id=uid, role='member', canonical_generation=generation,
                                     extra_claims={'canonical_generation': generation + 10})['token']
    assert jarvisx_auth.verify_token(token)['canonical_generation'] == generation
    with connect() as conn:
        conn.execute('UPDATE users SET id=id+1000000 WHERE user_id=?', (uid,))
    with pytest.raises(jarvisx_auth.AuthError):
        jarvisx_auth.verify_token(token)
    assert token_renewal.renew(token)['ok'] is False
    with pytest.raises(ValueError):
        jarvisx_auth.issue_token(user_id=uid, role='member', canonical_generation=generation)


def test_canonical_login_middleware_rejects_physically_deleted_user_without_job(isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes.auth import router
    from core.identity import user_db
    from core.runtime import jarvisx_auth
    from core.runtime.db import set_runtime_state_value
    from core.runtime.db_core import connect
    user = user_db.create_user(email='http-versioned@example.test', name='A', password='pw')
    uid = user['user_id']
    user_db.set_email_verified(uid, True)
    set_runtime_state_value('canonical_token_generation_pilot', True)
    monkeypatch.setattr(jarvisx_auth, 'auth_required', lambda: True)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(router)
    @app.get('/private-check')
    def private_check():
        return {'ok': True}
    client = TestClient(app)
    login = client.post('/api/auth/login', json={'email':'http-versioned@example.test', 'password':'pw'})
    assert login.status_code == 200
    headers = {'Authorization': 'Bearer ' + login.json()['token']}
    assert client.get('/private-check', headers=headers).status_code == 200
    with connect() as conn:
        conn.execute('DELETE FROM users WHERE user_id=?', (uid,))
    assert client.get('/private-check', headers=headers).status_code == 401


def test_scoped_login_does_not_downgrade_if_account_disappears_after_password(isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.routes.auth import router
    from core.identity import user_db
    from core.runtime.db import set_runtime_state_value
    from core.runtime.db_core import connect
    user = user_db.create_user(email='login-race@example.test', name='A', password='pw')
    user_db.set_email_verified(user['user_id'], True)
    set_runtime_state_value('canonical_token_generation_pilot', True)
    original = user_db.verify_login
    def delete_after_password(email, password, **kwargs):
        result = original(email, password, **kwargs)
        with connect() as conn:
            conn.execute('DELETE FROM users WHERE user_id=?', (user['user_id'],))
        return result
    monkeypatch.setattr(user_db, 'verify_login', delete_after_password)
    app = FastAPI()
    app.include_router(router)
    response = TestClient(app).post('/api/auth/login', json={'email':'login-race@example.test', 'password':'pw'})
    assert response.status_code == 401 and 'token' not in response.json()


def test_scoped_login_rejects_flag_downgrade_during_password_check(isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.routes.auth import router
    from core.identity import user_db
    from core.runtime.db import set_runtime_state_value
    user = user_db.create_user(email='flag-race@example.test', name='A', password='pw')
    user_db.set_email_verified(user['user_id'], True)
    set_runtime_state_value('canonical_token_generation_pilot', True)
    original = user_db.verify_login
    def flag_off_after_password(email, password, **kwargs):
        result = original(email, password, **kwargs)
        set_runtime_state_value('canonical_token_generation_pilot', False)
        return result
    monkeypatch.setattr(user_db, 'verify_login', flag_off_after_password)
    app = FastAPI()
    app.include_router(router)
    response = TestClient(app).post('/api/auth/login', json={'email':'flag-race@example.test', 'password':'pw'})
    assert response.status_code == 503 and 'token' not in response.json()


def test_legacy_login_rejects_flag_upgrade_during_password_check(isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.routes.auth import router
    from core.identity import user_db
    from core.runtime.db import set_runtime_state_value
    user = user_db.create_user(email='flag-upgrade@example.test', name='A', password='pw')
    user_db.set_email_verified(user['user_id'], True)
    set_runtime_state_value('canonical_token_generation_pilot', False)
    original = user_db.verify_login
    def flag_on_after_password(email, password, **kwargs):
        result = original(email, password, **kwargs)
        set_runtime_state_value('canonical_token_generation_pilot', True)
        return result
    monkeypatch.setattr(user_db, 'verify_login', flag_on_after_password)
    app = FastAPI()
    app.include_router(router)
    response = TestClient(app).post('/api/auth/login', json={'email':'flag-upgrade@example.test', 'password':'pw'})
    assert response.status_code == 503 and 'token' not in response.json()


def test_device_reissue_does_not_strip_canonical_generation(isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes import auth, auth_enheder
    from core.identity import user_db
    from core.runtime import jarvisx_auth
    from core.runtime.db import set_runtime_state_value
    user = user_db.create_user(email='versioned-device@example.test', name='A', password='pw')
    user_db.set_email_verified(user['user_id'], True)
    set_runtime_state_value('canonical_token_generation_pilot', True)
    monkeypatch.setattr(jarvisx_auth, 'auth_required', lambda: True)
    monkeypatch.setattr(auth_enheder, '_totp', lambda uid, code: None)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(auth.router)
    app.include_router(auth_enheder.router)
    client = TestClient(app)
    login = client.post('/api/auth/login', json={'email':'versioned-device@example.test', 'password':'pw'})
    assert login.status_code == 200
    bearer = login.json()['token']
    original_generation = jarvisx_auth.verify_token(bearer)['canonical_generation']
    result = client.post('/api/auth/enheder/denne-computer', headers={'Authorization': 'Bearer '+bearer},
                         json={'app_id': 'desk-fixture', 'totp':'fixture'})
    assert result.status_code == 200
    reissued = result.json()['token']
    assert jarvisx_auth.verify_token(reissued).get('canonical_generation') == original_generation


def test_pairing_keeps_generation_from_real_authenticated_request(isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes.auth import router
    from core.identity import user_db
    from core.runtime import jarvisx_auth
    from core.runtime.db import set_runtime_state_value
    from core.runtime.db_core import connect
    from core.services import device_pairing
    user = user_db.create_user(email='versioned-pairing@example.test', name='A', password='pw')
    user_db.set_email_verified(user['user_id'], True)
    set_runtime_state_value('canonical_token_generation_pilot', True)
    monkeypatch.setattr(jarvisx_auth, 'auth_required', lambda: True)
    monkeypatch.setattr(device_pairing, 'kraev_totp', lambda uid, code: None)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(router)
    client = TestClient(app)
    login = client.post('/api/auth/login', json={'email':'versioned-pairing@example.test', 'password':'pw'})
    assert login.status_code == 200
    bearer = login.json()['token']
    generation = jarvisx_auth.verify_token(bearer)['canonical_generation']
    pair = client.post('/api/auth/pair/create', headers={'Authorization': 'Bearer '+bearer}, json={'totp':'fixture'})
    assert pair.status_code == 200
    mobile = client.post('/api/auth/pair/redeem', json={'code':pair.json()['code'], 'navn':'fixture'})
    assert mobile.status_code == 200
    phone_token = mobile.json()['token']
    assert jarvisx_auth.verify_token(phone_token).get('canonical_generation') == generation
    with connect() as conn:
        conn.execute('DELETE FROM users WHERE user_id=?', (user['user_id'],))
    with pytest.raises(jarvisx_auth.AuthError):
        jarvisx_auth.verify_token(phone_token)


def test_pairing_code_cannot_create_phone_after_session_owner_deleted(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.runtime import db_devices
    from core.runtime.db_core import connect
    from core.services import device_pairing
    user = user_db.create_user(email='pair-delete@example.test', name='A', password='pw')
    uid = user['user_id']
    with connect() as conn:
        generation = conn.execute('SELECT id FROM users WHERE user_id=?', (uid,)).fetchone()[0]
    pairing = device_pairing.create_pairing(uid, 'member', canonical_generation=generation)
    assert pairing['status'] == 'ok'
    with connect() as conn:
        conn.execute('DELETE FROM users WHERE user_id=?', (uid,))
    assert device_pairing.redeem(pairing['code']) is None
    assert db_devices.liste(uid) == []


def test_self_issue_preserves_generation_from_authenticated_owner(isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes import auth, jarvisx_authtokens
    from core.identity import user_db, users
    from core.runtime import jarvisx_auth
    from core.runtime.db import set_runtime_state_value
    user = user_db.create_user(email='versioned-owner@example.test', name='A', password='pw', role='owner')
    users.add_user(discord_id=user['user_id'], name='A', role='owner', workspace=user['workspace'])
    user_db.set_email_verified(user['user_id'], True)
    set_runtime_state_value('canonical_token_generation_pilot', True)
    monkeypatch.setattr(jarvisx_auth, 'auth_required', lambda: True)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(auth.router)
    app.include_router(jarvisx_authtokens.router)
    client = TestClient(app)
    login = client.post('/api/auth/login', json={'email':'versioned-owner@example.test', 'password':'pw'})
    bearer = login.json()['token']
    generation = jarvisx_auth.verify_token(bearer)['canonical_generation']
    result = client.post('/api/auth/issue', headers={'Authorization':'Bearer '+bearer},
                         json={'user_id':user['user_id'], 'role':'owner'})
    assert result.status_code == 200
    assert jarvisx_auth.verify_token(result.json()['token']).get('canonical_generation') == generation


def test_owner_issue_to_another_canonical_account_carries_target_generation(isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes import auth, jarvisx_authtokens
    from core.identity import user_db, users
    from core.runtime import jarvisx_auth
    from core.runtime.db import set_runtime_state_value
    from core.runtime.db_core import connect
    owner = user_db.create_user(email='cross-owner@example.test', name='A', password='pw', role='owner')
    users.add_user(discord_id=owner['user_id'], name='A', role='owner', workspace=owner['workspace'])
    target = user_db.create_user(email='cross-target@example.test', name='B', password='pw')
    user_db.set_email_verified(owner['user_id'], True)
    set_runtime_state_value('canonical_token_generation_pilot', True)
    monkeypatch.setattr(jarvisx_auth, 'auth_required', lambda: True)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(auth.router)
    app.include_router(jarvisx_authtokens.router)
    client = TestClient(app)
    login = client.post('/api/auth/login', json={'email':'cross-owner@example.test', 'password':'pw'})
    headers = {'Authorization': 'Bearer '+login.json()['token']}
    result = client.post('/api/auth/issue', headers=headers, json={'user_id':target['user_id'], 'role':'member'})
    assert result.status_code == 200
    issued = result.json()['token']
    with connect() as conn:
        target_generation = conn.execute('SELECT id FROM users WHERE user_id=?', (target['user_id'],)).fetchone()[0]
    assert jarvisx_auth.verify_token(issued).get('canonical_generation') == target_generation
    unknown = client.post('/api/auth/issue', headers=headers, json={'user_id':'unknown-subject', 'role':'member'})
    assert unknown.status_code in (400, 403)
    with connect() as conn:
        conn.execute('DELETE FROM users WHERE user_id=?', (target['user_id'],))
    with pytest.raises(jarvisx_auth.AuthError):
        jarvisx_auth.verify_token(issued)


def test_opaque_refresh_preserves_generation_across_flag_off_and_rejects_reuse(isolated_runtime):
    from core.identity import user_db
    from core.runtime import jarvisx_auth, refresh_tokens
    from core.runtime.db import set_runtime_state_value
    from core.runtime.db_core import connect
    user = user_db.create_user(email='refresh-generation@example.test', name='A', password='pw')
    uid = user['user_id']
    set_runtime_state_value('canonical_token_generation_pilot', True)
    refresh = refresh_tokens.issue_refresh_token(uid)
    set_runtime_state_value('canonical_token_generation_pilot', False)
    rotated = refresh_tokens.rotate_refresh_token(refresh)
    assert rotated['ok'] is True
    with connect() as conn:
        generation = conn.execute('SELECT id FROM users WHERE user_id=?', (uid,)).fetchone()[0]
    assert jarvisx_auth.verify_token(rotated['access_token']).get('canonical_generation') == generation
    with connect() as conn:
        conn.execute('UPDATE users SET id=id+1000000 WHERE user_id=?', (uid,))
    assert refresh_tokens.verify_refresh_token(rotated['refresh_token']) is None
    assert refresh_tokens.rotate_refresh_token(rotated['refresh_token'])['ok'] is False


def test_legacy_opaque_refresh_is_refused_when_writer_pilot_is_on(isolated_runtime):
    from core.identity import user_db
    from core.runtime import refresh_tokens
    from core.runtime.db import set_runtime_state_value
    uid = user_db.create_user(email='refresh-legacy@example.test', name='A', password='pw')['user_id']
    set_runtime_state_value('canonical_token_generation_pilot', False)
    refresh = refresh_tokens.issue_refresh_token(uid)
    set_runtime_state_value('canonical_token_generation_pilot', True)
    assert refresh_tokens.verify_refresh_token(refresh) is None
    assert refresh_tokens.rotate_refresh_token(refresh)['ok'] is False
    set_runtime_state_value('canonical_token_generation_pilot', False)
    assert refresh_tokens.verify_refresh_token(refresh) == uid


def test_legacy_bearer_renewal_fails_closed_when_pilot_is_enabled(isolated_runtime):
    from core.identity import user_db
    from core.runtime import jarvisx_auth, token_renewal
    from core.runtime.db import set_runtime_state_value
    uid = user_db.create_user(email='renew-legacy@example.test', name='A', password='pw')['user_id']
    set_runtime_state_value('canonical_token_generation_pilot', False)
    bearer = jarvisx_auth.issue_token(user_id=uid, role='member')['token']
    set_runtime_state_value('canonical_token_generation_pilot', True)
    assert token_renewal.renew(bearer)['ok'] is False
    set_runtime_state_value('canonical_token_generation_pilot', False)
    assert token_renewal.renew(bearer)['ok'] is True


def test_pilot_centrally_refuses_unstamped_new_bearer_for_unknown_issuer(isolated_runtime):
    from core.identity import user_db
    from core.runtime import jarvisx_auth
    from core.runtime.db import set_runtime_state_value
    uid = user_db.create_user(email='unscoped-issuer@example.test', name='A', password='pw')['user_id']
    set_runtime_state_value('canonical_token_generation_pilot', True)
    with pytest.raises(ValueError):
        jarvisx_auth.issue_token(user_id=uid, role='member')
    set_runtime_state_value('canonical_token_generation_pilot', False)
    assert jarvisx_auth.verify_token(jarvisx_auth.issue_token(user_id=uid, role='member')['token'])['sub'] == uid


def test_pilot_rejects_unstamped_historical_bearer_in_real_middleware(isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from core.identity import user_db
    from core.runtime import jarvisx_auth
    from core.runtime.db import set_runtime_state_value
    from core.runtime.db_core import connect
    user = user_db.create_user(email='unversioned-http@example.test', name='A', password='pw')
    uid = user['user_id']
    set_runtime_state_value('canonical_token_generation_pilot', False)
    token = jarvisx_auth.issue_token(user_id=uid, role='member')['token']
    monkeypatch.setattr(jarvisx_auth, 'auth_required', lambda: True)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    @app.get('/private-check')
    def private_check():
        return {'ok': True}
    client = TestClient(app)
    headers = {'Authorization': 'Bearer '+token}
    assert client.get('/private-check', headers=headers).status_code == 200
    with connect() as conn:
        conn.execute('DELETE FROM users WHERE user_id=?', (uid,))
    set_runtime_state_value('canonical_token_generation_pilot', True)
    assert client.get('/private-check', headers=headers).status_code == 401
    set_runtime_state_value('canonical_token_generation_pilot', False)
    assert client.get('/private-check', headers=headers).status_code == 200


def test_api_key_for_canonical_user_carries_generation_when_pilot_on(isolated_runtime):
    from core.identity import user_db
    from core.runtime import jarvisx_auth
    from core.runtime.db import set_runtime_state_value
    from core.runtime.db_core import connect
    user = user_db.create_user(email='versioned-apikey@example.test', name='A', password='pw', role='owner')
    uid = user['user_id']
    set_runtime_state_value('canonical_token_generation_pilot', True)
    token = user_db.create_api_key(uid)
    assert token
    with connect() as conn:
        generation = conn.execute('SELECT id FROM users WHERE user_id=?', (uid,)).fetchone()[0]
    assert jarvisx_auth.verify_token(token)['canonical_generation'] == generation
    with connect() as conn:
        conn.execute('DELETE FROM users WHERE user_id=?', (uid,))
    with pytest.raises(jarvisx_auth.AuthError):
        jarvisx_auth.verify_token(token)


def test_unscoped_google_login_fails_visibly_with_pilot_on(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.runtime.db import set_runtime_state_value
    from core.services import google_login
    set_runtime_state_value('canonical_token_generation_pilot', True)
    monkeypatch.setattr(user_db, 'find_user_by_google_email', lambda email: {'user_id':'legacy-google', 'role':'member'})
    nonce, state = google_login.begin_login()
    message = google_login.complete(state, 'test@example.test')
    assert message and google_login.take_result(nonce)['status'] == 'error'


def test_voice_ticket_keeps_verified_owner_generation(isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes import auth, voice_live
    from core.identity import user_db
    from core.runtime import jarvisx_auth
    from core.runtime.db import set_runtime_state_value
    user = user_db.create_user(email='versioned-voice@example.test', name='A', password='pw', role='owner')
    user_db.set_email_verified(user['user_id'], True)
    set_runtime_state_value('canonical_token_generation_pilot', True)
    monkeypatch.setattr(jarvisx_auth, 'auth_required', lambda: True)
    monkeypatch.setattr(voice_live, '_livekit_noegler', lambda: ('key', 'secret'))
    monkeypatch.setattr(voice_live, 'livekit_billet', lambda *args, **kwargs: 'fixture')
    sent = []
    monkeypatch.setattr(voice_live, '_send_agent', lambda key, secret, room, metadata: sent.append(metadata))
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(auth.router)
    app.include_router(voice_live.router)
    client = TestClient(app)
    login = client.post('/api/auth/login', json={'email':'versioned-voice@example.test', 'password':'pw'})
    bearer = login.json()['token']
    generation = jarvisx_auth.verify_token(bearer)['canonical_generation']
    response = client.post('/voice/samtale', headers={'Authorization':'Bearer '+bearer}, json={})
    assert response.status_code == 200 and len(sent) == 1
    assert jarvisx_auth.verify_token(sent[0]['jarvis_token'])['canonical_generation'] == generation


def test_unscoped_nexus_jit_fails_visibly_with_pilot_on(isolated_runtime, monkeypatch):
    from core.runtime.db import set_runtime_state_value
    from core.services import nexus_collaboration, nexus_jit
    set_runtime_state_value('canonical_token_generation_pilot', True)
    nexus_jit._cache.clear()
    monkeypatch.setattr(nexus_collaboration, 'er_ekstern_principal', lambda uid: False)
    monkeypatch.setattr(nexus_collaboration, 'resolve_principal', lambda uid: {'id': uid})
    assert nexus_jit.mint('legacy-jit') == ''


def test_opaque_refresh_http_rotation_preserves_target_generation(isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes.jarvisx_authtokens import router
    from core.identity import user_db
    from core.runtime import jarvisx_auth, refresh_tokens
    from core.runtime.db import set_runtime_state_value
    from core.runtime.db_core import connect
    uid = user_db.create_user(email='refresh-http@example.test', name='A', password='pw')['user_id']
    set_runtime_state_value('canonical_token_generation_pilot', True)
    refresh = refresh_tokens.issue_refresh_token(uid)
    monkeypatch.setattr(jarvisx_auth, 'auth_required', lambda: True)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(router)
    client = TestClient(app)
    response = client.post('/api/auth/refresh', json={'refresh_token': refresh})
    assert response.status_code == 200
    payload = response.json()
    with connect() as conn:
        generation = conn.execute('SELECT id FROM users WHERE user_id=?', (uid,)).fetchone()[0]
    assert jarvisx_auth.verify_token(payload['access_token'])['canonical_generation'] == generation
    with connect() as conn:
        conn.execute('DELETE FROM users WHERE user_id=?', (uid,))
    assert client.post('/api/auth/refresh', json={'refresh_token':payload['refresh_token']}).status_code == 401


def test_google_callback_can_issue_only_for_database_bound_canonical_identity(isolated_runtime):
    from core.identity import user_db
    from core.runtime import jarvisx_auth
    from core.runtime.db import set_runtime_state_value
    from core.runtime.db_core import connect
    from core.services import google_login
    user = user_db.create_user(email='google-owner@example.test', name='A', password='pw')
    uid = user['user_id']
    assert user_db.set_google_email(uid, 'google@example.test', role='member')
    set_runtime_state_value('canonical_token_generation_pilot', True)
    nonce, state = google_login.begin_login()
    assert 'Logget ind' in google_login.complete(state, 'google@example.test')
    result = google_login.take_result(nonce)
    assert result['status'] == 'ok'
    with connect() as conn:
        generation = conn.execute('SELECT id FROM users WHERE user_id=?', (uid,)).fetchone()[0]
    assert jarvisx_auth.verify_token(result['token'])['canonical_generation'] == generation
    with connect() as conn:
        conn.execute('DELETE FROM users WHERE user_id=?', (uid,))
    with pytest.raises(jarvisx_auth.AuthError):
        jarvisx_auth.verify_token(result['token'])


def test_google_result_reports_same_restricted_role_as_issued_token(isolated_runtime):
    from core.identity import user_db
    from core.runtime import jarvisx_auth
    from core.runtime.db import set_runtime_state_value
    from core.services import google_login
    uid = user_db.create_user(email='rolecheck@example.test', name='A', password='pw')['user_id']
    assert user_db.set_google_email(uid, 'rolecheck-google@example.test', role='owner')
    set_runtime_state_value('canonical_token_generation_pilot', True)
    nonce, state = google_login.begin_login()
    google_login.complete(state, 'rolecheck-google@example.test')
    result = google_login.take_result(nonce)
    assert result['status'] == 'ok'
    assert result['role'] == jarvisx_auth.verify_token(result['token'])['role'] == 'member'


def test_google_callback_rejects_reassignment_during_binding(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.runtime.db import set_runtime_state_value
    from core.services import canonical_token_authority, google_login
    uid = user_db.create_user(email='binding-a@example.test', name='A', password='pw')['user_id']
    other = user_db.create_user(email='binding-b@example.test', name='B', password='pw')['user_id']
    address = 'binding-google@example.test'
    assert user_db.set_google_email(uid, address, role='member')
    set_runtime_state_value('canonical_token_generation_pilot', True)
    original = canonical_token_authority.google_binding
    calls = []
    def move_after_first(email, expected):
        value = original(email, expected)
        calls.append(value)
        if len(calls) == 1:
            assert user_db.set_google_email(other, address, role='member')
        return value
    monkeypatch.setattr(canonical_token_authority, 'google_binding', move_after_first)
    nonce, state = google_login.begin_login()
    google_login.complete(state, address)
    result = google_login.take_result(nonce)
    assert result['status'] == 'error' and result['error'] == 'login_unavailable'
    assert 'token' not in result


def test_login_med_pilot_slukket_udsteder_aldrig_canonical_generation_for_en_almindelig_testbruger(isolated_runtime):
    """25/12-2026: ACK-pilotens render-kvitteringer kræver `canonical_generation`. Den eksisterende autoritative login-vej giver den KUN når
    `canonical_token_generation_pilot` er tændt — en almindelig bruger kan derfor ikke få en gyldig ACK-token mens piloten er slukket."""
    from apps.api.jarvis_api.routes.auth import router
    from core.identity import user_db
    from core.runtime import jarvisx_auth
    from core.runtime.db import set_runtime_state_value
    user = user_db.create_user(email='ack-testbruger@example.test', name='A', password='pw')
    user_db.set_email_verified(user['user_id'], True)
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    body = {'email': 'ack-testbruger@example.test', 'password': 'pw'}  # pragma: allowlist secret
    set_runtime_state_value('canonical_token_generation_pilot', False)
    off = client.post('/api/auth/login', json=body)
    assert off.status_code == 200
    assert 'canonical_generation' not in jarvisx_auth.verify_token(off.json()['token'])
    set_runtime_state_value('canonical_token_generation_pilot', True)
    on = client.post('/api/auth/login', json=body)
    assert on.status_code == 200
    assert isinstance(jarvisx_auth.verify_token(on.json()['token']).get('canonical_generation'), int)
