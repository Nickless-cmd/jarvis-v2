"""Ægte headless Chromium browser-måling for acceptrække 49: «logout/switch stops subscriptions».

Kører produktionens `SettingsProvider` + `WidgetBlock` + `streamWidgetLive` +
`liveSubscriptions` i rigtig headless Chromium mod lokal Vite dev-server og
FastAPI/uvicorn SSE-servere (inkl. den rigtige `widgets_live`-rute).

Beviser i ægte browser (ingen fake timers eller mocks af fetch/SSE/MessageChannel):
1. Logout (`update({ authToken: null })`) aborterer BÅDE `WidgetBlock`'s levende
   SSE-strøm OG et uafhængigt `streamWidgetLive`-abonnement (der ikke afmonteres
   af React), så serveren registrerer disconnect på begge forbindelser (2 -> 0),
   `WidgetBlock` fjerner sin iframe og viser tilbagekaldt-tilstand, og 0
   reconnect-forsøg eller sene rammer forekommer efter logout.
2. Server-skift (`update({ apiBaseUrl: serverB })`) stopper straks alle levende
   abonnementer mod Server A (server_a: 2 -> 0, 0 yderligere requests) og skifter
   `WidgetBlock` til Server B.
3. Token-fornyelse for samme bruger (`whoami` -> samme `user_id`) lader et aktivt
   live-abonnement overleve og modtage næste ramme, mens bruger-skift (`whoami`
   -> ny `user_id`) aborterer det aktive abonnement (server: 1 -> 0, 0 nye
   rammer eller reconnects).
4. Logout mod produktionsruten `apps.api.jarvis_api.routes.widgets_live` med
   `widget_live_authority` aktiveret afbryder forbindelsen og frigiver den
   server-side lease (1 -> 0).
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
TOKEN_U1 = "row49-user-a-token"  # pragma: allowlist secret
TOKEN_U1_RENEWED = "row49-user-a-renewed"  # pragma: allowlist secret
TOKEN_U2 = "row49-user-b-token"  # pragma: allowlist secret

WIDGET_FRAGMENT = """
<div id="panel" style="padding:8px;">
  <div id="rev">-1</div>
  <div id="val">init</div>
</div>
<script>
(function () {
  window.jarvis.live.abonner(function (s) {
    var label = s.data && typeof s.data === 'object' ? (s.data.label || '') : '';
    document.getElementById('rev').textContent = String(s.revision);
    document.getElementById('val').textContent = String(label);
  });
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


def _wait_until(predicate, *, timeout_s: float = 10.0, msg: str = "condition not met") -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.05)
    assert predicate(), msg


@pytest.fixture(scope="module")
def vite_url(tmp_path_factory):
    vite_bin = DESK_DIR / "node_modules" / ".bin" / "vite"
    if not vite_bin.exists():
        pytest.skip("apps/jarvis-desk/node_modules/.bin/vite mangler")
    tmp_dir = tmp_path_factory.mktemp("vite_row49")
    cache_dir = (tmp_dir / "vite-cache").as_posix()
    cfg_path = tmp_dir / "vite.row49.config.mjs"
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
                with urllib.request.urlopen(f"{base}/widget-logout-proeve.html", timeout=1.0) as r:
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


class _TrackedLiveServer:
    """FastAPI-server med /api/whoami, pakket live-widget og sporet SSE-livscyklus."""

    def __init__(
        self,
        *,
        attachment_id: str,
        instans: str,
        tokens: dict[str, dict[str, str]],
        initial_frames: dict[str, dict[str, Any]] | None = None,
    ) -> None:
        self.attachment_id = attachment_id
        self.instans = instans
        self.tokens = tokens
        self.initial_frames = initial_frames or {}
        self.html = pak(
            WIDGET_FRAGMENT,
            titel="Række 49 Live-flade",
            live={"kilde": "system", "instans": instans, "stale_efter_s": 20},
        )
        self._lock = threading.Lock()
        self.active_streams: dict[str, int] = {}
        self.total_connects: list[dict[str, str]] = []
        self.total_disconnects: list[str] = []
        self.whoami_calls: int = 0
        self._loops: dict[str, list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[str | None]]]] = {}
        self._app = self._build_app()
        self._server, self._thread, self.base_url = _start_uvicorn(self._app)

    def active_count(self, kilde: str | None = None) -> int:
        with self._lock:
            if kilde is not None:
                return self.active_streams.get(kilde, 0)
            return sum(self.active_streams.values())

    def push(self, kilde: str, frame: dict[str, Any]) -> None:
        payload = f"data: {json.dumps(frame, ensure_ascii=False)}\n\n"
        with self._lock:
            targets = list(self._loops.get(kilde, []))
        for loop, q in targets:
            loop.call_soon_threadsafe(q.put_nowait, payload)

    def _check_auth(self, request: Request) -> dict[str, str]:
        auth = request.headers.get("authorization", "")
        if not auth.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="missing auth")
        tok = auth.removeprefix("Bearer ").strip()
        ident = self.tokens.get(tok)
        if not ident:
            raise HTTPException(status_code=401, detail="invalid token")
        return ident

    def _build_app(self) -> FastAPI:
        app = FastAPI()
        app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_methods=["*"],
            allow_headers=["*"],
        )
        outer = self

        @app.get("/api/whoami")
        async def whoami(request: Request):
            ident = outer._check_auth(request)
            with outer._lock:
                outer.whoami_calls += 1
            return {
                "user_id": ident["user_id"],
                "canonical_user_id": ident["user_id"],
                "user_display_name": ident["display_name"],
                "role": ident["role"],
            }

        @app.post("/api/auth/renew")
        async def renew_token(request: Request):
            outer._check_auth(request)
            tok = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
            return {"token": tok}

        @app.get("/attachments/media/{att_id}")
        async def get_attachment(att_id: str, request: Request):
            outer._check_auth(request)
            if att_id != outer.attachment_id:
                raise HTTPException(status_code=404, detail="unknown attachment")
            return HTMLResponse(outer.html)

        @app.get("/widgets/live/{kilde}")
        async def live_stream(kilde: str, request: Request):
            ident = outer._check_auth(request)
            instans = request.query_params.get("instans", "")
            loop = asyncio.get_running_loop()
            queue: asyncio.Queue[str | None] = asyncio.Queue()
            entry = (loop, queue)
            with outer._lock:
                outer.total_connects.append({
                    "kilde": kilde,
                    "instans": instans,
                    "user_id": ident["user_id"],
                })
                outer.active_streams[kilde] = outer.active_streams.get(kilde, 0) + 1
                outer._loops.setdefault(kilde, []).append(entry)

            async def _gen():
                try:
                    yield ": connected\n\n"
                    init = outer.initial_frames.get(kilde)
                    if init is not None:
                        yield f"data: {json.dumps(init, ensure_ascii=False)}\n\n"
                    while True:
                        chunk = await queue.get()
                        if chunk is None:
                            return
                        yield chunk
                finally:
                    with outer._lock:
                        outer.active_streams[kilde] = max(0, outer.active_streams.get(kilde, 1) - 1)
                        outer.total_disconnects.append(kilde)
                        lst = outer._loops.get(kilde, [])
                        if entry in lst:
                            lst.remove(entry)

            return StreamingResponse(
                _gen(),
                media_type="text/event-stream",
                headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
            )

        return app

    def close(self) -> None:
        with self._lock:
            for entries in self._loops.values():
                for loop, q in entries:
                    loop.call_soon_threadsafe(q.put_nowait, None)
        _stop_uvicorn(self._server, self._thread)


def _open_proeve(page: Page, vite_url: str, **query: str) -> None:
    qs = urllib.parse.urlencode(query)
    page.goto(f"{vite_url}/widget-logout-proeve.html?{qs}", wait_until="domcontentloaded")
    page.wait_for_function("() => document.body.dataset.klar === '1'", timeout=15_000)


def _wait_iframe_val(page: Page, expected: str, *, timeout_s: float = 10.0) -> FrameLocator:
    page.locator("iframe.rv-widget").wait_for(state="attached", timeout=int(timeout_s * 1000))
    frame = page.frame_locator("iframe.rv-widget")
    _wait_until(
        lambda: frame.locator("#val").count() > 0 and frame.locator("#val").inner_text() == expected,
        timeout_s=timeout_s,
        msg=f"iframe #val nåede aldrig {expected!r}",
    )
    return frame


def test_row49_logout_aborts_live_subscriptions_in_chromium(vite_url: str, browser) -> None:
    """Logout i browseren aborterer både WidgetBlock og et uafhængigt live-abonnement,
    lukker begge SSE-forbindelser på serveren (2 -> 0) og efterlader 0 reconnects."""
    tokens = {
        TOKEN_U1: {"user_id": "u1", "display_name": "Bjørn", "role": "owner"},
    }
    api = _TrackedLiveServer(
        attachment_id="w49-logout",
        instans="inst-49-logout",
        tokens=tokens,
        initial_frames={
            "system": {
                "kilde": "system",
                "instans": "inst-49-logout",
                "epoch": "ep-49",
                "type": "data",
                "revision": 1,
                "data": {"label": "USER-A-SECRET"},
            },
            "agents": {
                "kilde": "agents",
                "instans": "detached-49",
                "epoch": "ep-49",
                "type": "data",
                "revision": 1,
                "data": {"label": "DETACHED-V1"},
            },
        },
    )
    errors: list[str] = []
    ctx = browser.new_context(viewport={"width": 1024, "height": 768})
    try:
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)

        _open_proeve(page, vite_url, api=api.base_url, token=TOKEN_U1, attachment="w49-logout")

        # Vent til auth er klar, begge SSE-streams er aktive på serveren og data er leveret
        _wait_until(lambda: page.get_by_test_id("auth-user").inner_text() == "u1")
        _wait_iframe_val(page, "USER-A-SECRET")
        _wait_until(
            lambda: json.loads(page.get_by_test_id("detached-frames").inner_text())
            == [{"revision": 1, "label": "DETACHED-V1"}]
        )
        _wait_until(lambda: api.active_count() == 2, msg=f"forventede 2 aktive streams, fik {api.active_count()}")
        _wait_until(lambda: page.get_by_test_id("active-count").inner_text() == "2")

        connects_before_logout = len(api.total_connects)

        # Klik Log ud -> SettingsContext.update({ authToken: null }) -> stopAllLiveSubscriptions()
        page.get_by_test_id("btn-logout").click()

        # Begge HTTP/SSE-forbindelser lukkes øjeblikkeligt på serveren (2 -> 0)
        _wait_until(
            lambda: api.active_count() == 0,
            timeout_s=5.0,
            msg=f"aktive SSE-streams efter logout var stadig {api.active_count()}",
        )
        _wait_until(lambda: page.get_by_test_id("active-count").inner_text() == "0")
        _wait_until(lambda: page.get_by_test_id("configured").inner_text() == "0")

        # WidgetBlock har afmonteret iframen og viser tilbagekaldt-tilstand
        _wait_until(lambda: page.locator("iframe.rv-widget").count() == 0)
        assert "Live-fladen er ikke længere tilgængelig." in page.locator("#row49-stage").inner_text()

        # Ingen genforbindelser og ingen sene rammer efter 1.5 s (backoff er 1 s)
        time.sleep(1.5)
        assert api.active_count() == 0
        assert len(api.total_connects) == connects_before_logout
        assert len(api.total_disconnects) == 2
        assert json.loads(page.get_by_test_id("detached-frames").inner_text()) == [
            {"revision": 1, "label": "DETACHED-V1"}
        ]
        assert errors == [], f"uventede browserfejl: {errors}"
    finally:
        ctx.close()
        api.close()


def test_row49_server_switch_stops_old_server_subscriptions_in_chromium(vite_url: str, browser) -> None:
    """Server-skift (`update({ apiBaseUrl: serverB })`) stopper straks alle streams mod
    Server A (2 -> 0, 0 nye requests til Server A) og skifter WidgetBlock til Server B."""
    tokens = {TOKEN_U1: {"user_id": "u1", "display_name": "Bjørn", "role": "owner"}}
    server_a = _TrackedLiveServer(
        attachment_id="w49-srv",
        instans="inst-49-srv-a",
        tokens=tokens,
        initial_frames={
            "system": {
                "kilde": "system",
                "instans": "inst-49-srv-a",
                "epoch": "ep-a",
                "type": "data",
                "revision": 1,
                "data": {"label": "SERVER-A-V1"},
            },
            "agents": {
                "kilde": "agents",
                "instans": "detached-49",
                "epoch": "ep-a",
                "type": "data",
                "revision": 1,
                "data": {"label": "DETACHED-A"},
            },
        },
    )
    server_b = _TrackedLiveServer(
        attachment_id="w49-srv",
        instans="inst-49-srv-b",
        tokens=tokens,
        initial_frames={
            "system": {
                "kilde": "system",
                "instans": "inst-49-srv-b",
                "epoch": "ep-b",
                "type": "data",
                "revision": 1,
                "data": {"label": "SERVER-B-V1"},
            },
        },
    )
    errors: list[str] = []
    ctx = browser.new_context(viewport={"width": 1024, "height": 768})
    try:
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)

        _open_proeve(
            page,
            vite_url,
            api=server_a.base_url,
            apiB=server_b.base_url,
            token=TOKEN_U1,
            attachment="w49-srv",
        )
        _wait_until(lambda: page.get_by_test_id("auth-user").inner_text() == "u1")
        _wait_iframe_val(page, "SERVER-A-V1")
        _wait_until(lambda: server_a.active_count() == 2)
        connects_a_before = len(server_a.total_connects)

        # Skift til Server B
        page.get_by_test_id("btn-switch-server").click()

        # Server A mister øjeblikkeligt begge forbindelser (2 -> 0)
        _wait_until(lambda: server_a.active_count() == 0, timeout_s=5.0)
        # WidgetBlock skifter over til Server B og modtager SERVER-B-V1
        _wait_iframe_val(page, "SERVER-B-V1")
        _wait_until(lambda: server_b.active_count("system") == 1)

        time.sleep(1.5)
        assert server_a.active_count() == 0
        assert len(server_a.total_connects) == connects_a_before
        assert len(server_a.total_disconnects) == 2
        assert errors == [], f"uventede browserfejl: {errors}"
    finally:
        ctx.close()
        server_a.close()
        server_b.close()


def test_row49_user_switch_stops_subscriptions_while_renewal_keeps_them_in_chromium(vite_url: str, browser) -> None:
    """Token-fornyelse for samme bruger (u1 -> u1) bevarer aktivt live-abonnement, mens
    bruger-skift (u1 -> u2 via /api/whoami) aborterer bruger A's abonnement (1 -> 0)."""
    tokens = {
        TOKEN_U1: {"user_id": "u1", "display_name": "Bjørn", "role": "owner"},
        TOKEN_U1_RENEWED: {"user_id": "u1", "display_name": "Bjørn", "role": "owner"},
        TOKEN_U2: {"user_id": "u2", "display_name": "Mikkel", "role": "member"},
    }
    api = _TrackedLiveServer(
        attachment_id="w49-user",
        instans="inst-49-user",
        tokens=tokens,
        initial_frames={
            "agents": {
                "kilde": "agents",
                "instans": "detached-49",
                "epoch": "ep-u",
                "type": "data",
                "revision": 1,
                "data": {"label": "U1-V1"},
            },
        },
    )
    errors: list[str] = []
    ctx = browser.new_context(viewport={"width": 1024, "height": 768})
    try:
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)

        _open_proeve(
            page,
            vite_url,
            api=api.base_url,
            token=TOKEN_U1,
            renewedToken=TOKEN_U1_RENEWED,
            userBToken=TOKEN_U2,
            widget="0",
            detached="1",
        )
        _wait_until(lambda: page.get_by_test_id("auth-user").inner_text() == "u1")
        _wait_until(lambda: api.active_count("agents") == 1)
        _wait_until(
            lambda: json.loads(page.get_by_test_id("detached-frames").inner_text())
            == [{"revision": 1, "label": "U1-V1"}]
        )

        # 1) Token-fornyelse (samme bruger u1) må IKKE afbryde det aktive abonnement
        whoami_calls_before = api.whoami_calls
        page.get_by_test_id("btn-renew-token").click()
        _wait_until(lambda: api.whoami_calls > whoami_calls_before)
        _wait_until(lambda: page.get_by_test_id("auth-user").inner_text() == "u1")
        assert api.active_count("agents") == 1
        api.push(
            "agents",
            {
                "kilde": "agents",
                "instans": "detached-49",
                "epoch": "ep-u",
                "type": "data",
                "revision": 2,
                "data": {"label": "U1-V2"},
            },
        )
        _wait_until(
            lambda: json.loads(page.get_by_test_id("detached-frames").inner_text())
            == [{"revision": 1, "label": "U1-V1"}, {"revision": 2, "label": "U1-V2"}]
        )
        connects_before_switch = len(api.total_connects)

        # 2) Bruger-skift (u1 -> u2): central hook aborterer u1's levende abonnement
        page.get_by_test_id("btn-switch-user").click()
        _wait_until(lambda: page.get_by_test_id("auth-user").inner_text() == "u2")
        _wait_until(lambda: api.active_count("agents") == 0, timeout_s=5.0)
        _wait_until(lambda: page.get_by_test_id("active-count").inner_text() == "0")

        time.sleep(1.5)
        assert api.active_count("agents") == 0
        assert len(api.total_connects) == connects_before_switch
        assert len(api.total_disconnects) == 1
        assert errors == [], f"uventede browserfejl: {errors}"
    finally:
        ctx.close()
        api.close()


def test_row49_logout_releases_real_widgets_live_route_lease_in_chromium(
    vite_url: str, browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mod den rigtige `apps.api.jarvis_api.routes.widgets_live`-rute med aktiveret
    `widget_live_authority`: logout i Chromium afbryder SSE-strømmen og frigiver
    serverens lease (1 -> 0)."""
    from core.services import attachment_authorization, widget_live_authority
    from core.identity import workspace_context

    active_leases: set[str] = set()
    released_leases: list[str] = []

    def _acquire(principal: str, *, capacity: int, per_principal: int) -> str:
        ticket = f"lease-{len(active_leases) + 1}"
        active_leases.add(ticket)
        return ticket

    def _release(ticket: str) -> None:
        if ticket in active_leases:
            active_leases.remove(ticket)
        released_leases.append(ticket)

    monkeypatch.setattr(widgets_live_route, "_require_owner", lambda: None)
    monkeypatch.setattr(widgets_live_route, "_REV", {})
    monkeypatch.setattr(widgets_live_route, "_HASH", {})
    monkeypatch.setattr(widgets_live_route, "_PILOT_REVISIONS", {})
    monkeypatch.setattr(widgets_live_route, "_pilot_system_snapshot", lambda: {"label": "REAL-ROUTE-LEASE"})
    monkeypatch.setattr(widget_live_authority, "enabled", lambda: True)
    monkeypatch.setattr(widget_live_authority, "authorize", lambda *a, **kw: None)
    monkeypatch.setattr(widget_live_authority, "acquire", _acquire)
    monkeypatch.setattr(widget_live_authority, "renew", lambda ticket: ticket in active_leases)
    monkeypatch.setattr(widget_live_authority, "release", _release)
    monkeypatch.setattr(attachment_authorization, "verified_principal", lambda _req: "u1")
    monkeypatch.setattr(workspace_context, "current_workspace_name", lambda: "ws-row49")

    instans = "inst-49-real"
    packed_html = pak(
        WIDGET_FRAGMENT,
        titel="Række 49 Rigtig Rute",
        live={"kilde": "system", "instans": instans, "stale_efter_s": 20},
    )

    connect_count = 0
    app = FastAPI()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/whoami")
    async def whoami(request: Request):
        if request.headers.get("authorization") != f"Bearer {TOKEN_U1}":
            raise HTTPException(status_code=401, detail="missing auth")
        return {"user_id": "u1", "canonical_user_id": "u1", "user_display_name": "Bjørn", "role": "owner"}

    @app.post("/api/auth/renew")
    async def renew_token(request: Request):
        if request.headers.get("authorization") != f"Bearer {TOKEN_U1}":
            raise HTTPException(status_code=401, detail="missing auth")
        return {"token": TOKEN_U1}

    @app.get("/attachments/media/{att_id}")
    async def get_attachment(att_id: str, request: Request):
        if request.headers.get("authorization") != f"Bearer {TOKEN_U1}":
            raise HTTPException(status_code=401, detail="missing auth")
        if att_id != "w49-real":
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
        nonlocal connect_count
        if request.headers.get("authorization") != f"Bearer {TOKEN_U1}":
            raise HTTPException(status_code=401, detail="missing auth")
        connect_count += 1
        return await widgets_live_route.widgets_live(
            kilde=kilde,
            interval_s=interval_s,
            instans=instans,
            attachment=attachment,
            epoch=epoch,
            siden_revision=siden_revision,
            request=request,
        )

    server, thread, api_url = _start_uvicorn(app)
    errors: list[str] = []
    ctx = browser.new_context(viewport={"width": 1024, "height": 768})
    try:
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)

        _open_proeve(
            page,
            vite_url,
            api=api_url,
            token=TOKEN_U1,
            attachment="w49-real",
            widget="1",
            detached="0",
        )
        _wait_until(lambda: page.get_by_test_id("auth-user").inner_text() == "u1")
        _wait_iframe_val(page, "REAL-ROUTE-LEASE")
        assert len(active_leases) == 1
        assert connect_count == 1

        # Logout i Chromium -> produktionsruten afbrydes og frigiver sin lease (1 -> 0)
        page.get_by_test_id("btn-logout").click()
        _wait_until(lambda: len(active_leases) == 0, timeout_s=5.0, msg="lease blev aldrig frigivet ved logout")
        _wait_until(lambda: page.locator("iframe.rv-widget").count() == 0)
        assert released_leases == ["lease-1"]

        time.sleep(1.5)
        assert connect_count == 1
        assert len(active_leases) == 0
        assert errors == [], f"uventede browserfejl: {errors}"
    finally:
        ctx.close()
        _stop_uvicorn(server, thread)
