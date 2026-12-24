"""Tests for attachment upload and serve endpoints."""
from __future__ import annotations

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import io

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api.jarvis_api.routes.attachments import AttachmentMeta, router, _registry

app = FastAPI()
app.include_router(router)
client = TestClient(app)

FAKE_SESSION = "chat-testsession123"


@pytest.fixture(autouse=True)
def clear_registry():
    _registry.clear()
    yield
    _registry.clear()


@pytest.fixture(autouse=True)
def mock_session_and_dir(tmp_path, monkeypatch):
    # Sandkassen for udpakkede arkiver er en modul-konstant i upload_sandbox;
    # uden den isoleres den til ~/.jarvis-v2/uploads/_sandbox (read-only i test).
    import core.services.upload_sandbox as _upload_sandbox
    monkeypatch.setattr(_upload_sandbox, "_SANDBOX_ROOT", tmp_path / "sandbox")
    monkeypatch.setattr(
        "apps.api.jarvis_api.routes.attachments.get_chat_session",
        lambda sid: {"id": sid} if sid == FAKE_SESSION else None,
    )
    monkeypatch.setattr(
        "apps.api.jarvis_api.routes.attachments._UPLOAD_DIR",
        tmp_path / "uploads",
    )


def test_upload_image_success():
    data = b"\x89PNG\r\n" + b"x" * 100
    response = client.post(
        "/attachments/upload",
        data={"session_id": FAKE_SESSION},
        files={"file": ("photo.png", io.BytesIO(data), "image/png")},
    )
    assert response.status_code == 200
    body = response.json()
    assert "id" in body
    assert body["filename"] == "photo.png"
    assert body["mime_type"] == "image/png"
    assert body["size_bytes"] == len(data)


def test_upload_unknown_session_rejected():
    response = client.post(
        "/attachments/upload",
        data={"session_id": "chat-doesnotexist"},
        files={"file": ("x.txt", io.BytesIO(b"hi"), "text/plain")},
    )
    assert response.status_code == 404


def test_upload_enforces_image_limit():
    # 4/12-2026: loftet taelles nu paa DISKEN, ikke i `_registry` — registret
    # tommes ved genstart og gjorde tallet baade for lavt og inkonsekvent.
    # Vagten seeder derfor filer i den midlertidige upload-mappe, praecis som
    # en rigtig session ville ligge.
    from apps.api.jarvis_api.routes import attachments as att

    mappe = att._UPLOAD_DIR / FAKE_SESSION
    mappe.mkdir(parents=True, exist_ok=True)
    for i in range(att._MAX_IMAGES_PER_SESSION):
        (mappe / f"fake{i}.jpg").write_bytes(b"x")

    response = client.post(
        "/attachments/upload",
        data={"session_id": FAKE_SESSION},
        files={"file": ("extra.jpg", io.BytesIO(b"x"), "image/jpeg")},
    )
    assert response.status_code == 400
    assert str(att._MAX_IMAGES_PER_SESSION) in response.json()["detail"]


def test_loftet_taeller_persistent_og_overlever_tomt_register():
    """Et tomt register maa ikke give plads til nye billeder oven paa disken.

    Det var fejlen 4/12-2026: efter en genstart var registret tomt, saa loftet
    slap 25 nye igennem selvom mappen allerede var fuld.
    """
    from apps.api.jarvis_api.routes import attachments as att

    mappe = att._UPLOAD_DIR / FAKE_SESSION
    mappe.mkdir(parents=True, exist_ok=True)
    for i in range(att._MAX_IMAGES_PER_SESSION):
        (mappe / f"fake{i}.png").write_bytes(b"x")

    att._registry.clear()  # som efter en genstart
    assert att._image_count_on_disk(FAKE_SESSION) == att._MAX_IMAGES_PER_SESSION

    response = client.post(
        "/attachments/upload",
        data={"session_id": FAKE_SESSION},
        files={"file": ("extra.png", io.BytesIO(b"x"), "image/png")},
    )
    assert response.status_code == 400


def test_ikke_billede_rammes_ikke_af_billed_loftet():
    """Loftet gaelder billeder. En tekstfil skal kunne uploades i en fuld session."""
    from apps.api.jarvis_api.routes import attachments as att

    mappe = att._UPLOAD_DIR / FAKE_SESSION
    mappe.mkdir(parents=True, exist_ok=True)
    for i in range(att._MAX_IMAGES_PER_SESSION):
        (mappe / f"fake{i}.png").write_bytes(b"x")

    response = client.post(
        "/attachments/upload",
        data={"session_id": FAKE_SESSION},
        files={"file": ("note.txt", io.BytesIO(b"hej"), "text/plain")},
    )
    assert response.status_code == 200


def test_serve_attachment():
    data = b"hello world"
    resp = client.post(
        "/attachments/upload",
        data={"session_id": FAKE_SESSION},
        files={"file": ("note.txt", io.BytesIO(data), "text/plain")},
    )
    assert resp.status_code == 200
    aid = resp.json()["id"]

    serve_resp = client.get(f"/attachments/{aid}?session_id={FAKE_SESSION}")
    assert serve_resp.status_code == 200
    assert serve_resp.content == data


def test_serve_wrong_session_rejected():
    data = b"secret"
    resp = client.post(
        "/attachments/upload",
        data={"session_id": FAKE_SESSION},
        files={"file": ("f.txt", io.BytesIO(data), "text/plain")},
    )
    aid = resp.json()["id"]
    resp2 = client.get(f"/attachments/{aid}?session_id=chat-wrongsession")
    assert resp2.status_code == 403


def test_cached_attachment_requires_user_scope_even_with_correct_session(
    isolated_runtime, tmp_path, monkeypatch,
):
    from core.identity import workspace_context
    from core.services import attachment_service
    from core.services.chat_sessions import append_chat_message, create_chat_session

    session = create_chat_session(title="private attachment")
    sid = str(session.get("session_id") or session["id"])
    append_chat_message(session_id=sid, role="user", content="mine", user_id="user-a")
    path = tmp_path / "private.txt"
    path.write_bytes(b"private content")
    aid = "cached-user-scope"
    attachment_service._db_store(
        attachment_id=aid, session_id=sid, channel_type="upload",
        filename=path.name, mime_type="text/plain", size_bytes=15,
        local_path=str(path), source_url="",
    )
    _registry[aid] = AttachmentMeta(aid, sid, path.name, "text/plain", 15, str(path))

    monkeypatch.setattr(workspace_context, "current_user_id", lambda: "user-a")
    authorized = client.get(f"/attachments/{aid}", params={"session_id": sid})
    assert authorized.status_code == 200
    assert authorized.content == b"private content"

    monkeypatch.setattr(workspace_context, "current_user_id", lambda: "user-b")
    denied = client.get(f"/attachments/{aid}", params={"session_id": sid})
    assert denied.status_code == 403
    assert b"private content" not in denied.content

    _registry.pop(aid)  # Restart/fallback must retain the same user scope.
    assert client.get(f"/attachments/{aid}", params={"session_id": sid}).status_code == 403
    monkeypatch.setattr(workspace_context, "current_user_id", lambda: "user-a")
    restored = client.get(f"/attachments/{aid}", params={"session_id": sid})
    assert restored.status_code == 200
    assert restored.content == b"private content"


def test_upload_rejects_another_users_session(isolated_runtime, monkeypatch):
    from core.runtime.db import set_runtime_state_value
    set_runtime_state_value("attachment_scope_pilot", True)
    from core.identity import workspace_context
    from core.services import chat_sessions

    monkeypatch.setattr(workspace_context, "current_user_id", lambda: "user-a")
    session = chat_sessions.create_chat_session(title="private session")
    sid = str(session.get("session_id") or session["id"])
    monkeypatch.setattr(
        "apps.api.jarvis_api.routes.attachments.get_chat_session",
        chat_sessions.get_chat_session,
    )
    monkeypatch.setattr(workspace_context, "current_user_id", lambda: "user-b")
    monkeypatch.setattr(workspace_context, "current_role", lambda: "member")
    response = client.post(
        "/attachments/upload", data={"session_id": sid},
        files={"file": ("note.txt", io.BytesIO(b"test"), "text/plain")},
    )
    assert response.status_code == 403


def test_chat_hydration_rejects_foreign_attachment(isolated_runtime, tmp_path, monkeypatch):
    from core.runtime.db import set_runtime_state_value
    set_runtime_state_value("attachment_scope_pilot", True)
    from core.identity import workspace_context
    from core.services import attachment_service
    from core.services.chat_sessions import append_chat_message, create_chat_session
    from apps.api.jarvis_api.routes.attachments import apply_attachment_context

    session = create_chat_session(title="private attachment")
    sid = str(session.get("session_id") or session["id"])
    append_chat_message(session_id=sid, role="user", content="mine", user_id="user-a")
    path = tmp_path / "private-a.txt"
    path.write_bytes(b"private content")
    attachment_service._db_store(
        attachment_id="foreign-file", session_id=sid, channel_type="upload",
        filename=path.name, mime_type="text/plain", size_bytes=15,
        local_path=str(path), source_url="",
    )
    monkeypatch.setattr(workspace_context, "current_user_id", lambda: "user-b")
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as denied:
        apply_attachment_context("hello", ["foreign-file"], session_id=sid, principal="user-b")
    assert denied.value.status_code == 403


def test_serve_unknown_id():
    resp = client.get(f"/attachments/doesnotexist?session_id={FAKE_SESSION}")
    assert resp.status_code == 404


# ── Sandkasse + scan-politik (2026-09-02) ────────────────────────────────────

def _zip_bytes(entries: dict[str, bytes], *, compress: bool = False) -> bytes:
    import zipfile
    buf = io.BytesIO()
    mode = zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED
    with zipfile.ZipFile(buf, "w", compression=mode) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


@pytest.fixture
def ren_scanner(monkeypatch):
    """Lad som om ClamAV svarer «rent».

    Uden den her rammer arkiv-testene fail-closed-politikken på en maskine uden
    clamscan — hvilket er KORREKT adfærd, men så tester man politikken igen i
    stedet for udpakningen. Fail-closed har sin egen test nedenfor.
    """
    import core.services.gate_execution as ge

    class _OK:
        allowed = True
        classification = "clean"
        reason = ""

    monkeypatch.setattr(ge, "check_upload", lambda *a, **k: _OK())
    return ge


def test_arkiv_er_fail_closed_naar_scanneren_ikke_kan_svare(monkeypatch):
    """En zip vi ikke kunne se ind i, er præcis den vi helst ville have scannet."""
    import core.services.gate_execution as ge

    class _Unavailable:
        allowed = False
        classification = "unavailable"
        reason = "clamscan ikke installeret"

    monkeypatch.setattr(ge, "check_upload", lambda *a, **k: _Unavailable())
    resp = client.post(
        "/attachments/upload",
        data={"session_id": FAKE_SESSION},
        files={"file": ("b.zip", io.BytesIO(_zip_bytes({"f": b"x"})), "application/zip")},
    )
    assert resp.status_code == 400


def test_zip_pakkes_ud_i_sandkasse_og_er_ikke_eksekverbar(ren_scanner):
    """Et arkiv pakkes ud ved upload, så Jarvis læser fra sandkassen i stedet
    for selv at køre en udpakning uden for værnet."""
    import os
    import stat
    from apps.api.jarvis_api.routes import attachments as att

    payload = _zip_bytes({"noter.txt": b"hej", "under/b.txt": b"verden"})
    resp = client.post(
        "/attachments/upload",
        data={"session_id": FAKE_SESSION},
        files={"file": ("bundt.zip", io.BytesIO(payload), "application/zip")},
    )
    assert resp.status_code == 200, resp.text
    aid = resp.json()["id"]

    root = att._sandbox_roots.get(aid)
    assert root, "arkivet blev ikke pakket ud"
    extracted = Path(root) / "noter.txt"
    assert extracted.read_bytes() == b"hej"
    assert stat.S_IMODE(os.stat(extracted).st_mode) == 0o600


def test_zip_slip_afvises_ved_upload(ren_scanner):
    """Stien peger ud af sandkassen — arkivet må aldrig nå disken som brugbart."""
    payload = _zip_bytes({"../../flugt.txt": b"nej"})
    resp = client.post(
        "/attachments/upload",
        data={"session_id": FAKE_SESSION},
        files={"file": ("ond.zip", io.BytesIO(payload), "application/zip")},
    )
    assert resp.status_code == 400
    assert "afvist" in resp.json()["detail"].lower()


def test_uploadet_fil_mister_eksekverbar_bit():
    import os
    import stat
    resp = client.post(
        "/attachments/upload",
        data={"session_id": FAKE_SESSION},
        files={"file": ("note.txt", io.BytesIO(b"tekst"), "text/plain")},
    )
    assert resp.status_code == 200
    path = Path(resp.json()["server_path"])
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600


def test_arkiv_genkendes_selv_naar_navnet_lyver(ren_scanner):
    """Mime og filnavn kommer fra klienten. Signaturen gør ikke."""
    from apps.api.jarvis_api.routes import attachments as att
    payload = _zip_bytes({"f.txt": b"x"})
    resp = client.post(
        "/attachments/upload",
        data={"session_id": FAKE_SESSION},
        files={"file": ("billede.png", io.BytesIO(payload), "image/png")},
    )
    assert resp.status_code == 200
    assert att._sandbox_roots.get(resp.json()["id"]), "forklædt zip blev ikke pakket ud"


def test_eksekverbart_indhold_er_fail_closed_uden_scanner(monkeypatch):
    """Kan scanneren ikke svare, kommer en .exe ikke ind. En .txt gør."""
    from apps.api.jarvis_api.routes import attachments as att
    assert att._is_executable_like("application/octet-stream", "ting.exe") is True
    assert att._is_executable_like("application/octet-stream", "script.sh") is True
    assert att._is_executable_like("text/plain", "note.txt") is False
    assert att._is_executable_like("image/png", "foto.png") is False
