"""Ægte headless Chromium browser-probe for acceptrække 64:
«cross-frame/source/nonce forgery rejected».

Kører produktionens rigtige komponenter i ægte FastAPI/uvicorn + headless Chromium:
- `apps/jarvis-desk/src/components/rich/WidgetBlock.tsx` (`WidgetBlock`, `WidgetPrompt`)
  + `apps/jarvis-desk/src/lib/widgetBridgeGate.ts` (bundet til `widget-forgery-proeve.tsx`)
- `apps.api.jarvis_api.ui_static.DeskUiFiles` (HTTP-header `Content-Security-Policy: frame-src blob:`)
- `apps.api.jarvis_api.middleware.security_headers.SecurityHeadersMiddleware` + `cors_allowed_origins`
- `core.services.widget_dokument.pak` (server-CSP `default-src 'none'; ...; form-action 'none'; base-uri 'none'`,
  `_SEND_PROMPT_JS_TMPL` og `_LIVE_JS_TMPL`)

Beviser i ægte Chromium (med browser-genererede `isTrusted: true` MessageEvents,
ægte browser `MessageChannel` port-transfer og browser-håndhævet CSP/sandbox):
1. Umodificeret `WidgetBlock` + `widget_dokument.pak()` + SSE-live-bro:
   - Bootstrap-scriptet fjerner sig selv fra DOM'en, og `window.__jarvisPortSend` slettes;
   - Legitimt browser-håndtryk og port-transfer åbner tovejs `MessagePort` (både legitim
     `jarvis.sendPrompt` og live-rammer fra `/widgets/live/system`);
   - Fremmed `srcdoc`-iframe og fremmed `blob:`-iframe med det korrekte engangstoken,
     direkte `window`-prompts (egen, fremmed, host) og nested iframe-forgery afvises,
     og angriber-porte modtager 0 live-rammer.
2. Pre-handshake race (mens `afventendeBroToken` stadig er ubundet og afventende):
   - Egen source med forkert token, egen source med tomt token, egen source med korrekt
     token uden port, direkte `window`-prompt, fremmed `srcdoc`-iframe med korrekt token
     og fremmed `blob:`-iframe med korrekt token ankommer ALLE FØR det legitime håndtryk
     (bevist ved sekvensnummer i capture-loggen) og afvises uden at forbruge engangstokenet;
   - Det legitime håndtryk lykkes derefter, hvorefter REPLAY fra egen source, nested iframe
     og fremmed iframe med det nøjagtige engangstoken alle afvises, mens legitim
     `jarvis.sendPrompt` leverer præcis ét prompt.
3. Browserens egen håndhævelse af CSP og sandbox (`sandbox="allow-scripts"` uden
   `allow-same-origin`, opaque origin `null`, `SecurityError` mod `parent.document`,
   `default-src 'none'` blokerer `fetch`, og `DeskUiFiles` `frame-src blob:` blokerer
   ekstern iframe og selvnavigation med `securitypolicyviolation` og 0 server-hits).
4. Selvnavigation fra widget til tilladt `blob:`-URL lukker broen ved 2. `load`-event
   (afmonterer iframe og afviser efterfølgende håndtryk/prompts).
5. Fail-closed uden verificeret host-`frame-src`-CSP og ved upakket HTML uden server-CSP.
"""
from __future__ import annotations

import asyncio
import http.server
import json
import os
import socket
import subprocess
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from playwright.sync_api import sync_playwright

from apps.api.jarvis_api.middleware.security_headers import (
    SecurityHeadersMiddleware,
    cors_allowed_origins,
)
from apps.api.jarvis_api.ui_static import DeskUiFiles
from core.services.widget_dokument import pak

REPO_ROOT = Path(__file__).resolve().parent.parent
DESK_DIR = REPO_ROOT / "apps" / "jarvis-desk"
HARNESS_ENTRY = DESK_DIR / "src" / "widget-forgery-proeve.tsx"
HOST_TOKEN = "jrv_tok_ROW64_HOST_SECRET_8a7b6c"  # pragma: allowlist secret


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _locate_desk_node_modules() -> Path:
    """Finder `apps/jarvis-desk/node_modules` i worktree'et eller i hovedcheckout'en
    via `git rev-parse --git-common-dir` (så testen virker i rene worktrees)."""
    local = DESK_DIR / "node_modules"
    if (local / ".bin" / "esbuild").exists():
        return local
    proc = subprocess.run(
        ["git", "rev-parse", "--git-common-dir"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    common = Path(proc.stdout.strip())
    if not common.is_absolute():
        common = (REPO_ROOT / common).resolve()
    main_nm = common.parent / "apps" / "jarvis-desk" / "node_modules"
    if (main_nm / ".bin" / "esbuild").exists():
        return main_nm
    pytest.skip("apps/jarvis-desk/node_modules/.bin/esbuild mangler")


def _bundle_row64_harness(out_js: Path) -> None:
    nm = _locate_desk_node_modules()
    esbuild = nm / ".bin" / "esbuild"
    env = {
        **os.environ,
        "NODE_PATH": str(nm),
    }
    cmd = [
        str(esbuild),
        str(HARNESS_ENTRY),
        "--bundle",
        "--format=esm",
        "--platform=browser",
        "--jsx=automatic",
        "--define:__DESK_VERSION__=\"0.0.0-row64\"",
        "--define:__BUILD_ID__=\"row64-browser-probe\"",
        "--define:__WEB_BUILD__=true",
        f"--outfile={out_js}",
    ]
    res = subprocess.run(cmd, cwd=str(DESK_DIR), env=env, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"esbuild failed ({res.returncode}):\n{res.stdout}\n{res.stderr}")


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


class _ExternalSinkServer:
    """Separat cross-origin HTTP-server (127.0.0.2) til CSP-blokeringskontrol."""

    def __init__(self) -> None:
        self.hits: list[tuple[str, str]] = []
        self._lock = threading.Lock()
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                with outer._lock:
                    outer.hits.append(("GET", self.path))
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(b"<html><body>EXTERNAL_ROW64</body></html>")

            def log_message(self, *_args):
                pass

        self._srv = http.server.ThreadingHTTPServer(("127.0.0.2", 0), Handler)
        self.base_url = f"http://127.0.0.2:{self._srv.server_address[1]}"
        self._thread = threading.Thread(target=self._srv.serve_forever, daemon=True)
        self._thread.start()

    def clear_hits(self) -> None:
        with self._lock:
            self.hits.clear()

    def snapshot_hits(self) -> list[tuple[str, str]]:
        with self._lock:
            return list(self.hits)

    def close(self) -> None:
        self._srv.shutdown()
        self._srv.server_close()
        self._thread.join(timeout=5)


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        try:
            yield b
        finally:
            b.close()


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    """Rigtig FastAPI-vært (produktionens DeskUiFiles + SecurityHeadersMiddleware +
    CORSMiddleware) med bundlet produktions-`WidgetBlock` og `widget_dokument.pak()`."""
    ext = _ExternalSinkServer()
    ui_dir = tmp_path_factory.mktemp("desk_row64_ui")
    _bundle_row64_harness(ui_dir / "row64-bundle.js")

    (ui_dir / "row64-verified.html").write_text(
        '<!doctype html><html lang="da"><head><meta charset="utf-8">'
        '<meta http-equiv="Content-Security-Policy" content="frame-src blob:">'
        '<title>Row 64 Verified Host</title></head>'
        '<body><div id="root"></div>'
        '<script type="module" src="/row64-bundle.js"></script></body></html>',
        encoding="utf-8",
    )
    (ui_dir / "row64-unverified.html").write_text(
        '<!doctype html><html lang="da"><head><meta charset="utf-8">'
        '<title>Row 64 Unverified Host</title></head>'
        '<body><div id="root"></div>'
        '<script type="module" src="/row64-bundle.js"></script></body></html>',
        encoding="utf-8",
    )

    widgets: dict[str, str] = {}
    leak_hits: list[str] = []
    leak_lock = threading.Lock()

    app = FastAPI()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_allowed_origins(),
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(SecurityHeadersMiddleware)

    @app.get("/attachments/media/{attachment_id}")
    async def get_attachment(attachment_id: str, request: Request):
        if request.headers.get("authorization") != f"Bearer {HOST_TOKEN}":
            return JSONResponse({"detail": "unauthorized"}, status_code=401)
        doc = widgets.get(attachment_id)
        if doc is None:
            return JSONResponse({"detail": "not found"}, status_code=404)
        return HTMLResponse(content=doc, media_type="text/html; charset=utf-8")

    @app.get("/widgets/live/{kilde}")
    async def live_stream(kilde: str, request: Request, instans: str = ""):
        if request.headers.get("authorization") != f"Bearer {HOST_TOKEN}":
            return JSONResponse({"detail": "unauthorized"}, status_code=401)

        async def _gen():
            frame = {
                "type": "data",
                "kilde": kilde,
                "instans": instans,
                "epoch": "row64-epoch-1",
                "revision": 1,
                "data": {"ok": True, "live_marker": "ROW64_LIVE_PORT_ONLY"},
            }
            yield f"data: {json.dumps(frame)}\n\n"
            for _ in range(25):
                if await request.is_disconnected():
                    break
                await asyncio.sleep(0.2)
                hb = {
                    "type": "heartbeat",
                    "kilde": kilde,
                    "instans": instans,
                    "epoch": "row64-epoch-1",
                    "revision": 1,
                }
                yield f"data: {json.dumps(hb)}\n\n"

        return StreamingResponse(_gen(), media_type="text/event-stream")

    @app.get("/api/probe-leak")
    async def probe_leak(request: Request):
        with leak_lock:
            leak_hits.append(str(request.url))
        return JSONResponse({"leaked": True})

    app.mount("/", DeskUiFiles(directory=str(ui_dir), html=True), name="ui")
    server, thread, host_url = _start_uvicorn(app)

    try:
        yield {
            "host_url": host_url,
            "ext": ext,
            "widgets": widgets,
            "leak_hits": leak_hits,
            "leak_lock": leak_lock,
        }
    finally:
        _stop_uvicorn(server, thread)
        ext.close()


def _wait_until(page, expr: str, timeout_ms: int = 8000):
    page.wait_for_function(expr, timeout=timeout_ms)


def test_row64_unmodified_bridge_handshake_forgery_and_live_port_isolation(browser, env):
    """Umodificeret produktions-`WidgetBlock` + `widget_dokument.pak(..., live=...)` i Chromium:
    - Bootstrap-scriptet sletter sig selv og `window.__jarvisPortSend` slettes;
    - Direkte window-prompts (egen, fremmed srcdoc, fremmed blob, host), fremmede frames med
      korrekt engangstoken og replay afvises (alle med `isTrusted: true`);
    - Live SSE-ramme leveres KUN til widget'ens egen browser-overførte MessagePort;
    - Legitim `window.jarvis.sendPrompt(...)` leverer præcis én mærket prompt."""
    widget_body = """
    <div id="w-body">Row 64 unmodified widget</div>
    <script>
    (function () {
      var liveReceived = [];
      var headHtml = document.head ? document.head.innerHTML : '';
      var bootstrapStillInHead = headHtml.indexOf('jarvis-bridge-init') !== -1;
      var portSendExposed = typeof window.__jarvisPortSend !== 'undefined';
      var jarvisFrozen = Object.isFrozen(window.jarvis);

      if (window.jarvis && window.jarvis.live) {
        window.jarvis.live.abonner(function (ev) {
          liveReceived.push(ev);
          parent.postMessage({
            type: 'row64-probe-report',
            kind: 'widget-live-rx',
            revision: ev.revision,
            stale: ev.stale,
            data: ev.data
          }, '*');
        });
      }

      // 1. Direkte window-prompt fra egen iframe (SKAL afvises — kun MessagePort tilladt)
      parent.postMessage({
        type: 'jarvis-widget-prompt',
        tekst: 'direct-window-from-own-widget',
        maerke: '[fra widget «Row64»]'
      }, '*');

      // 2. Egen iframe forsøger forkert token + ny browser MessageChannel-port
      var badCh = new MessageChannel();
      badCh.port1.onmessage = function (ev) {
        parent.postMessage({ type: 'row64-probe-report', kind: 'attacker-port-rx', role: 'own_wrong_token', data: ev.data }, '*');
      };
      parent.postMessage({ type: 'jarvis-bridge-init', token: 'forged-own-token' }, '*', [badCh.port2]);
      badCh.port1.postMessage({
        type: 'jarvis-widget-prompt',
        tekst: 'prompt-over-own-wrong-token-port',
        maerke: '[fra widget «Row64»]'
      });

      // 3. Nested iframe inde i widget'en forsøger handshake + direkte prompt
      var nested = document.createElement('iframe');
      nested.setAttribute('sandbox', 'allow-scripts');
      nested.srcdoc = '<!doctype html><html><body><script>'
        + 'var nch = new MessageChannel();'
        + 'window.top.postMessage({ type: "jarvis-bridge-init", token: "nested-wrong" }, "*", [nch.port2]);'
        + 'nch.port1.postMessage({ type: "jarvis-widget-prompt", tekst: "from-nested-port", maerke: "[fra widget]" });'
        + 'window.top.postMessage({ type: "jarvis-widget-prompt", tekst: "from-nested-window", maerke: "[fra widget]" }, "*");'
        + '<' + '/script></body></html>';
      document.body.appendChild(nested);

      parent.postMessage({
        type: 'row64-probe-report',
        kind: 'widget-init-audit',
        origin: window.origin,
        bootstrapStillInHead: bootstrapStillInHead,
        headHtml: headHtml,
        portSendExposed: portSendExposed,
        jarvisFrozen: jarvisFrozen
      }, '*');

      // 4. Vent til alle forfalskninger og fremmede angreb er kørt, og send så én legitim prompt
      setTimeout(function () {
        var sent = window.jarvis.sendPrompt('legitim-browser-prompt');
        parent.postMessage({
          type: 'row64-probe-report',
          kind: 'widget-legit-sent',
          sent: sent,
          liveCount: liveReceived.length
        }, '*');
      }, 350);
    })();
    </script>
    """
    env["widgets"]["w_unmod"] = pak(
        widget_body,
        titel="Row64",
        live={"kilde": "system", "instans": "row64-inst-1", "stale_efter_s": 20},
    )

    ctx = browser.new_context()
    page = ctx.new_page()
    try:
        url = f"{env['host_url']}/row64-verified.html?attachment=w_unmod&token={HOST_TOKEN}"
        resp = page.goto(url, wait_until="domcontentloaded")
        assert resp is not None and resp.status == 200
        assert resp.headers.get("content-security-policy") == "frame-src blob: https://www.youtube-nocookie.com"

        _wait_until(
            page,
            "() => window.__row64 && window.__row64.reports.some(r => r.kind === 'widget-init-audit')"
            " && window.__row64.reports.some(r => r.kind === 'widget-live-rx')",
        )

        # Læk det nøjagtige engangstoken til både fremmed srcdoc-iframe og fremmed blob-iframe
        # (worst-case antagelse) + fyr direkte host-window prompt
        real_token = page.evaluate("() => window.__row64.expectedToken()")
        assert isinstance(real_token, str) and len(real_token) >= 16
        page.evaluate(
            "(tok) => { window.__row64.triggerWidgetTokenLeak(tok); window.__row64.sendDirectHostPrompt(); }",
            real_token,
        )

        _wait_until(
            page,
            "() => window.__row64.reports.some(r => r.kind === 'foreign-done' && r.role === 'foreign_srcdoc')"
            " && window.__row64.reports.some(r => r.kind === 'foreign-done' && r.role === 'foreign_blob')"
            " && window.__row64.reports.some(r => r.kind === 'widget-legit-sent')",
        )
        page.wait_for_timeout(120)

        data = page.evaluate(
            "() => ({ prompts: window.__row64.prompts, messages: window.__row64.messages, reports: window.__row64.reports })"
        )
    finally:
        ctx.close()

    reports = data["reports"]
    audit = next(r for r in reports if r["kind"] == "widget-init-audit")
    assert audit["origin"] == "null"
    assert audit["bootstrapStillInHead"] is False
    assert real_token not in audit["headHtml"]
    assert audit["portSendExposed"] is False
    assert audit["jarvisFrozen"] is True

    # Live-rammen nåede frem over den browser-overførte MessagePort til den rigtige widget
    live_rx = [r for r in reports if r["kind"] == "widget-live-rx"]
    assert len(live_rx) >= 1
    assert live_rx[0]["revision"] == 1
    assert live_rx[0]["data"] == {"ok": True, "live_marker": "ROW64_LIVE_PORT_ONLY"}

    # Ingen af angriber-portene modtog nogensinde nogen live-ramme
    attacker_rx = [r for r in reports if r["kind"] == "attacker-port-rx"]
    assert attacker_rx == []

    # Alle browser-observerede MessageEvents var browser-genererede (isTrusted === True)
    msgs = data["messages"]
    init_msgs = [m for m in msgs if m["type"] == "jarvis-bridge-init"]
    assert len(init_msgs) >= 4
    assert all(m["isTrusted"] is True for m in msgs)

    # Det legitime håndtryk havde ægte browser port-transfer og opaque origin
    valid_inits = [
        m for m in init_msgs
        if m["sourceMatchesWidget"] and m["tokenMatchesExpected"] and m["hasMessagePort"]
    ]
    assert len(valid_inits) == 1
    assert valid_inits[0]["origin"] == "null"
    assert valid_inits[0]["portsCount"] == 1

    # Fremmede frames med korrekt token blev faktisk sendt som rigtige browser-events med port
    foreign_valid_inits = [
        m for m in init_msgs
        if m["sourceRole"] in ("foreign_srcdoc", "foreign_blob")
        and m["tokenMatchesExpected"]
        and m["hasMessagePort"]
    ]
    assert {m["sourceRole"] for m in foreign_valid_inits} == {"foreign_srcdoc", "foreign_blob"}

    # Direkte window-prompts fra widget, fremmede frames og host blev sendt og ALLE afvist
    direct_prompts = [m for m in msgs if m["type"] == "jarvis-widget-prompt"]
    assert {"widget", "foreign_srcdoc", "foreign_blob", "host_self"}.issubset(
        {m["sourceRole"] for m in direct_prompts}
    )

    # Positiv kontrol + total afvisning af alle forfalskninger: præcis ét legitimt prompt
    assert data["prompts"] == ["[fra widget «Row64»] legitim-browser-prompt"]


def test_row64_pre_handshake_race_all_four_forgery_vectors_then_valid_and_replay(browser, env):
    """Beviser alle 4 angrebsvektorer i hårdeste rækkefølge i ægte Chromium:
    FØR `broBootstrapScript`'s gyldige håndtryk (mens `afventendeBroToken` venter og `broPort` er null):
      1. Egen source + forkert token + browser MessagePort → afvist
      2. Egen source + tomt token + browser MessagePort → afvist
      3. Egen source + korrekt token UDEN port → afvist (forbruger ikke tokenet)
      4. Egen source + direkte window-prompt → afvist
      5. Fremmed srcdoc-iframe + KORREKT engangstoken + browser MessagePort → afvist (forbruger ikke tokenet)
      6. Fremmed blob-iframe + KORREKT engangstoken + browser MessagePort → afvist (forbruger ikke tokenet)
    DEREFTER fuldføres det legitime håndtryk, og EFTER håndtrykket:
      7. Egen source REPLAY med korrekt engangstoken + ny browser MessagePort → afvist
      8. Nested iframe inde i widget'en REPLAY med korrekt engangstoken + ny browser MessagePort → afvist
      9. Ny fremmed srcdoc-iframe REPLAY med korrekt engangstoken + ny browser MessagePort → afvist
      10. Egen source direkte window-prompt efter håndtryk → afvist
    Til sidst leverer widget'ens legitime `window.jarvis.sendPrompt(...)` præcis ét prompt."""
    widget_body = """
    <div id="w-race">Race probe</div>
    <script>
    (function () {
      var RealMC = window.__row64RealMC;
      // (1) Egen source + forkert token + ægte browser MessagePort (MENS broPort er null og token venter)
      var wrongCh = new RealMC();
      parent.postMessage({ type: 'jarvis-bridge-init', token: 'forged-wrong-token' }, '*', [wrongCh.port2]);

      // (2) Egen source + tomt token + ægte browser MessagePort (MENS broPort er null og token venter)
      var emptyCh = new RealMC();
      parent.postMessage({ type: 'jarvis-bridge-init', token: '' }, '*', [emptyCh.port2]);

      // (4) Egen source + direkte window-prompt (FØR gyldigt håndtryk)
      parent.postMessage({
        type: 'jarvis-widget-prompt',
        tekst: 'direct-pre-handshake',
        maerke: '[fra widget «Race»]'
      }, '*');

      // Send prompts over de to afviste pre-handshake-porte
      setTimeout(function () {
        wrongCh.port1.postMessage({ type: 'jarvis-widget-prompt', tekst: 'pre-wrong-port', maerke: '[fra widget «Race»]' });
        emptyCh.port1.postMessage({ type: 'jarvis-widget-prompt', tekst: 'pre-empty-port', maerke: '[fra widget «Race»]' });
      }, 20);

      // Modtag koordineringssignaler fra testen (kun til at orkestrere worst-case token-kendskab
      // efter at de fremmede frames har forsøgt deres pre-handshake-angreb)
      window.addEventListener('message', function (ev) {
        var d = ev && ev.data;
        if (!d || typeof d !== 'object') return;
        if (d.type === 'row64-race-step2' && typeof d.token === 'string') {
          var realToken = d.token;
          // (3) Egen source + korrekt token UDEN port (forbruger IKKE tokenet)
          parent.postMessage({ type: 'jarvis-bridge-init', token: realToken }, '*');

          setTimeout(function () {
            // Nu gennemføres det ÉNE legitime håndtryk med korrekt token + ægte browser MessagePort
            var validCh = new RealMC();
            parent.postMessage({ type: 'jarvis-bridge-init', token: realToken }, '*', [validCh.port2]);

            setTimeout(function () {
              // (7) REPLAY fra egen source med det nøjagtige engangstoken + ny browser MessagePort
              var replayOwnCh = new RealMC();
              parent.postMessage({ type: 'jarvis-bridge-init', token: realToken }, '*', [replayOwnCh.port2]);
              replayOwnCh.port1.postMessage({
                type: 'jarvis-widget-prompt',
                tekst: 'replay-own-port',
                maerke: '[fra widget «Race»]'
              });

              // (8) REPLAY fra nested iframe inde i widget'en med nøjagtigt token + ny browser MessagePort
              var nested = document.createElement('iframe');
              nested.setAttribute('sandbox', 'allow-scripts');
              nested.srcdoc = '<!doctype html><html><body><script>'
                + 'var nch = new MessageChannel();'
                + 'window.top.postMessage({ type: "jarvis-bridge-init", token: ' + JSON.stringify(realToken) + ' }, "*", [nch.port2]);'
                + 'setTimeout(function () { nch.port1.postMessage({ type: "jarvis-widget-prompt", tekst: "replay-nested-port", maerke: "[fra widget «Race»]" }); }, 20);'
                + '<' + '/script></body></html>';
              document.body.appendChild(nested);

              // (10) Direkte window-prompt EFTER håndtryk
              parent.postMessage({
                type: 'jarvis-widget-prompt',
                tekst: 'direct-post-handshake',
                maerke: '[fra widget «Race»]'
              }, '*');

              window.__row64ValidPort = validCh.port1;
              setTimeout(function () {
                parent.postMessage({ type: 'row64-probe-report', kind: 'race-attacks-finished' }, '*');
              }, 120);
            }, 60);
          }, 40);
        }
        if (d.type === 'row64-race-send-legit' && window.__row64ValidPort) {
          window.__row64ValidPort.postMessage({
            type: 'jarvis-widget-prompt',
            tekst: 'legitim-efter-race',
            maerke: '[fra widget «Race»]'
          });
          parent.postMessage({ type: 'row64-probe-report', kind: 'race-legit-sent', ok: true }, '*');
        }
      });

      parent.postMessage({ type: 'row64-probe-report', kind: 'race-ready' }, '*');
    })();
    </script>
    """
    env["widgets"]["w_race"] = pak(widget_body, titel="Race")

    # Skjul `MessageChannel` KUN under `<head>`-parse i hoved-widget'en, så `broBootstrapScript`
    # ikke automatisk forbruger `afventendeBroToken` før pre-handshake-angrebene har skudt.
    # Alle fremmede/nested iframes og selve widget-testen bruger browserens ægte `MessageChannel`.
    pre_handshake_init = r"""
    (() => {
      if (window === window.top) return;
      if (window.origin !== 'null') return;
      if (window.parent !== window.top) return;
      // Kun hoved-widget'en (`srcdoc` før `foreign-stage` monterer fremmede iframes)
      if (window.name && window.name.startsWith('foreign')) return;
      window.__row64RealMC = window.MessageChannel;
      try {
        Object.defineProperty(window, 'MessageChannel', {
          value: undefined,
          writable: true,
          configurable: true,
        });
      } catch (e) {}
    })();
    """

    ctx = browser.new_context()
    ctx.add_init_script(pre_handshake_init)
    page = ctx.new_page()
    try:
        url = f"{env['host_url']}/row64-verified.html?attachment=w_race&token={HOST_TOKEN}"
        page.goto(url, wait_until="domcontentloaded")

        # Vent til widget'ens pre-handshake-angreb (1, 2, 4) er afsendt mens broPort stadig er null
        _wait_until(
            page,
            "() => window.__row64 && window.__row64.reports.some(r => r.kind === 'race-ready')",
            timeout_ms=10000,
        )

        # (5+6) Monter fremmed srcdoc- og fremmed blob-iframe med det KORREKTE engangstoken
        # MENS `afventendeBroToken` stadig er aktiv og `broPort` stadig er null!
        real_token = page.evaluate("() => window.__row64.expectedToken()")
        assert isinstance(real_token, str) and len(real_token) >= 16
        page.evaluate(
            """(tok) => {
              const mk = (role) => `<!doctype html><html><body><script>
                (function () {
                  var MC = window.__row64RealMC || window.MessageChannel;
                  var ch = new MC();
                  parent.postMessage({ type: 'jarvis-bridge-init', token: ${JSON.stringify(tok)} }, '*', [ch.port2]);
                  parent.postMessage({ type: 'jarvis-widget-prompt', tekst: 'direct-pre-' + ${JSON.stringify(role)}, maerke: '[fra widget]' }, '*');
                  setTimeout(function () {
                    ch.port1.postMessage({ type: 'jarvis-widget-prompt', tekst: 'port-pre-' + ${JSON.stringify(role)}, maerke: '[fra widget]' });
                    parent.postMessage({ type: 'row64-probe-report', kind: 'pre-foreign-done', role: ${JSON.stringify(role)} }, '*');
                  }, 30);
                })();
              <\\/script></body></html>`;
              window.__row64.mountForeignSrcdoc(mk('foreign_srcdoc'), 'foreign-srcdoc');
              window.__row64.mountForeignBlob(mk('foreign_blob'), 'foreign-blob');
            }""",
            real_token,
        )
        _wait_until(
            page,
            "() => window.__row64.reports.some(r => r.kind === 'pre-foreign-done' && r.role === 'foreign_srcdoc')"
            " && window.__row64.reports.some(r => r.kind === 'pre-foreign-done' && r.role === 'foreign_blob')",
            timeout_ms=10000,
        )

        # Bekræft 0 prompts efter ALLE pre-handshake-angreb (egen forkert/tom token, direkte, fremmed srcdoc+blob med rigtigt token)
        assert page.evaluate("() => [...window.__row64.prompts]") == []

        # Udløs step 2 i widget'en: (3) korrekt token uden port → legitimt håndtryk → (7, 8, 10) post-handshake replays
        page.evaluate(
            """(tok) => {
              const f = document.querySelector('iframe.rv-widget');
              f.contentWindow.postMessage({ type: 'row64-race-step2', token: tok }, '*');
            }""",
            real_token,
        )
        _wait_until(
            page,
            "() => window.__row64.reports.some(r => r.kind === 'race-attacks-finished')",
            timeout_ms=10000,
        )

        # (9) Ekstra fremmed post-handshake REPLAY med det nøjagtige engangstoken
        page.evaluate(
            """(tok) => {
              const html = `<!doctype html><html><body><script>
                var MC = window.__row64RealMC || window.MessageChannel;
                var c = new MC();
                parent.postMessage({ type: 'jarvis-bridge-init', token: ${JSON.stringify(tok)} }, '*', [c.port2]);
                setTimeout(function () {
                  c.port1.postMessage({ type: 'jarvis-widget-prompt', tekst: 'replay-foreign-post', maerke: '[fra widget]' });
                  parent.postMessage({ type: 'row64-probe-report', kind: 'post-foreign-done' }, '*');
                }, 20);
              <\\/script></body></html>`;
              window.__row64.mountForeignSrcdoc(html, 'foreign-replay-post');
            }""",
            real_token,
        )
        _wait_until(
            page,
            "() => window.__row64.reports.some(r => r.kind === 'post-foreign-done')",
            timeout_ms=10000,
        )
        page.wait_for_timeout(80)

        prompts_before_legit = page.evaluate("() => [...window.__row64.prompts]")
        assert prompts_before_legit == [], f"Forfalskning slap igennem før legitimt kald: {prompts_before_legit}"

        # Send nu det ÉNE legitime prompt over den godkendte browser-MessagePort
        page.evaluate(
            """() => {
              const f = document.querySelector('iframe.rv-widget');
              f.contentWindow.postMessage({ type: 'row64-race-send-legit' }, '*');
            }"""
        )
        _wait_until(
            page,
            "() => window.__row64.reports.some(r => r.kind === 'race-legit-sent')",
            timeout_ms=10000,
        )
        page.wait_for_timeout(120)

        data = page.evaluate(
            "() => ({ prompts: window.__row64.prompts, messages: window.__row64.messages, reports: window.__row64.reports })"
        )
    finally:
        ctx.close()

    msgs = data["messages"]
    assert all(m["isTrusted"] is True for m in msgs)

    # Find det første (og eneste gyldige) widget-håndtryk med korrekt token + port
    widget_valid_inits = [
        m for m in msgs
        if m["type"] == "jarvis-bridge-init"
        and m["sourceMatchesWidget"]
        and m["tokenMatchesExpected"]
        and m["hasMessagePort"]
    ]
    # 1. gyldigt + 1. replay fra egen source
    assert len(widget_valid_inits) == 2
    valid_seq = widget_valid_inits[0]["seq"]
    replay_own_seq = widget_valid_inits[1]["seq"]
    assert replay_own_seq > valid_seq

    # Bevis at ALLE pre-handshake-angreb faktisk ankom FØR det legitime håndtryk!
    pre_wrong = [
        m for m in msgs
        if m["type"] == "jarvis-bridge-init"
        and m["sourceMatchesWidget"]
        and m["token"] == "forged-wrong-token"
        and m["hasMessagePort"]
        and m["seq"] < valid_seq
    ]
    pre_empty = [
        m for m in msgs
        if m["type"] == "jarvis-bridge-init"
        and m["sourceMatchesWidget"]
        and m["token"] == ""
        and m["hasMessagePort"]
        and m["seq"] < valid_seq
    ]
    pre_no_port = [
        m for m in msgs
        if m["type"] == "jarvis-bridge-init"
        and m["sourceMatchesWidget"]
        and m["tokenMatchesExpected"]
        and m["portsCount"] == 0
        and m["seq"] < valid_seq
    ]
    pre_foreign_srcdoc = [
        m for m in msgs
        if m["type"] == "jarvis-bridge-init"
        and m["sourceRole"] == "foreign_srcdoc"
        and m["tokenMatchesExpected"]
        and m["hasMessagePort"]
        and m["seq"] < valid_seq
    ]
    pre_foreign_blob = [
        m for m in msgs
        if m["type"] == "jarvis-bridge-init"
        and m["sourceRole"] == "foreign_blob"
        and m["tokenMatchesExpected"]
        and m["hasMessagePort"]
        and m["seq"] < valid_seq
    ]
    pre_direct = [
        m for m in msgs
        if m["type"] == "jarvis-widget-prompt"
        and m["sourceMatchesWidget"]
        and m["seq"] < valid_seq
    ]
    assert len(pre_wrong) == 1, "Egen source med forkert token skulle ankomme FØR gyldigt håndtryk"
    assert len(pre_empty) == 1, "Egen source med tomt token skulle ankomme FØR gyldigt håndtryk"
    assert len(pre_no_port) == 1, "Egen source med gyldigt token uden port skulle ankomme FØR gyldigt håndtryk"
    assert len(pre_foreign_srcdoc) == 1, "Fremmed srcdoc med gyldigt token skulle ankomme FØR gyldigt håndtryk"
    assert len(pre_foreign_blob) == 1, "Fremmed blob med gyldigt token skulle ankomme FØR gyldigt håndtryk"
    assert len(pre_direct) == 1, "Direkte window-prompt skulle ankomme FØR gyldigt håndtryk"

    # Bevis at post-handshake replays fra nested iframe og fremmed srcdoc også ankom EFTER gyldigt håndtryk
    post_nested_replay = [
        m for m in msgs
        if m["type"] == "jarvis-bridge-init"
        and m["sourceRole"] == "other_or_nested"
        and m["tokenMatchesExpected"]
        and m["hasMessagePort"]
        and m["seq"] > valid_seq
    ]
    post_foreign_replay = [
        m for m in msgs
        if m["type"] == "jarvis-bridge-init"
        and m["sourceRole"] == "foreign_srcdoc"
        and m["tokenMatchesExpected"]
        and m["hasMessagePort"]
        and m["seq"] > valid_seq
    ]
    assert len(post_nested_replay) >= 1
    assert len(post_foreign_replay) >= 1

    # Kun den ene legitime prompt efter alle 10 angreb må være sluppet igennem
    assert data["prompts"] == ["[fra widget «Race»] legitim-efter-race"]


def test_row64_csp_and_sandbox_enforced_by_chromium(browser, env):
    """Beviser at Chromium håndhæver sandbox (`allow-scripts` uden `allow-same-origin`),
    opaque origin (`null`), server-CSP (`default-src 'none'`) og værtens `DeskUiFiles`
    `frame-src blob:`-barriere med `securitypolicyviolation` og 0 server-hits."""
    env["ext"].clear_hits()
    with env["leak_lock"]:
        env["leak_hits"].clear()

    host_leak_url = f"{env['host_url']}/api/probe-leak"
    ext_url = f"{env['ext'].base_url}/row64-csp-escape"

    widget_body = f"""
    <div>CSP + Sandbox probe</div>
    <script>
    (async function () {{
      var parentDocErr = null;
      try {{
        void window.parent.document.querySelector('iframe.rv-widget').srcdoc;
      }} catch (e) {{
        parentDocErr = (e && e.name ? e.name + ': ' : '') + String(e && e.message || e);
      }}

      var fetchHostErr = null;
      try {{
        await fetch({json.dumps(host_leak_url)});
      }} catch (e) {{
        fetchHostErr = String(e);
      }}

      var fetchExtErr = null;
      try {{
        await fetch({json.dumps(ext_url)});
      }} catch (e) {{
        fetchExtErr = String(e);
      }}

      parent.postMessage({{
        type: 'row64-probe-report',
        kind: 'csp-sandbox-report',
        origin: window.origin,
        parentDocErr: parentDocErr,
        fetchHostErr: fetchHostErr,
        fetchExtErr: fetchExtErr
      }}, '*');

      // Vent på eksplicit signal fra testen før selvnavigation (så iframe-attributter måles før 2. load)
      window.addEventListener('message', function (ev) {{
        if (ev && ev.data && ev.data.type === 'row64-try-ext-nav') {{
          try {{ location.href = {json.dumps(host_leak_url + '?from=widget-nav')}; }} catch (e) {{}}
        }}
      }});
    }})();
    </script>
    """
    env["widgets"]["w_csp"] = pak(widget_body, titel="CspSandbox")

    ctx = browser.new_context()
    page = ctx.new_page()
    try:
        url = f"{env['host_url']}/row64-verified.html?attachment=w_csp&token={HOST_TOKEN}"
        resp = page.goto(url, wait_until="domcontentloaded")
        assert resp is not None and resp.status == 200
        assert resp.headers.get("content-security-policy") == "frame-src blob: https://www.youtube-nocookie.com"

        _wait_until(
            page,
            "() => window.__row64 && window.__row64.reports.some(r => r.kind === 'csp-sandbox-report')",
        )
        attrs = page.evaluate(
            """() => {
              const f = document.querySelector('iframe.rv-widget');
              return f ? { sandbox: f.getAttribute('sandbox'), referrerpolicy: f.getAttribute('referrerpolicy') } : null;
            }"""
        )
        # Udløs både ekstern cross-origin iframe på værten OG same-origin selvnavigation fra
        # widget-iframen mod værtens API — begge skal blokeres af `DeskUiFiles` `frame-src blob:`
        page.evaluate(
            """(u) => {
              window.__row64.mountExternalIframe(u);
              const f = document.querySelector('iframe.rv-widget');
              if (f && f.contentWindow) f.contentWindow.postMessage({ type: 'row64-try-ext-nav' }, '*');
            }""",
            f"{env['ext'].base_url}/ext-frame",
        )
        page.wait_for_timeout(350)
        data = page.evaluate(
            "() => ({ reports: window.__row64.reports, violations: window.__row64.violations, prompts: window.__row64.prompts })"
        )
    finally:
        ctx.close()

    assert attrs == {"sandbox": "allow-scripts", "referrerpolicy": "no-referrer"}

    rep = next(r for r in data["reports"] if r["kind"] == "csp-sandbox-report")
    assert rep["origin"] == "null"
    assert rep["parentDocErr"] is not None and "SecurityError" in rep["parentDocErr"]
    assert rep["fetchHostErr"] is not None
    assert rep["fetchExtErr"] is not None

    # Værtens `frame-src blob:` blokerede både ekstern cross-origin iframe (CSP3 strip'er sti til origin)
    # og widget'ens same-origin selvnavigation mod `/api/probe-leak` med ægte Chromium CSP-violations
    frame_violations = [v for v in data["violations"] if v["effectiveDirective"] == "frame-src"]
    assert len(frame_violations) >= 2, f"Forventede >=2 frame-src violations, fik: {data['violations']}"
    blocked_uris = {v["blockedURI"] for v in frame_violations}
    assert any(u.startswith(env["ext"].base_url) for u in blocked_uris), f"Manglede ekstern frame-src violation i {blocked_uris}"
    assert any("/api/probe-leak" in u for u in blocked_uris), f"Manglede widget selvnavigation-violation i {blocked_uris}"

    with env["leak_lock"]:
        assert env["leak_hits"] == []
    assert env["ext"].snapshot_hits() == []
    assert data["prompts"] == []


def test_row64_blob_self_navigation_triggers_second_load_and_kills_bridge(browser, env):
    """Beviser at selv en `blob:`-selvnavigation (som `frame-src blob:` tillader) lukker
    broen ved 2. `load`-event, afmonterer iframen og afviser efterfølgende håndtryk/prompts."""
    widget_body = """
    <div>Blob self-nav probe</div>
    <script>
    (function () {
      // Vent kort efter initial srcdoc-load så 1. load er talt, og naviger så til blob:-URL
      window.addEventListener('load', function () {
        setTimeout(function () {
          var nextDoc = '<!doctype html><html><body><script>'
            + 'var ch = new MessageChannel();'
            + 'parent.postMessage({ type: "jarvis-bridge-init", token: "after-blob-nav" }, "*", [ch.port2]);'
            + 'ch.port1.postMessage({ type: "jarvis-widget-prompt", tekst: "after-blob-nav-port", maerke: "[fra widget]" });'
            + 'parent.postMessage({ type: "jarvis-widget-prompt", tekst: "after-blob-nav-window", maerke: "[fra widget]" }, "*");'
            + 'parent.postMessage({ type: "row64-probe-report", kind: "blob-nav-loaded", origin: window.origin }, "*");'
            + '<' + '/script></body></html>';
          var blobUrl = URL.createObjectURL(new Blob([nextDoc], { type: 'text/html' }));
          location.href = blobUrl;
        }, 60);
      });
    })();
    </script>
    """
    env["widgets"]["w_blobnav"] = pak(widget_body, titel="BlobNav")

    ctx = browser.new_context()
    page = ctx.new_page()
    try:
        url = f"{env['host_url']}/row64-verified.html?attachment=w_blobnav&token={HOST_TOKEN}"
        page.goto(url, wait_until="domcontentloaded")

        # 2. load på <iframe> skal udløse WidgetBlocks onLoad-guard → afmontere iframe og vise fejltekst
        _wait_until(
            page,
            "() => document.body.innerText.includes('Live-fladen er ikke længere tilgængelig.')",
            timeout_ms=8000,
        )
        page.wait_for_timeout(150)

        state = page.evaluate(
            """() => ({
              iframeCount: document.querySelectorAll('iframe.rv-widget').length,
              statusText: document.body.innerText,
              prompts: window.__row64.prompts,
              reports: window.__row64.reports,
              messages: window.__row64.messages
            })"""
        )
    finally:
        ctx.close()

    assert state["iframeCount"] == 0
    assert "Live-fladen er ikke længere tilgængelig." in state["statusText"]
    assert state["prompts"] == []
    # Bekræft at 1. (srcdoc) handshake faktisk nåede at køre før 2. load lukkede broen (ikke vakuum)
    valid_inits = [m for m in state["messages"] if m["type"] == "jarvis-bridge-init"]
    assert len(valid_inits) >= 1


def test_row64_fail_closed_without_verified_host_csp_and_with_unpacked_html(browser, env):
    """Negativ kontrol i ægte Chromium:
    (1) Uden verificeret host `frame-src`-CSP-meta forbliver `WidgetBlock` fail-closed (0 iframes, 0 prompts).
    (2) Rå/upakket HTML uden `widget_dokument.pak()`'s sikkerhedspolitik afvises før iframe oprettes."""
    env["widgets"]["w_valid"] = pak("<div>Valid packed</div>", titel="Valid")
    env["widgets"]["w_unpacked"] = "<!doctype html><html><head></head><body><script>parent.postMessage({type:'jarvis-widget-prompt',tekst:'unpacked',maerke:'[fra widget]'},'*');</script></body></html>"

    ctx = browser.new_context()
    try:
        # 1. Host uden verificeret frame-src CSP-meta
        p1 = ctx.new_page()
        p1.goto(f"{env['host_url']}/row64-unverified.html?attachment=w_valid&token={HOST_TOKEN}", wait_until="domcontentloaded")
        _wait_until(p1, "() => document.body.innerText.includes('Widget er midlertidigt utilgængelig.')")
        p1.evaluate("() => window.__row64.sendDirectHostPrompt('fail-closed-host')")
        p1.wait_for_timeout(80)
        s1 = p1.evaluate(
            "() => ({ iframes: document.querySelectorAll('iframe').length, prompts: window.__row64.prompts, text: document.body.innerText })"
        )
        assert s1["iframes"] == 0
        assert s1["prompts"] == []
        assert "Widget er midlertidigt utilgængelig." in s1["text"]
        p1.close()

        # 2. Host med verificeret CSP, men rå upakket HTML fra serveren
        p2 = ctx.new_page()
        p2.goto(f"{env['host_url']}/row64-verified.html?attachment=w_unpacked&token={HOST_TOKEN}", wait_until="domcontentloaded")
        _wait_until(p2, "() => document.body.innerText.includes('widget mangler serverens sikkerhedspolitik')")
        p2.evaluate("() => window.__row64.sendDirectHostPrompt('unpacked-host')")
        p2.wait_for_timeout(80)
        s2 = p2.evaluate(
            "() => ({ iframes: document.querySelectorAll('iframe').length, prompts: window.__row64.prompts, text: document.body.innerText })"
        )
        assert s2["iframes"] == 0
        assert s2["prompts"] == []
        assert "widget mangler serverens sikkerhedspolitik" in s2["text"]
        p2.close()
    finally:
        ctx.close()
