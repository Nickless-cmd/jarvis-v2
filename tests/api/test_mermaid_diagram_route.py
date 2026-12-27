"""`POST /api/mermaid/render` — mobilens mermaid-gren.

Ruten testes direkte (minimal app) med renderingen erstattet: chromium
findes kun på værten der serverer mermaid, og det der skal holdes fast
her er kontrakten — auth, fejlform og cache — ikke rasteriseringen.
"""
from __future__ import annotations

import base64
import struct

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api.jarvis_api.routes import mermaid_diagram


def _png(bredde: int = 1400, hoejde: int = 700) -> bytes:
    ihdr = struct.pack(">II", bredde, hoejde) + b"\x08\x06\x00\x00\x00"
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", len(ihdr)) + b"IHDR" + ihdr


@pytest.fixture()
def client(monkeypatch):
    mermaid_diagram._cache.clear()
    kald: list[str] = []

    def falsk_render(kilde: str):
        kald.append(kilde)
        return _png(), 1400, 700

    # _render_png er det cachede led; her erstattes kun chromium-delen
    # under den, så cachen stadig er den ægte.
    import core.services.mermaid_render as mr

    monkeypatch.setattr(mr, "render", lambda kilde: "<svg/>")
    monkeypatch.setattr(
        mr, "rasteriser", lambda svg, bredde, maks_hoejde: (kald.append(svg), _png())[1]
    )
    monkeypatch.setattr(
        "core.runtime.jarvisx_auth.verify_token",
        lambda auth: {"role": "member"} if auth == "Bearer god" else (_ for _ in ()).throw(ValueError("nej")),
    )
    app = FastAPI()
    app.include_router(mermaid_diagram.router)
    return TestClient(app), kald


def test_uden_token_afvises(client):
    c, _ = client
    r = c.post("/api/mermaid/render", json={"kilde": "flowchart TD\n A-->B"})
    assert r.status_code == 401


def test_ugyldigt_token_afvises(client):
    c, _ = client
    r = c.post(
        "/api/mermaid/render",
        json={"kilde": "flowchart TD\n A-->B"},
        headers={"Authorization": "Bearer daarlig"},
    )
    assert r.status_code == 401


def test_tom_kilde_er_422(client):
    c, _ = client
    r = c.post(
        "/api/mermaid/render",
        json={"kilde": "  "},
        headers={"Authorization": "Bearer god"},
    )
    assert r.status_code == 422


def test_render_giver_png_og_maal_og_caches(client):
    c, kald = client
    h = {"Authorization": "Bearer god"}
    body = {"kilde": "flowchart TD\n A-->B"}
    r = c.post("/api/mermaid/render", json=body, headers=h)
    assert r.status_code == 200
    data = r.json()
    assert base64.b64decode(data["png_base64"])[:8] == b"\x89PNG\r\n\x1a\n"
    assert (data["bredde"], data["hoejde"]) == (1400, 700)
    # Samme kilde igen: cache, ikke endnu en chromium.
    r2 = c.post("/api/mermaid/render", json=body, headers=h)
    assert r2.status_code == 200
    assert len(kald) == 1
