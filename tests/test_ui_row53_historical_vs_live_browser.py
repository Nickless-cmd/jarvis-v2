"""Ægte headless Chromium browser-E2E-måling for acceptrække 53:
«historical snapshot distinct from live projection».

Kører produktionens rigtige komponenter over en rigtig FastAPI/uvicorn-server og
en rigtig vite dev-server i ægte headless Chromium:

1. Chat/SSE-projektionsgrænsen (`core.services.projected_sse_output.project_sse_stream`
   + `core.services.flade_surface_provenance.provenance` → HTTP SSE → Desks
   `StreamProvider` (`startStream` + `streamReducer` + `snapshotResync`-effekt) +
   `ChatFlowPresentation` + `getSession`):
   - Samme `flade_surface_release`-ramme med lokal proveniens (live) leveres direkte
     over SSE med 0 `projection_omitted` og 0 kald til persisteret historik.
   - Samme `flade_surface_release`-ramme uden lokal proveniens (historisk replay)
     oversættes af `project_sse_stream` til `projection_omitted` (0 `flade_surface_release`
     når browseren), udløser klientens `snapshotResync` → `GET /chat/sessions/{sid}`,
     og viser det persisterede historiske snapshot i en adskilt historisk visning.

2. Widget-broen (`core.services.widget_dokument.pak` + `/attachments/media/{id}` +
   `/widgets/live/system` → Desks `WidgetBlock` + `streamWidgetLive` +
   `widgetBridgeGate` + dokument-bunden `MessageChannel` under host `frame-src blob:`):
   - Historisk snapshot-widget (`live=None`) vises med `data-widget-projection="snapshot"`
     og etiketten «Historisk snapshot», åbner 0 live-SSE-forbindelser, og holder sine
     frosne `jarvis-data` uændrede mens live-projektionen modtager rev 1 → rev 2,
     ignorerer fremmed instans, og til sidst tilbagekaldes (`revoked`).
   - Live-projektion-widget (`live={...}`) vises med `data-widget-projection="live"`
     og etiketten «Live-projektion», gennemfører ægte `MessageChannel`-handshake i
     browseren, opdaterer sin sandkasse-DOM over SSE, skifter isoleret til `stale`
     («Data kan være forældede») og tilbage til `live` efter heartbeat/ny revision,
     og ryddes ved `revoked` uden at røre det historiske snapshot.
   - Negativ kontrol uden host `frame-src`-CSP: `WidgetBlock` forbliver fail-closed
     (0 iframes, 0 netværkskald).
"""
from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pytest
import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from playwright.sync_api import sync_playwright

from core.services.widget_dokument import pak

DESK_DIR = Path(__file__).resolve().parent.parent / "apps" / "jarvis-desk"
AUTH_TOKEN = "row53-browser-bearer-token"  # pragma: allowlist secret


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _start_uvicorn(app: FastAPI):
    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline and not server.started:
        time.sleep(0.05)
    assert server.started, "uvicorn failed to start"
    return server, thread, f"http://127.0.0.1:{port}"


def _stop_uvicorn(server, thread):
    server.should_exit = True
    thread.join(timeout=5)


def _sse(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


@pytest.fixture(scope="module")
def vite_url(tmp_path_factory):
    vite_bin = DESK_DIR / "node_modules" / ".bin" / "vite"
    if not vite_bin.exists():
        pytest.skip("apps/jarvis-desk/node_modules/.bin/vite mangler")
    tmp_dir = tmp_path_factory.mktemp("vite_row53")
    cache_dir = (tmp_dir / "vite-cache").as_posix()
    cfg_path = tmp_dir / "vite.row53.config.mjs"
    cfg_path.write_text(
        f"import base from '{(DESK_DIR / 'vite.config.ts').as_posix()}';\n"
        f"export default (env) => ({{ ...base(env), root: '{DESK_DIR.as_posix()}', cacheDir: '{cache_dir}' }});\n",
        encoding="utf-8",
    )
    port = _free_port()
    proc = subprocess.Popen(
        [str(vite_bin), "--config", str(cfg_path), "--host", "127.0.0.1", "--port", str(port), "--strictPort"],
        cwd=str(DESK_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env={**os.environ, "BROWSER": "none"},
    )
    base = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 20.0
    try:
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                out = proc.stdout.read().decode("utf-8", "replace") if proc.stdout else ""
                raise RuntimeError(f"vite exited early ({proc.returncode}): {out}")
            try:
                with urllib.request.urlopen(f"{base}/flade-row53-proeve.html", timeout=1.0) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(0.15)
        else:
            raise RuntimeError("vite did not become ready within 20s")
        yield base
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        try:
            yield b
        finally:
            b.close()


def _widget_fragment() -> str:
    """Widget-HTML der tegner sine frosne `jarvis-data` straks og — kun hvis
    serveren pakkede en live-bro (`window.jarvis.live`) — opdaterer DOM'en på
    hver indkommende live-ramme samt ved stale-skift."""
    return """
<div id="w-root">
  <div id="w-etiket">INIT</div>
  <div id="w-vaerdi">0</div>
  <div id="w-rev">snapshot</div>
  <div id="w-stale-flag">false</div>
  <div id="w-has-live">false</div>
</div>
<script>
(function () {
  var dataEl = document.getElementById('jarvis-data');
  var init = dataEl ? JSON.parse(dataEl.textContent || '{}') : {};
  function tegn(etiket, vaerdi, rev, stale) {
    document.getElementById('w-etiket').textContent = String(etiket);
    document.getElementById('w-vaerdi').textContent = String(vaerdi);
    document.getElementById('w-rev').textContent = String(rev);
    document.getElementById('w-stale-flag').textContent = String(Boolean(stale));
  }
  tegn(init.etiket || 'TOM', init.vaerdi != null ? init.vaerdi : 0, 'snapshot', false);
  var harLive = Boolean(window.jarvis && window.jarvis.live && typeof window.jarvis.live.abonner === 'function');
  document.getElementById('w-has-live').textContent = String(harLive);
  if (harLive) {
    window.jarvis.live.abonner(function (s) {
      var d = (s && s.data && typeof s.data === 'object') ? s.data : init;
      tegn(d.etiket || init.etiket || 'LIVE', d.vaerdi != null ? d.vaerdi : 0, 'rev-' + s.revision, Boolean(s.stale));
    });
  }
})();
</script>
"""


def test_row53_browser_sse_replay_omitted_vs_live_release_distinct(vite_url, browser, isolated_runtime, monkeypatch):
    """Del 1 (Chat/SSE-lag): eksakt samme `flade_surface_release`-ramme gennem produktionens
    `project_sse_stream` + `provenance` over HTTP SSE til rigtig Chromium (`StreamProvider` +
    `streamReducer` + `ChatFlowPresentation` + `GET /chat/sessions/{sid}`):
      - Live (med `provenance.bind`): `flade_surface_release` leveres, 0 `projection_omitted`,
        0 historik-resync-kald, live-projektion vises uden historisk snapshot-erstatning.
      - Historisk replay (uden lokal proveniens): `project_sse_stream` udsender
        `projection_omitted` (0 `flade_surface_release`), klientens `StreamProvider` henter
        det persisterede historiske snapshot fra `GET /chat/sessions/{sid}` og viser det
        adskilt fra live-projektionen."""
    from core.services import tool_client_projection
    from core.services.flade_surface_provenance import provenance
    from core.services.projected_sse_output import project_sse_stream

    monkeypatch.setattr(tool_client_projection, "_enabled", lambda: True)

    sid = "sess-row53-sse"
    run_live = "visible-" + "1" * 32
    run_replay = "visible-" + "2" * 32
    tekst = "LIVE-PROJEKTION-SVAR-53"
    surface_live = {"surface_id": "flade-53", "revision": 1, "block_index": 0, "start": 0, "end": len(tekst)}
    surface_replay = {"surface_id": "flade-53", "revision": 1, "block_index": 0, "start": 0, "end": len(tekst)}

    # Bind KUN live-run'et i lokal proveniens — replay-run'et har bevidst ingen lokal proveniens.
    assert provenance.remember(run_live, "flade-53", tekst)
    assert provenance.bind(
        run_live,
        run_live,
        tekst,
        [{"surface_id": "flade-53", "revision": 1, "start": 0, "end": len(tekst)}],
        [surface_live],
    )

    wire_log: dict[str, list[str]] = {"live": [], "replay": []}
    session_fetches: dict[str, int] = {"live": 0, "replay": 0}
    active_scenario = {"current": "live"}

    app = FastAPI()
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

    @app.get("/chat/approvals/pending")
    async def approvals_pending():
        return JSONResponse({"pending": []})

    @app.get("/agents/approvals/pending")
    async def agent_approvals_pending():
        return JSONResponse({"approvals": []})

    @app.get("/chat/sessions/{session_id}")
    async def get_session_route(session_id: str):
        session_fetches[active_scenario["current"]] += 1
        return JSONResponse({
            "session": {
                "id": session_id,
                "title": "Række 53",
                "messages": [
                    {
                        "id": "msg-hist-53",
                        "role": "assistant",
                        "content": "PERSISTERET-HISTORISK-SNAPSHOT-53",
                        "created_at": "2026-12-18T12:00:00Z",
                    }
                ],
            }
        })

    @app.post("/chat/stream/v2")
    async def stream_v2(request: Request):
        body = await request.json()
        scen = str(body.get("message") or "live")
        active_scenario["current"] = scen
        run_id = run_live if scen == "live" else run_replay
        surface = surface_live if scen == "live" else surface_replay

        async def raw_source():
            yield _sse("message_start", {
                "type": "message_start",
                "message": {"id": run_id, "role": "assistant", "model": "m53", "usage": {}},
            })
            yield _sse("content_block_start", {
                "type": "content_block_start",
                "index": 0,
                "content_block": {"type": "text", "text": "", "phase": "final_answer"},
            })
            yield _sse("content_block_delta", {
                "type": "content_block_delta",
                "index": 0,
                "delta": {"type": "text_delta", "text": tekst},
            })
            yield _sse("content_block_stop", {"type": "content_block_stop", "index": 0})
            yield _sse("system_event", {
                "type": "system_event",
                "kind": "flade_surface_release",
                "payload": {"run_id": run_id, "surfaces": [surface]},
            })
            yield _sse("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {}})
            yield _sse("message_stop", {"type": "message_stop"})

        async def projected():
            async for frame in project_sse_stream(raw_source(), trusted_run_id=run_id, trusted_session_id=sid):
                wire_log[scen].append(frame)
                yield frame

        return StreamingResponse(projected(), media_type="text/event-stream")

    server, thread, api_url = _start_uvicorn(app)
    try:
        def _run_scenario(scen: str) -> dict:
            ctx = browser.new_context(viewport={"width": 1000, "height": 800})
            try:
                page = ctx.new_page()
                errors: list[str] = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                q = urllib.parse.urlencode({
                    "case": "sse",
                    "api": api_url,
                    "token": AUTH_TOKEN,
                    "session": sid,
                    "scenario": scen,
                })
                page.goto(f"{vite_url}/flade-row53-proeve.html?{q}", wait_until="domcontentloaded")
                page.wait_for_function("() => window.__row53 && window.__row53.status === 'done'", timeout=10000)
                if scen == "replay":
                    page.wait_for_function("() => window.__row53.historicalCount >= 1", timeout=10000)
                else:
                    page.wait_for_timeout(250)
                dom = page.evaluate("""() => {
                    const hist = document.querySelector('[data-view-kind="historical-snapshot"]');
                    const live = document.querySelector('[data-view-kind="live-projection"]');
                    return {
                        row53: window.__row53,
                        histText: hist ? hist.innerText.trim() : '',
                        liveText: live ? live.innerText.trim() : '',
                    };
                }""")
                assert errors == [], f"pageerrors i {scen}: {errors}"
                return dom
            finally:
                ctx.close()

        live_dom = _run_scenario("live")
        replay_dom = _run_scenario("replay")

        live_wire = "".join(wire_log["live"])
        replay_wire = "".join(wire_log["replay"])

        # Live-projektion: flade_surface_release leveret over HTTP SSE, 0 projection_omitted,
        # 0 historik-resync-hentninger.
        assert '"kind": "flade_surface_release"' in live_wire or '"kind":"flade_surface_release"' in live_wire
        assert "projection_omitted" not in live_wire
        assert session_fetches["live"] == 0
        assert live_dom["row53"]["refreshCount"] == 0
        assert live_dom["row53"]["historicalCount"] == 0
        assert live_dom["histText"] == ""
        assert "LIVE-PROJEKTION-SVAR-53" in live_dom["liveText"]

        # Historisk replay: 0 flade_surface_release over HTTP SSE, projection_omitted sendt,
        # produktionens StreamProvider udløser refreshMessages() → GET /chat/sessions/{sid}
        # og viser det persisterede historiske snapshot i den adskilte historiske beholder.
        assert "flade_surface_release" not in replay_wire
        assert '"kind":"projection_omitted"' in replay_wire
        assert session_fetches["replay"] == 1
        assert replay_dom["row53"]["refreshCount"] == 1
        assert replay_dom["row53"]["historicalCount"] == 1
        assert "Historisk snapshot (persisteret)" in replay_dom["histText"]
        assert "PERSISTERET-HISTORISK-SNAPSHOT-53" in replay_dom["histText"]
    finally:
        _stop_uvicorn(server, thread)


def test_row53_browser_widget_historical_snapshot_distinct_from_live_projection(vite_url, browser):
    """Del 2 (Widget-broen i ægte Chromium): historisk snapshot-widget (`live=None`) og
    live-projektion-widget (`live={...}`) monteret side om side i samme klient under aktiv
    host-CSP (`frame-src blob:`). Beviser adskilt DOM/etiket, uforanderligt snapshot gennem
    live rev 1 → rev 2 + fremmed instans + server-revoke."""
    snap_html = pak(
        _widget_fragment(),
        titel="Historisk måling",
        data={"etiket": "SNAPSHOT-V0", "vaerdi": 100},
        live=None,
    )
    live_html = pak(
        _widget_fragment(),
        titel="Live-måling",
        data={"etiket": "LIVE-INIT", "vaerdi": 100},
        live={"kilde": "system", "instans": "inst-live-53", "stale_efter_s": 20},
    )

    live_requests: list[dict] = []
    attachment_requests: list[str] = []
    control_state: dict[str, object] = {"loop": None, "queue": None}

    app = FastAPI()
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

    @app.get("/attachments/media/{att_id}")
    async def get_attachment(att_id: str, request: Request):
        assert request.headers.get("authorization") == f"Bearer {AUTH_TOKEN}"
        attachment_requests.append(att_id)
        if att_id == "att-snap-53":
            return HTMLResponse(snap_html)
        if att_id == "att-live-53":
            return HTMLResponse(live_html)
        return JSONResponse({"detail": "not found"}, status_code=404)

    @app.get("/widgets/live/{kilde}")
    async def widgets_live_sse(kilde: str, request: Request):
        assert request.headers.get("authorization") == f"Bearer {AUTH_TOKEN}"
        live_requests.append({
            "kilde": kilde,
            "instans": request.query_params.get("instans"),
            "attachment": request.query_params.get("attachment"),
        })
        loop = asyncio.get_running_loop()
        q: asyncio.Queue[dict | None] = asyncio.Queue()
        control_state["loop"] = loop
        control_state["queue"] = q

        async def gen():
            while True:
                item = await q.get()
                if item is None:
                    break
                yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"

        return StreamingResponse(gen(), media_type="text/event-stream")

    def push_live(frame: dict | None) -> None:
        deadline = time.monotonic() + 5.0
        while control_state["queue"] is None and time.monotonic() < deadline:
            time.sleep(0.02)
        loop = control_state["loop"]
        q = control_state["queue"]
        assert loop is not None and q is not None, "live SSE-forbindelse blev aldrig åbnet"
        loop.call_soon_threadsafe(q.put_nowait, frame)

    server, thread, api_url = _start_uvicorn(app)
    ctx = browser.new_context(viewport={"width": 1000, "height": 900})
    try:
        page = ctx.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))

        q = urllib.parse.urlencode({
            "case": "widgets",
            "api": api_url,
            "token": AUTH_TOKEN,
            "snap": "att-snap-53",
            "live": "att-live-53",
        })
        page.goto(f"{vite_url}/flade-row53-proeve.html?{q}", wait_until="domcontentloaded")

        hist_panel = page.locator('[data-panel="historical"]')
        live_panel = page.locator('[data-panel="live"]')

        # Begge iframes monteres under verificeret host-CSP med hver sin projektionstype og etiket
        hist_iframe = hist_panel.locator("iframe.rv-widget")
        live_iframe = live_panel.locator("iframe.rv-widget")
        hist_iframe.wait_for(state="visible", timeout=10000)
        live_iframe.wait_for(state="visible", timeout=10000)

        assert hist_iframe.get_attribute("data-widget-projection") == "snapshot"
        assert live_iframe.get_attribute("data-widget-projection") == "live"
        assert hist_panel.get_by_test_id("widget-projection-label").inner_text().strip() == "Historisk snapshot"
        assert live_panel.get_by_test_id("widget-projection-label").inner_text().strip() == "Live-projektion"
        assert hist_panel.get_by_test_id("widget-live-stale").count() == 0
        assert live_panel.get_by_test_id("widget-live-stale").count() == 0

        hist_frame = hist_panel.frame_locator("iframe.rv-widget")
        live_frame = live_panel.frame_locator("iframe.rv-widget")

        # Initial sandkasse-DOM: historisk snapshot har frosne data og ingen live-bro;
        # live-projektion har live-bro aktiv.
        hist_frame.locator("#w-etiket").wait_for(timeout=10000)
        live_frame.locator("#w-etiket").wait_for(timeout=10000)
        assert hist_frame.locator("#w-etiket").inner_text() == "SNAPSHOT-V0"
        assert hist_frame.locator("#w-vaerdi").inner_text() == "100"
        assert hist_frame.locator("#w-has-live").inner_text() == "false"
        assert live_frame.locator("#w-has-live").inner_text() == "true"

        # Vent på at live-SSE er forbundet, og bekræft 0 live-SSE-kald for snapshottet
        deadline = time.monotonic() + 5.0
        while not live_requests and time.monotonic() < deadline:
            time.sleep(0.05)
        assert live_requests == [{
            "kilde": "system",
            "instans": "inst-live-53",
            "attachment": "att-live-53",
        }]
        assert sorted(attachment_requests) == ["att-live-53", "att-snap-53"]

        # Send live rev 1 over SSE → MessageChannel-bro → opdaterer KUN live-iframen
        push_live({
            "kilde": "system",
            "instans": "inst-live-53",
            "epoch": "ep-53",
            "revision": 1,
            "type": "data",
            "data": {"etiket": "LIVE-REV-1", "vaerdi": 201},
        })
        live_frame.locator("#w-etiket", has_text="LIVE-REV-1").wait_for(timeout=10000)
        assert live_frame.locator("#w-vaerdi").inner_text() == "201"
        assert live_frame.locator("#w-rev").inner_text() == "rev-1"

        # Negativ kontrol: fremmed instans-ramme på strømmen ændrer hverken live eller snapshot
        push_live({
            "kilde": "system",
            "instans": "inst-fremmed-53",
            "epoch": "ep-53",
            "revision": 99,
            "type": "data",
            "data": {"etiket": "FREMMED-LÆK", "vaerdi": 999},
        })

        # Send live rev 2 over SSE → live-iframen opdateres til rev 2
        push_live({
            "kilde": "system",
            "instans": "inst-live-53",
            "epoch": "ep-53",
            "revision": 2,
            "type": "data",
            "data": {"etiket": "LIVE-REV-2", "vaerdi": 302},
        })
        live_frame.locator("#w-etiket", has_text="LIVE-REV-2").wait_for(timeout=10000)
        assert live_frame.locator("#w-vaerdi").inner_text() == "302"
        assert live_frame.locator("#w-rev").inner_text() == "rev-2"

        # Det historiske snapshot er stadig 100% frosset på sine oprindelige data
        assert hist_frame.locator("#w-etiket").inner_text() == "SNAPSHOT-V0"
        assert hist_frame.locator("#w-vaerdi").inner_text() == "100"
        assert hist_frame.locator("#w-rev").inner_text() == "snapshot"
        assert hist_iframe.get_attribute("data-widget-projection") == "snapshot"

        # Livscyklus-adskillelse: server-revoke rydder live-projektionen uden at berøre snapshottet
        push_live({
            "kilde": "system",
            "instans": "inst-live-53",
            "epoch": "ep-53",
            "revision": 0,
            "type": "revoked",
        })
        live_panel.get_by_role("status").filter(has_text="Live-fladen er ikke længere tilgængelig.").wait_for(timeout=10000)
        assert live_panel.locator("iframe.rv-widget").count() == 0

        # Historisk snapshot forbliver synligt, tilgængeligt og urørt efter live-revoke
        assert hist_panel.locator("iframe.rv-widget").count() == 1
        assert hist_iframe.get_attribute("data-widget-projection") == "snapshot"
        assert hist_panel.get_by_test_id("widget-projection-label").inner_text().strip() == "Historisk snapshot"
        assert hist_frame.locator("#w-etiket").inner_text() == "SNAPSHOT-V0"
        assert hist_frame.locator("#w-vaerdi").inner_text() == "100"
        assert len(live_requests) == 1
        assert errors == [], errors
    finally:
        if control_state["loop"] and control_state["queue"]:
            control_state["loop"].call_soon_threadsafe(control_state["queue"].put_nowait, None)
        ctx.close()
        _stop_uvicorn(server, thread)


def test_row53_browser_live_stale_and_heartbeat_recovery_leaves_snapshot_untouched(vite_url, browser):
    """Del 3 (Stale → frisk livscyklus i ægte Chromium): efter 5 s tavshed skifter KUN
    live-projektionen til `stale` (både værts-DOM og sandkassens `data-jarvis-stale`),
    hvorefter heartbeat for samme revision + rev 2 gør den frisk igen — mens det historiske
    snapshot aldrig markeres stale eller ændrer data."""
    snap_html = pak(
        _widget_fragment(),
        titel="Historisk måling",
        data={"etiket": "SNAPSHOT-V0", "vaerdi": 100},
        live=None,
    )
    live_html = pak(
        _widget_fragment(),
        titel="Live-måling",
        data={"etiket": "LIVE-INIT", "vaerdi": 100},
        live={"kilde": "system", "instans": "inst-stale-53", "stale_efter_s": 5},
    )

    control_state: dict[str, object] = {"loop": None, "queue": None}
    app = FastAPI()
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

    @app.get("/attachments/media/{att_id}")
    async def get_attachment(att_id: str):
        return HTMLResponse(snap_html if att_id == "att-snap-53" else live_html)

    @app.get("/widgets/live/{kilde}")
    async def widgets_live_sse(kilde: str):
        loop = asyncio.get_running_loop()
        q: asyncio.Queue[dict | None] = asyncio.Queue()
        control_state["loop"] = loop
        control_state["queue"] = q

        async def gen():
            while True:
                item = await q.get()
                if item is None:
                    break
                yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"

        return StreamingResponse(gen(), media_type="text/event-stream")

    def push_live(frame: dict | None) -> None:
        deadline = time.monotonic() + 5.0
        while control_state["queue"] is None and time.monotonic() < deadline:
            time.sleep(0.02)
        control_state["loop"].call_soon_threadsafe(control_state["queue"].put_nowait, frame)

    server, thread, api_url = _start_uvicorn(app)
    ctx = browser.new_context(viewport={"width": 1000, "height": 900})
    try:
        page = ctx.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        q = urllib.parse.urlencode({"case": "widgets", "api": api_url, "token": AUTH_TOKEN})
        page.goto(f"{vite_url}/flade-row53-proeve.html?{q}", wait_until="domcontentloaded")

        hist_panel = page.locator('[data-panel="historical"]')
        live_panel = page.locator('[data-panel="live"]')
        hist_iframe = hist_panel.locator("iframe.rv-widget")
        live_iframe = live_panel.locator("iframe.rv-widget")
        hist_iframe.wait_for(state="visible", timeout=10000)
        live_iframe.wait_for(state="visible", timeout=10000)

        hist_frame = hist_panel.frame_locator("iframe.rv-widget")
        live_frame = live_panel.frame_locator("iframe.rv-widget")

        push_live({
            "kilde": "system",
            "instans": "inst-stale-53",
            "epoch": "ep-s53",
            "revision": 1,
            "type": "data",
            "data": {"etiket": "LIVE-REV-1", "vaerdi": 111},
        })
        live_frame.locator("#w-etiket", has_text="LIVE-REV-1").wait_for(timeout=10000)
        assert live_iframe.get_attribute("data-widget-projection") == "live"

        # Vent forbi den rigtige 5s-stale-frist uden heartbeat
        live_panel.get_by_test_id("widget-live-stale").wait_for(state="visible", timeout=8500)
        assert live_iframe.get_attribute("data-widget-projection") == "stale"
        assert live_panel.get_by_test_id("widget-projection-label").inner_text().strip() == "Live-projektion (forældet)"
        live_frame.locator("#w-stale-flag", has_text="true").wait_for(timeout=3000)

        # Historisk snapshot er upåvirket af live-kildens stale-tilstand
        assert hist_iframe.get_attribute("data-widget-projection") == "snapshot"
        assert hist_panel.get_by_test_id("widget-projection-label").inner_text().strip() == "Historisk snapshot"
        assert hist_panel.get_by_test_id("widget-live-stale").count() == 0
        assert hist_frame.locator("#w-stale-flag").inner_text() == "false"
        assert hist_frame.locator("#w-etiket").inner_text() == "SNAPSHOT-V0"

        # Heartbeat for samme revision gør live-projektionen frisk igen; rev 2 opdaterer værdien
        push_live({
            "kilde": "system",
            "instans": "inst-stale-53",
            "epoch": "ep-s53",
            "revision": 1,
            "type": "heartbeat",
        })
        live_panel.get_by_test_id("widget-live-stale").wait_for(state="detached", timeout=5000)
        live_frame.locator("#w-stale-flag", has_text="false").wait_for(timeout=5000)
        assert live_iframe.get_attribute("data-widget-projection") == "live"
        assert live_panel.get_by_test_id("widget-projection-label").inner_text().strip() == "Live-projektion"

        push_live({
            "kilde": "system",
            "instans": "inst-stale-53",
            "epoch": "ep-s53",
            "revision": 2,
            "type": "data",
            "data": {"etiket": "LIVE-FRISK-2", "vaerdi": 222},
        })
        live_frame.locator("#w-etiket", has_text="LIVE-FRISK-2").wait_for(timeout=5000)
        assert live_frame.locator("#w-vaerdi").inner_text() == "222"
        assert hist_frame.locator("#w-etiket").inner_text() == "SNAPSHOT-V0"
        assert hist_frame.locator("#w-vaerdi").inner_text() == "100"
        assert errors == [], errors
    finally:
        if control_state["loop"] and control_state["queue"]:
            control_state["loop"].call_soon_threadsafe(control_state["queue"].put_nowait, None)
        ctx.close()
        _stop_uvicorn(server, thread)


def test_row53_browser_fail_closed_without_host_csp_negative_control(vite_url, browser):
    """Del 4 (Negativ kontrol i ægte Chromium): uden værtens `frame-src`-CSP-barriere
    forbliver produktionens `WidgetBlock` fail-closed (0 iframes, 0 netværkskald)."""
    hits: list[str] = []
    app = FastAPI()
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

    @app.api_route("/{full_path:path}", methods=["GET", "POST"])
    async def catch_all(full_path: str):
        hits.append(full_path)
        return JSONResponse({"ok": False}, status_code=500)

    server, thread, api_url = _start_uvicorn(app)
    ctx = browser.new_context(viewport={"width": 900, "height": 700})
    try:
        page = ctx.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        q = urllib.parse.urlencode({"case": "widgets", "api": api_url, "token": AUTH_TOKEN})
        page.goto(f"{vite_url}/flade-row53-uden-csp.html?{q}", wait_until="domcontentloaded")
        page.wait_for_function("() => document.body.dataset.klar === '1'", timeout=10000)
        page.wait_for_timeout(200)

        statuses = page.get_by_role("status").all_inner_texts()
        assert statuses == ["Widget er midlertidigt utilgængelig.", "Widget er midlertidigt utilgængelig."]
        assert page.locator("iframe").count() == 0
        assert hits == []
        assert errors == [], errors
    finally:
        ctx.close()
        _stop_uvicorn(server, thread)
