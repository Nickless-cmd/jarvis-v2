"""``POST /api/mermaid/render`` — HTTP-grænsen mod den fælles facade."""
from __future__ import annotations

import base64
import struct
import threading
import time
import zlib

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api.jarvis_api.routes import mermaid_diagram
from core.services import mermaid_render as mr


def _png(bredde: int = 2, hoejde: int = 2) -> bytes:
    def chunk(kind, payload):
        return (struct.pack(">I", len(payload)) + kind + payload
                + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF))

    ihdr = struct.pack(">II", bredde, hoejde) + b"\x08\x06\x00\x00\x00"
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IEND", b"")


@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("JARVIS_MERMAID_LOCK_DIR", str(tmp_path / "locks"))
    mr._clear_cache_for_tests()
    kald: list[str] = []

    def fake_svg(normalized, *, deadline, cancel_event):
        kald.append(normalized)
        return '<svg viewBox="0 0 10 10"></svg>'

    monkeypatch.setattr(mr, "_render_svg_locked", fake_svg)
    monkeypatch.setattr(
        mr, "_rasterise_locked",
        lambda svg, *, bredde, maks_hoejde, deadline, cancel_event: (_png(), 2, 2),
    )

    def verify(auth):
        if auth == "Bearer god":
            return {"sub": "user-a", "role": "member", "canonical_generation": 7}
        if auth == "Bearer service":
            return {"sub": "svc", "role": "member", "service_principal": "svc"}
        raise __import__("core.runtime.jarvisx_auth", fromlist=["AuthError"]).AuthError("hemmelig intern detalje")

    monkeypatch.setattr("core.runtime.jarvisx_auth.verify_token", verify)
    app = FastAPI()
    app.include_router(mermaid_diagram.router)
    return TestClient(app), kald


def test_uden_og_med_ugyldigt_token_afvises_generisk(client):
    c, kald = client
    for headers in ({}, {"Authorization": "Bearer daarlig"}):
        r = c.post("/api/mermaid/render", json={"kilde": "flowchart TD\n A-->B"},
                   headers=headers)
        assert r.status_code == 401
        assert "hemmelig" not in r.text
    assert kald == []


def test_service_principal_afvises(client):
    c, kald = client
    r = c.post("/api/mermaid/render", json={"kilde": "flowchart TD\n A-->B"},
               headers={"Authorization": "Bearer service"})
    assert r.status_code == 403
    assert kald == []


def test_tom_og_ekstra_felter_er_422(client):
    c, _ = client
    h = {"Authorization": "Bearer god"}
    assert c.post("/api/mermaid/render", json={"kilde": "  "}, headers=h).status_code == 422
    assert c.post(
        "/api/mermaid/render",
        json={"kilde": "flowchart TD\n A-->B", "session": "x"},
        headers=h,
    ).status_code == 422


def test_body_loft_og_duplicate_json(client):
    c, kald = client
    h = {"Authorization": "Bearer god", "Content-Type": "application/json"}
    big = b'{"kilde":"' + b"x" * (mr.MAX_BODY_BYTES + 1) + b'"}'
    assert c.post("/api/mermaid/render", content=big, headers=h).status_code == 413
    dup = b'{"kilde":"flowchart TD A-->B","kilde":"flowchart TD C-->D"}'
    assert c.post("/api/mermaid/render", content=dup, headers=h).status_code == 422
    assert kald == []


def test_render_giver_png_no_store_og_caches(client):
    c, kald = client
    h = {"Authorization": "Bearer god"}
    body = {"kilde": "flowchart TD\n A-->B"}
    r = c.post("/api/mermaid/render", json=body, headers=h)
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"
    data = r.json()
    assert base64.b64decode(data["png_base64"])[:8] == b"\x89PNG\r\n\x1a\n"
    assert (data["bredde"], data["hoejde"]) == (2, 2)
    assert c.post("/api/mermaid/render", json=body, headers=h).status_code == 200
    assert len(kald) == 1


def test_busy_er_429_med_retry_after(client, monkeypatch):
    c, _ = client

    def busy(*args, **kwargs):
        raise mr.MermaidOptaget("renderer er optaget", retry_after=2)

    monkeypatch.setattr(mr, "render_png", busy)
    r = c.post("/api/mermaid/render", json={"kilde": "flowchart TD\n A-->B"},
               headers={"Authorization": "Bearer god"})
    assert r.status_code == 429
    assert r.headers["retry-after"] == "2"
    assert r.json()["code"] == "renderer_busy"


def _samtidige_kald(kilder, principal="route:test"):
    start = threading.Barrier(len(kilder))
    resultater = [None] * len(kilder)
    fejl = []

    def kald(i, kilde):
        try:
            start.wait(timeout=10)
            resultater[i] = mermaid_diagram._render_png(kilde, principal=principal)
        except BaseException as exc:
            fejl.append(exc)

    threads = [threading.Thread(target=kald, args=(i, k)) for i, k in enumerate(kilder)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert not any(t.is_alive() for t in threads)
    return resultater, fejl


def test_samme_kilde_samtidig_deler_et_render(client, monkeypatch):
    _c, kald = client

    def slow(normalized, *, deadline, cancel_event):
        kald.append(normalized)
        time.sleep(0.05)
        return '<svg viewBox="0 0 10 10"></svg>'

    monkeypatch.setattr(mr, "_render_svg_locked", slow)
    resultater, fejl = _samtidige_kald(["flowchart TD\n A-->B"] * 6)
    assert fejl == []
    assert len(kald) == 1
    assert len({r[0] for r in resultater}) == 1


def test_forskellige_kilder_samme_principal_er_fail_fast(client, monkeypatch):
    _c, _kald = client
    started = threading.Event()
    release = threading.Event()

    def slow(normalized, *, deadline, cancel_event):
        started.set()
        release.wait(timeout=5)
        return '<svg viewBox="0 0 10 10"></svg>'

    monkeypatch.setattr(mr, "_render_svg_locked", slow)
    result = []
    thread = threading.Thread(
        target=lambda: result.append(
            mermaid_diagram._render_png("flowchart TD\n A-->B")))
    thread.start()
    assert started.wait(timeout=5)
    try:
        with pytest.raises(mr.MermaidOptaget):
            mermaid_diagram._render_png("flowchart TD\n C-->D")
    finally:
        release.set()
        thread.join(timeout=5)
    assert len(result) == 1


def test_auth_backend_utilgaengelig_er_503(client, monkeypatch):
    from core.runtime.jarvisx_auth import AuthError

    def unavailable(auth):
        raise AuthError("account state unavailable: intern detalje")

    monkeypatch.setattr("core.runtime.jarvisx_auth.verify_token", unavailable)
    c, kald = client
    r = c.post("/api/mermaid/render", json={"kilde": "flowchart TD\n A-->B"},
               headers={"Authorization": "Bearer god"})
    assert r.status_code == 503
    assert "intern detalje" not in r.text
    assert kald == []
