"""Ægte headless Chromium browser-måling for acceptrække 50: «stale data labeled».

Kører hele produktionens levende widget-bro i rigtig Chromium + Vite + FastAPI/uvicorn:
- Serverens `core.services.widget_dokument.pak(..., live=...)` (CSP + `_LIVE_JS_TMPL` + `_live_tag`)
- Klientens `WidgetBlock.tsx` + `widgetBridgeGate.ts` (aktiv værts-`frame-src`-CSP,
  engangstoken-autentificeret `MessageChannel`-håndtryk mod `sandbox="allow-scripts"` `srcdoc`-iframe)
- Klientens `streamWidgetLive` (`widgetLive.ts`) + `observeWidgetFreshness` (`widgetLiveFreshness.ts`)
- Produktionsruten `apps.api.jarvis_api.routes.widgets_live` (inkl. reconnect med
  `epoch` + `siden_revision` der giver `heartbeat` for uændret snapshot).

Beviser i ægte headless Chromium (uden fake timers eller mocks af broen):
1. En levende flade modtager `data` (rev 4), er frisk i både vært og sandkasse, bliver
   «forældet» efter `stale_efter_s` (både værtens `data-widget-projection="stale"` /
   `widget-live-stale` og sandkassens `<html data-jarvis-stale="1">` + abonnent `stale: true`).
   Heartbeats med forkert revision, forkert epoch eller fremmed instans bevarer forældet-mærket.
   Et heartbeat for NETOP den viste revision rydder begge lag og underretter abonnenter (`stale: false`).
2. Et heartbeat for en anden revision efter forældelse holder fladen forældet i begge lag,
   indtil en snapshot-resync `data`-ramme rydder mærket og leverer de nye data.
3. Mod den rigtige `widgets_live`-rute: afbrydelse efter initial `data` rev 1 gør fladen forældet;
   klientens automatiske genforbindelse med `?epoch=...&siden_revision=1` modtager serverens eget
   `heartbeat` for samme revision, som rydder mærket i både vært og sandkasse.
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
from typing import Any

import pytest
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse
from playwright.sync_api import FrameLocator, Page, sync_playwright

from apps.api.jarvis_api.routes import widgets_live as widgets_live_route
from core.services.widget_dokument import pak

DESK_DIR = Path(__file__).resolve().parent.parent / "apps" / "jarvis-desk"
TEST_TOKEN = "row50-browser-test-token"  # pragma: allowlist secret

WIDGET_FRAGMENT = """
<div id="panel" style="padding:8px;">
  <div id="status">init</div>
  <div id="rev">-1</div>
  <div id="val"></div>
  <div id="attr">0</div>
  <pre id="log">[]</pre>
</div>
<script>
(function () {
  var log = [];
  function syncAttr() {
    var el = document.getElementById('attr');
    if (el) el.textContent = document.documentElement.hasAttribute('data-jarvis-stale') ? '1' : '0';
  }
  window.jarvis.live.abonner(function (s) {
    var label = s.data && typeof s.data === 'object' ? (s.data.label || '') : '';
    log.push({
      stale: Boolean(s.stale),
      revision: Number(s.revision),
      label: String(label),
      erStale: Boolean(window.jarvis.live.erStale()),
    });
    document.getElementById('status').textContent = s.stale ? 'stale' : 'fresh';
    document.getElementById('rev').textContent = String(s.revision);
    document.getElementById('val').textContent = String(label);
    document.getElementById('log').textContent = JSON.stringify(log);
    syncAttr();
  });
  new MutationObserver(syncAttr).observe(document.documentElement, {
    attributes: true,
    attributeFilter: ['data-jarvis-stale'],
  });
  syncAttr();
})();
</script>
""".strip()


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


def _stop_uvicorn(server: uvicorn.Server, thread: threading.Thread) -> None:
    server.should_exit = True
    thread.join(timeout=5)


@pytest.fixture(scope="module")
def vite_url(tmp_path_factory):
    vite_bin = DESK_DIR / "node_modules" / ".bin" / "vite"
    if not vite_bin.exists():
        pytest.skip("apps/jarvis-desk/node_modules/.bin/vite mangler")
    tmp_dir = tmp_path_factory.mktemp("vite_row50")
    cache_dir = (tmp_dir / "vite-cache").as_posix()
    cfg_path = tmp_dir / "vite.row50.config.mjs"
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
                with urllib.request.urlopen(f"{base}/widget-live-proeve.html", timeout=1.0) as r:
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


class _ControlledLiveApi:
    """FastAPI-server med pakket live-widget og en trådsikker kontrollerbar SSE-strøm."""

    def __init__(self, *, attachment_id: str, instans: str, stale_efter_s: int = 5) -> None:
        self.attachment_id = attachment_id
        self.instans = instans
        self.html = pak(
            WIDGET_FRAGMENT,
            titel="Række 50 Live-flade",
            live={"kilde": "system", "instans": instans, "stale_efter_s": stale_efter_s},
        )
        self.connected = threading.Event()
        self.requests: list[dict[str, str]] = []
        self._loop: asyncio.AbstractEventLoop | None = None
        self._queue: asyncio.Queue[str | None] | None = None
        self._app = self._build_app()
        self._server, self._thread, self.base_url = _start_uvicorn(self._app)

    def _build_app(self) -> FastAPI:
        app = FastAPI()
        app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_methods=["*"],
            allow_headers=["*"],
        )
        outer = self

        @app.get("/attachments/media/{att_id}")
        async def get_attachment(att_id: str, request: Request):
            if request.headers.get("authorization") != f"Bearer {TEST_TOKEN}":
                raise HTTPException(status_code=401, detail="missing auth")
            if att_id != outer.attachment_id:
                raise HTTPException(status_code=404, detail="unknown attachment")
            return HTMLResponse(outer.html)

        @app.get("/widgets/live/{kilde}")
        async def live_stream(kilde: str, request: Request):
            if request.headers.get("authorization") != f"Bearer {TEST_TOKEN}":
                raise HTTPException(status_code=401, detail="missing auth")
            outer.requests.append({
                "kilde": kilde,
                "instans": request.query_params.get("instans", ""),
                "attachment": request.query_params.get("attachment", ""),
                "epoch": request.query_params.get("epoch", ""),
                "siden_revision": request.query_params.get("siden_revision", ""),
            })
            loop = asyncio.get_running_loop()
            queue: asyncio.Queue[str | None] = asyncio.Queue()
            outer._loop = loop
            outer._queue = queue
            outer.connected.set()

            async def _gen():
                yield ": connected\n\n"
                while True:
                    chunk = await queue.get()
                    if chunk is None:
                        return
                    yield chunk

            return StreamingResponse(
                _gen(),
                media_type="text/event-stream",
                headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
            )

        return app

    def push(self, frame: dict[str, Any]) -> None:
        assert self.connected.wait(timeout=10.0), "SSE-klienten forbandt aldrig"
        assert self._loop is not None and self._queue is not None
        payload = f"data: {json.dumps(frame, ensure_ascii=False)}\n\n"
        self._loop.call_soon_threadsafe(self._queue.put_nowait, payload)

    def close_stream(self) -> None:
        if self._loop is not None and self._queue is not None:
            self._loop.call_soon_threadsafe(self._queue.put_nowait, None)

    def stop(self) -> None:
        self.close_stream()
        _stop_uvicorn(self._server, self._thread)


def _open_widget(page: Page, vite_url: str, api_url: str, attachment_id: str) -> FrameLocator:
    qs = urllib.parse.urlencode({
        "api": api_url,
        "token": TEST_TOKEN,
        "attachment": attachment_id,
    })
    page.goto(f"{vite_url}/widget-live-proeve.html?{qs}", wait_until="domcontentloaded")
    page.wait_for_function("() => document.body.dataset.klar === '1'", timeout=10_000)
    page.locator("iframe.rv-widget").wait_for(state="visible", timeout=10_000)
    frame = page.frame_locator("iframe.rv-widget")
    frame.locator("#status").wait_for(state="visible", timeout=10_000)
    return frame


def _read_sandbox_log(frame: FrameLocator) -> list[dict[str, Any]]:
    raw = frame.locator("#log").inner_text(timeout=5_000)
    return json.loads(raw)


def _wait_sandbox_state(frame: FrameLocator, *, status: str, attr: str, timeout_s: float = 12.0) -> None:
    deadline = time.monotonic() + timeout_s
    last = None
    while time.monotonic() < deadline:
        st = frame.locator("#status").inner_text()
        at = frame.locator("#attr").inner_text()
        html_attr = frame.locator("html").get_attribute("data-jarvis-stale")
        last = (st, at, html_attr)
        expected_html_attr = "1" if attr == "1" else None
        if st == status and at == attr and html_attr == expected_html_attr:
            return
        time.sleep(0.1)
    raise AssertionError(f"Sandkassen nåede ikke status={status!r}, attr={attr!r} — sidste={last!r}")


def _wait_host_stale(page: Page, *, stale: bool, timeout_s: float = 12.0) -> None:
    expected_proj = "stale" if stale else "live"
    page.wait_for_function(
        """([proj, wantBanner]) => {
            const ifr = document.querySelector('iframe.rv-widget');
            if (!ifr || ifr.dataset.widgetProjection !== proj) return false;
            const banner = document.querySelector('[data-testid="widget-live-stale"]');
            return wantBanner ? Boolean(banner && banner.textContent.includes('forældede')) : !banner;
        }""",
        arg=[expected_proj, stale],
        timeout=int(timeout_s * 1000),
    )


def test_row50_stale_og_heartbeat_for_samme_revision_rydder_maerke_i_browser(vite_url, browser):
    """Række 50 i rigtig headless Chromium:
    data rev 4 -> frisk -> 5 s tavshed -> forældet i vært + sandkasse ->
    forkerte heartbeats (anden rev / anden epoch / fremmed instans) bevarer forældet ->
    heartbeat for NETOP rev 4 rydder mærket i både vært og sandkasse og underretter abonnenter."""
    api = _ControlledLiveApi(attachment_id="w50-heartbeat", instans="inst-50-a", stale_efter_s=5)
    errors: list[str] = []
    ctx = browser.new_context(viewport={"width": 1024, "height": 768})
    try:
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)

        frame = _open_widget(page, vite_url, api.base_url, "w50-heartbeat")
        assert api.connected.wait(timeout=10.0)

        # 1) Lever initial live-data (rev 4) gennem den levende bro
        api.push({
            "kilde": "system",
            "instans": "inst-50-a",
            "epoch": "ep-50",
            "type": "data",
            "revision": 4,
            "data": {"load1": 0.42, "label": "maaling-v4"},
        })

        _wait_host_stale(page, stale=False)
        _wait_sandbox_state(frame, status="fresh", attr="0")
        assert frame.locator("#rev").inner_text() == "4"
        assert frame.locator("#val").inner_text() == "maaling-v4"
        assert _read_sandbox_log(frame) == [
            {"stale": False, "revision": 4, "label": "maaling-v4", "erStale": False}
        ]

        # 2) Tavshed forbi stale_efter_s=5s i ægte Chromium-tid -> forældet i både vært og sandkasse
        _wait_host_stale(page, stale=True, timeout_s=10.0)
        _wait_sandbox_state(frame, status="stale", attr="1", timeout_s=10.0)
        assert page.locator('[data-testid="widget-live-stale"]').inner_text().strip() == "Data kan være forældede"
        assert frame.locator("#rev").inner_text() == "4"
        assert frame.locator("#val").inner_text() == "maaling-v4"
        assert _read_sandbox_log(frame) == [
            {"stale": False, "revision": 4, "label": "maaling-v4", "erStale": False},
            {"stale": True, "revision": 4, "label": "maaling-v4", "erStale": True},
        ]

        # 3) Negative kontroller: heartbeats for forkert revision, forkert epoch og fremmed instans
        #    MÅ IKKE rydde forældet-mærket i hverken vært eller sandkasse.
        api.push({
            "kilde": "system",
            "instans": "inst-50-a",
            "epoch": "ep-50",
            "type": "heartbeat",
            "revision": 7,
        })
        api.push({
            "kilde": "system",
            "instans": "inst-50-a",
            "epoch": "ep-fremmed",
            "type": "heartbeat",
            "revision": 4,
        })
        api.push({
            "kilde": "system",
            "instans": "inst-fremmed",
            "epoch": "ep-50",
            "type": "heartbeat",
            "revision": 4,
        })
        time.sleep(0.5)
        assert page.locator("iframe.rv-widget").get_attribute("data-widget-projection") == "stale"
        assert page.locator('[data-testid="widget-live-stale"]').is_visible()
        assert frame.locator("html").get_attribute("data-jarvis-stale") == "1"
        assert frame.locator("#status").inner_text() == "stale"
        assert len(_read_sandbox_log(frame)) == 2

        # 4) Positiv kontrol: heartbeat for NETOP den viste revision (rev 4, samme epoch & instans)
        #    SKAL rydde både værtens og sandkassens stale-mærke og underrette abonnenter.
        api.push({
            "kilde": "system",
            "instans": "inst-50-a",
            "epoch": "ep-50",
            "type": "heartbeat",
            "revision": 4,
        })
        _wait_host_stale(page, stale=False, timeout_s=5.0)
        _wait_sandbox_state(frame, status="fresh", attr="0", timeout_s=5.0)
        assert frame.locator("#rev").inner_text() == "4"
        assert frame.locator("#val").inner_text() == "maaling-v4"
        assert _read_sandbox_log(frame) == [
            {"stale": False, "revision": 4, "label": "maaling-v4", "erStale": False},
            {"stale": True, "revision": 4, "label": "maaling-v4", "erStale": True},
            {"stale": False, "revision": 4, "label": "maaling-v4", "erStale": False},
        ]
        assert errors == [], f"uventede browserfejl: {errors}"
    finally:
        ctx.close()
        api.stop()


def test_row50_heartbeat_for_anden_revision_forbliver_stale_indtil_snapshot_resync_i_browser(vite_url, browser):
    """Række 50 i rigtig headless Chromium: hvis kilden er rykket videre (heartbeat rev 7 mens
    fladen viser rev 4), forbliver fladen mærket forældet indtil snapshot-resync (data rev 7)."""
    api = _ControlledLiveApi(attachment_id="w50-resync", instans="inst-50-b", stale_efter_s=5)
    errors: list[str] = []
    ctx = browser.new_context(viewport={"width": 1024, "height": 768})
    try:
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)

        frame = _open_widget(page, vite_url, api.base_url, "w50-resync")
        assert api.connected.wait(timeout=10.0)

        api.push({
            "kilde": "system",
            "instans": "inst-50-b",
            "epoch": "ep-resync",
            "type": "data",
            "revision": 4,
            "data": {"label": "gammel-v4"},
        })
        _wait_host_stale(page, stale=False)
        _wait_sandbox_state(frame, status="fresh", attr="0")

        # Lad fladen udløbe til forældet
        _wait_host_stale(page, stale=True, timeout_s=10.0)
        _wait_sandbox_state(frame, status="stale", attr="1", timeout_s=10.0)

        # Heartbeat for en nyere revision (7 != 4) må IKKE rense mærket
        api.push({
            "kilde": "system",
            "instans": "inst-50-b",
            "epoch": "ep-resync",
            "type": "heartbeat",
            "revision": 7,
        })
        time.sleep(0.4)
        assert page.locator("iframe.rv-widget").get_attribute("data-widget-projection") == "stale"
        assert frame.locator("html").get_attribute("data-jarvis-stale") == "1"

        # Først når snapshot-resync leverer de faktiske data for rev 7, bliver fladen frisk
        api.push({
            "kilde": "system",
            "instans": "inst-50-b",
            "epoch": "ep-resync",
            "type": "data",
            "revision": 7,
            "data": {"label": "frisk-v7"},
        })
        _wait_host_stale(page, stale=False, timeout_s=5.0)
        _wait_sandbox_state(frame, status="fresh", attr="0", timeout_s=5.0)
        assert frame.locator("#rev").inner_text() == "7"
        assert frame.locator("#val").inner_text() == "frisk-v7"
        assert _read_sandbox_log(frame) == [
            {"stale": False, "revision": 4, "label": "gammel-v4", "erStale": False},
            {"stale": True, "revision": 4, "label": "gammel-v4", "erStale": True},
            {"stale": False, "revision": 7, "label": "frisk-v7", "erStale": False},
        ]
        assert errors == [], f"uventede browserfejl: {errors}"
    finally:
        ctx.close()
        api.stop()


def test_row50_rigtig_widgets_live_rute_genforbindelse_heartbeat_rydder_stale_i_browser(
    vite_url, browser, monkeypatch
):
    """Række 50 ende-til-ende mod den RIGTIGE `apps.api.jarvis_api.routes.widgets_live`-rute:
    første forbindelse leverer `data` rev 1 og afbrydes -> både vært og sandkasse mærker fladen
    forældet -> klientens automatiske reconnect med `?epoch=...&siden_revision=1` modtager
    produktionsrutens eget `heartbeat` for rev 1 -> rydder mærket i både vært og sandkasse."""
    from core.services import widget_live_authority

    monkeypatch.setattr(widgets_live_route, "_require_owner", lambda: None)
    monkeypatch.setattr(widget_live_authority, "enabled", lambda: False)
    monkeypatch.setattr(widgets_live_route, "_REV", {})
    monkeypatch.setattr(widgets_live_route, "_HASH", {})
    monkeypatch.setattr(
        widgets_live_route,
        "_KILDER",
        {
            **widgets_live_route._KILDER,
            "system": lambda: {"tid": "2026-12-18T20:00:00Z", "load1": 0.31, "label": "rigtig-rute-v1"},
        },
    )

    instans = "inst-50-real-route"
    packed_html = pak(
        WIDGET_FRAGMENT,
        titel="Række 50 Rigtig Rute",
        live={"kilde": "system", "instans": instans, "stale_efter_s": 5},
    )

    call_count = 0
    reconnect_seen = threading.Event()
    release_reconnect = threading.Event()
    recorded_frames: list[dict[str, Any]] = []
    reconnect_queries: list[dict[str, str]] = []

    app = FastAPI()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/attachments/media/{att_id}")
    async def get_attachment(att_id: str, request: Request):
        if request.headers.get("authorization") != f"Bearer {TEST_TOKEN}":
            raise HTTPException(status_code=401, detail="missing auth")
        if att_id != "w50-real":
            raise HTTPException(status_code=404, detail="unknown attachment")
        return HTMLResponse(packed_html)

    @app.get("/widgets/live/{kilde}")
    async def proxy_real_widgets_live(
        kilde: str,
        interval_s: int = 5,
        instans: str = "",
        attachment: str = "",
        epoch: str = "",
        siden_revision: int | None = None,
        request: Request = None,
    ):
        nonlocal call_count
        call_count += 1
        nr = call_count
        if nr >= 2:
            reconnect_queries.append({
                "epoch": epoch,
                "siden_revision": "" if siden_revision is None else str(siden_revision),
                "instans": instans,
            })
            reconnect_seen.set()
            await asyncio.to_thread(release_reconnect.wait, 15.0)

        real_resp = await widgets_live_route.widgets_live(
            kilde=kilde,
            interval_s=interval_s,
            instans=instans,
            attachment=attachment,
            epoch=epoch,
            siden_revision=siden_revision,
            request=request,
        )

        async def _observe_and_stream():
            sent = 0
            async for chunk in real_resp.body_iterator:
                text = chunk.decode("utf-8") if isinstance(chunk, (bytes, bytearray)) else str(chunk)
                for line in text.splitlines():
                    if line.startswith("data:"):
                        recorded_frames.append(json.loads(line[5:].strip()))
                yield text
                sent += 1
                # Afbryd første forbindelse efter produktionsrutens første data-ramme
                if nr == 1 and sent >= 1:
                    return

        return StreamingResponse(
            _observe_and_stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
        )

    server, thread, api_url = _start_uvicorn(app)
    errors: list[str] = []
    ctx = browser.new_context(viewport={"width": 1024, "height": 768})
    try:
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)

        frame = _open_widget(page, vite_url, api_url, "w50-real")

        # 1) Produktionsruten leverer data rev 1
        _wait_sandbox_state(frame, status="fresh", attr="0", timeout_s=10.0)
        assert frame.locator("#rev").inner_text() == "1"
        assert frame.locator("#val").inner_text() == "rigtig-rute-v1"

        # 2) Forbindelsen afbrydes efter første ramme; reconnect holdes tilbage til begge lag er forældede
        assert reconnect_seen.wait(timeout=10.0), "streamWidgetLive genforbandt aldrig"
        _wait_host_stale(page, stale=True, timeout_s=10.0)
        _wait_sandbox_state(frame, status="stale", attr="1", timeout_s=10.0)
        assert reconnect_queries[0]["epoch"] == widgets_live_route._EPOCH
        assert reconnect_queries[0]["siden_revision"] == "1"
        assert reconnect_queries[0]["instans"] == instans

        # 3) Slip reconnect igennem til produktionsruten -> den sender selv heartbeat for rev 1
        release_reconnect.set()
        _wait_host_stale(page, stale=False, timeout_s=10.0)
        _wait_sandbox_state(frame, status="fresh", attr="0", timeout_s=10.0)

        # Verificér at produktionsruten rent faktisk sendte data rev 1 efterfulgt af heartbeat rev 1
        assert len(recorded_frames) >= 2
        assert recorded_frames[0]["type"] == "data" and recorded_frames[0]["revision"] == 1
        assert recorded_frames[1]["type"] == "heartbeat" and recorded_frames[1]["revision"] == 1
        assert recorded_frames[1]["epoch"] == widgets_live_route._EPOCH
        assert _read_sandbox_log(frame) == [
            {"stale": False, "revision": 1, "label": "rigtig-rute-v1", "erStale": False},
            {"stale": True, "revision": 1, "label": "rigtig-rute-v1", "erStale": True},
            {"stale": False, "revision": 1, "label": "rigtig-rute-v1", "erStale": False},
        ]
        assert errors == [], f"uventede browserfejl: {errors}"
    finally:
        release_reconnect.set()
        ctx.close()
        _stop_uvicorn(server, thread)
