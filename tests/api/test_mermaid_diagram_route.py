"""`POST /api/mermaid/render` — mobilens mermaid-gren.

Ruten testes direkte (minimal app) med renderingen erstattet: chromium
findes kun på værten der serverer mermaid, og det der skal holdes fast
her er kontrakten — auth, fejlform og cache — ikke rasteriseringen.
"""
from __future__ import annotations

import base64
import struct
import threading
import time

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
    mermaid_diagram._undervejs.clear()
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


def _samtidige_kald(kilder: list[str]) -> list:
    """Kald _render_png fra én tråd pr. kilde, alle sluppet samtidig."""
    start = threading.Barrier(len(kilder))
    resultater: list = [None] * len(kilder)
    fejl: list = []

    def kald(i: int, kilde: str) -> None:
        try:
            start.wait(timeout=10)
            resultater[i] = mermaid_diagram._render_png(kilde)
        except BaseException as exc:  # noqa: BLE001 - rapporteres i assert
            fejl.append(exc)

    traade = [
        threading.Thread(target=kald, args=(i, kilde))
        for i, kilde in enumerate(kilder)
    ]
    for t in traade:
        t.start()
    for t in traade:
        t.join(timeout=30)
    assert not any(t.is_alive() for t in traade), "render-traade hang"
    assert fejl == []
    return resultater


def test_cache_miss_begraenser_samtidige_renders(monkeypatch):
    """Mange forskellige diagrammer på én gang må ikke starte en chromium
    hver: højst _MAKS_SAMTIDIGE_RENDER ad gangen, resten venter i kø."""
    mermaid_diagram._cache.clear()
    mermaid_diagram._undervejs.clear()
    laas = threading.Lock()
    aktive = 0
    maks_aktive = 0
    kald = 0

    def langsom_render(kilde: str) -> str:
        nonlocal aktive, maks_aktive, kald
        with laas:
            aktive += 1
            kald += 1
            maks_aktive = max(maks_aktive, aktive)
        time.sleep(0.05)
        with laas:
            aktive -= 1
        return "<svg/>"

    import core.services.mermaid_render as mr

    monkeypatch.setattr(mr, "render", langsom_render)
    monkeypatch.setattr(mr, "rasteriser", lambda svg, bredde, maks_hoejde: _png())

    kilder = [f"flowchart TD\n A{i}-->B{i}" for i in range(8)]
    resultater = _samtidige_kald(kilder)

    assert all(r[0][:8] == b"\x89PNG\r\n\x1a\n" for r in resultater)
    assert kald == len(kilder)  # alle rendret — ingen afvist, ingen dublet
    assert maks_aktive <= mermaid_diagram._MAKS_SAMTIDIGE_RENDER
    # Loftet er en begrænsning, ikke en serialisering: der rendres parallelt.
    assert maks_aktive == mermaid_diagram._MAKS_SAMTIDIGE_RENDER


def test_samme_kilde_samtidig_deler_et_render(monkeypatch):
    """Cache-miss-stampede: samtidige kald med samme kilde starter ikke
    hver sin chromium for det samme diagram."""
    mermaid_diagram._cache.clear()
    mermaid_diagram._undervejs.clear()
    kald = 0
    laas = threading.Lock()

    def langsom_render(kilde: str) -> str:
        nonlocal kald
        with laas:
            kald += 1
        time.sleep(0.05)
        return "<svg/>"

    import core.services.mermaid_render as mr

    monkeypatch.setattr(mr, "render", langsom_render)
    monkeypatch.setattr(mr, "rasteriser", lambda svg, bredde, maks_hoejde: _png())

    resultater = _samtidige_kald(["flowchart TD\n A-->B"] * 6)

    assert kald == 1
    assert len({r[0] for r in resultater}) == 1
    assert mermaid_diagram._undervejs == {}
