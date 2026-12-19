"""Tests for mobil auto-updater routes (/mobile/latest + /mobile/download)."""
from __future__ import annotations

import json

from fastapi import FastAPI
from fastapi.testclient import TestClient

import apps.api.jarvis_api.routes.mobile_update as mod


def _client(monkeypatch, tmp_path) -> TestClient:
    monkeypatch.setenv("JARVIS_HOME", str(tmp_path))
    # auth: lad enhver kalder være en gyldig bruger
    monkeypatch.setattr(mod, "_current_user", lambda: "1246415163603816499")
    app = FastAPI()
    app.include_router(mod.router)
    return TestClient(app)


def test_latest_empty_when_no_manifest(monkeypatch, tmp_path) -> None:
    c = _client(monkeypatch, tmp_path)
    r = c.get("/mobile/latest")
    assert r.status_code == 200
    assert r.json() == {}


def test_latest_returns_manifest(monkeypatch, tmp_path) -> None:
    mobile = tmp_path / "mobile"
    mobile.mkdir(parents=True)
    (mobile / "latest.json").write_text(
        json.dumps(
            {
                "version": "0.1.29",
                "version_code": 30,
                "notes": "Test-noter",
                "filename": "jarvis-mobile-30.apk",
            }
        ),
        encoding="utf-8",
    )
    c = _client(monkeypatch, tmp_path)
    r = c.get("/mobile/latest")
    assert r.status_code == 200
    body = r.json()
    assert body["version_code"] == 30
    assert body["filename"] == "jarvis-mobile-30.apk"


def test_latest_unauthenticated(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("JARVIS_HOME", str(tmp_path))
    monkeypatch.setattr(mod, "_current_user", lambda: None)
    app = FastAPI()
    app.include_router(mod.router)
    c = TestClient(app)
    assert c.get("/mobile/latest").json() == {}


def test_download_serves_apk(monkeypatch, tmp_path) -> None:
    mobile = tmp_path / "mobile"
    mobile.mkdir(parents=True)
    (mobile / "latest.json").write_text(
        json.dumps(
            {"version": "0.1.29", "version_code": 30, "notes": "", "filename": "jarvis-mobile-30.apk"}
        ),
        encoding="utf-8",
    )
    (mobile / "jarvis-mobile-30.apk").write_bytes(b"PK\x03\x04 fake apk bytes")
    c = _client(monkeypatch, tmp_path)
    r = c.get("/mobile/download")
    assert r.status_code == 200
    assert r.content == b"PK\x03\x04 fake apk bytes"
    assert r.headers["content-type"] == "application/vnd.android.package-archive"


def test_download_404_when_missing(monkeypatch, tmp_path) -> None:
    mobile = tmp_path / "mobile"
    mobile.mkdir(parents=True)
    (mobile / "latest.json").write_text(
        json.dumps(
            {"version": "0.1.29", "version_code": 30, "notes": "", "filename": "jarvis-mobile-30.apk"}
        ),
        encoding="utf-8",
    )
    # APK-filen mangler bevidst
    c = _client(monkeypatch, tmp_path)
    assert c.get("/mobile/download").status_code == 404


def test_download_404_when_no_manifest(monkeypatch, tmp_path) -> None:
    c = _client(monkeypatch, tmp_path)
    assert c.get("/mobile/download").status_code == 404


def test_download_unauthenticated(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("JARVIS_HOME", str(tmp_path))
    monkeypatch.setattr(mod, "_current_user", lambda: None)
    app = FastAPI()
    app.include_router(mod.router)
    c = TestClient(app)
    assert c.get("/mobile/download").status_code == 401


def test_pinned_download_rejects_changed_manifest_and_incomplete_pin(monkeypatch, tmp_path):
    import hashlib
    mobile = tmp_path / 'mobile'
    mobile.mkdir()
    apk = b'fixture release'
    sha = hashlib.sha256(apk).hexdigest()
    (mobile / 'jarvis-mobile-7.apk').write_bytes(apk)
    (mobile / 'latest.json').write_text(json.dumps({'version_code': 7, 'filename': 'jarvis-mobile-7.apk', 'sha256': sha}))
    client = _client(monkeypatch, tmp_path)
    assert client.get('/mobile/download', params={'version_code': 7, 'sha256': sha}).content == apk
    assert client.get('/mobile/download', params={'version_code': 7}).status_code == 400
    (mobile / 'latest.json').write_text(json.dumps({'version_code': 8, 'filename': 'jarvis-mobile-8.apk', 'sha256': 'a' * 64}))
    assert client.get('/mobile/download', params={'version_code': 7, 'sha256': sha}).status_code == 409


def test_pinned_release_through_real_bearer_middleware(isolated_runtime, monkeypatch, tmp_path):
    import hashlib
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from core.identity import user_db, users
    from core.runtime.jarvisx_auth import issue_token

    monkeypatch.setenv('JARVIS_HOME', str(tmp_path))
    mobile = tmp_path / 'mobile'
    mobile.mkdir()
    body = b'authenticated fixture'
    sha = hashlib.sha256(body).hexdigest()
    (mobile / 'jarvis-mobile-7.apk').write_bytes(body)
    (mobile / 'latest.json').write_text(json.dumps({'version_code': 7, 'filename': 'jarvis-mobile-7.apk', 'sha256': sha}))
    user = user_db.create_user(email='update@example.test', name='Update', password='password123')
    users.add_user(discord_id=user['user_id'], name='Update', workspace=user['workspace'])
    token = issue_token(user_id=user['user_id'], role='member')['token']
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(mod.router)
    client = TestClient(app)
    headers = {'Authorization': 'Bearer ' + token}
    assert client.get('/mobile/latest', headers=headers).json()['sha256'] == sha
    assert client.get('/mobile/download', headers=headers, params={'version_code': 7, 'sha256': sha}).content == body
    assert client.get('/mobile/download', headers={'Authorization': 'Bearer malformed'}, params={'version_code': 7, 'sha256': sha}).status_code in (401, 403)
    from core.runtime.token_renewal import revoke_user_tokens
    assert revoke_user_tokens(user['user_id']) >= 1
    assert client.get('/mobile/download', headers=headers, params={'version_code': 7, 'sha256': sha}).status_code in (401, 403)
