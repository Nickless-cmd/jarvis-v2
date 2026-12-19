"""Browser-maaling (Chromium) for acceptraekke 10: synlighed paa tvaers af
stream / persistens / reload / share-export / error / log, i begge flagtilstande
af `tool_client_projection_pilot` (OFF = produktionsstandard, ON = pilot).

Rigtig FastAPI/uvicorn + headless Chromium. Siden henter via fetch/EventSource
fra de rigtige routes (`/chat/sessions/{id}`, `/account/export`, `/account/export.zip`)
og fra SSE-frames bygget af produktionens `build_tool_capability_payload`,
`project_visible_trace` og `translate_to_v2`. Chromium laver reload og
download af zip-arkivet; sentinel-tekster tjekkes i DOM'en.
Share: der findes ingen separat delings-route for vaerktoejsresultater; share
dækkes af zip-eksportens download (samme data-bundt som deles).
"""
from __future__ import annotations

import io
import json
import socket
import threading
import time
import zipfile

import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, StreamingResponse
from playwright.sync_api import sync_playwright

from core.runtime import db_core

SENT = "ROW10_SENTINEL_PRIVATE"
REDACTED = "Værktøjsresultatet kan ikke vises sikkert."

PAGE = """<!doctype html><html><body><pre id=out></pre><script>
const SID = new URLSearchParams(location.search).get('sid');
const H = {Authorization: 'Bearer ' + new URLSearchParams(location.search).get('tok')};
const out = {};
async function sse(url){ const r = await fetch(url, {headers: H}); return await r.text(); }
(async () => {
  out.stream = await sse('/t/stream?status=ok');
  out.error = await sse('/t/stream?status=error');
  out.log = await sse('/t/log');
  if (!sessionStorage.getItem('httpStream')) {
    const response = await fetch('/chat/stream', {
      method: 'POST', headers: {...H, 'Content-Type': 'application/json'},
      body: JSON.stringify({session_id: SID, message: 'Test projection'})
    });
    sessionStorage.setItem('httpStream', JSON.stringify({status: response.status, body: await response.text()}));
  }
  out.httpStream = JSON.parse(sessionStorage.getItem('httpStream'));
  out.history = await (await fetch('/chat/sessions/' + SID, {headers: H})).text();
  out.export = await (await fetch('/account/export', {headers: H})).text();
  document.getElementById('out').textContent = JSON.stringify(out);
  document.body.setAttribute('data-ready', '1');
})();
</script></body></html>"""


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def served(isolated_runtime, monkeypatch, tmp_path):
    import os
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or "/home/bs/.cache/ms-playwright")
    from core.services import tool_result_store
    monkeypatch.setattr(tool_result_store, "TOOL_RESULTS_DIR", tmp_path / "tool_results", raising=False)
    (tmp_path / "tool_results").mkdir()
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes.account import router as account_router
    from apps.api.jarvis_api.routes import chat
    from core.identity import user_db
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions, identity_guard
    from core.services.tool_chip_payload import build_tool_capability_payload
    from core.services.visible_runs import _sse
    from core.services.tool_client_projection import project_visible_trace

    monkeypatch.setenv("JARVISX_AUTH_REQUIRED", "1")
    monkeypatch.setenv("JARVISX_AUTH_SECRET", "a" * 64)
    user = user_db.create_user(email="row10@example.test", name="R10", password="password123")
    ctx = set_context(user_id=user["user_id"], workspace_name=user["workspace"], role="owner")
    try:
        db_core.set_runtime_state_value("chat_crypto_v2_write_pilot", True)
        db_core.set_runtime_state_value("routine_classified_source_pilot", False)
        sid = chat_sessions.create_chat_session()["id"]
        chat_sessions.append_chat_message(session_id=sid, role="tool", content=json.dumps({"nested": SENT + "_TOOLROW"}))
        blocks = [{"type": "tool_result", "tool_use_id": "t1", "name": "demo", "content": SENT + "_BLOCK", "is_error": False}]
        chat_sessions.append_chat_message(session_id=sid, role="assistant", content="PUBLIC_MODEL_TEXT",
                                          content_json=json.dumps(blocks))
    finally:
        reset_context(ctx)
    token = issue_token(user_id=user["user_id"], role="owner")["token"]

    # Real HTTP route and projection boundary, with a deterministic upstream
    # visible-run source so no external model or tool can execute.
    async def visible(**kwargs):
        yield _sse("tool_output_delta", {"chunk": SENT + "_HTTP_OUTPUT"})
        yield _sse("trace", {"detail": SENT + "_HTTP_TRACE"})
        yield _sse("error", {"message": SENT + "_HTTP_ERROR"})
        yield _sse("delta", {"delta": "PUBLIC_HTTP_REPLY"})
        yield _sse("done", {"status": "completed"})

    monkeypatch.setattr(chat, "start_visible_run", visible)
    monkeypatch.setattr(identity_guard, "guard_incoming", lambda *args, **kwargs: None)
    app = FastAPI()
    app.middleware("http")(jarvisx_user_routing_middleware)
    app.include_router(account_router)
    app.include_router(chat.router)

    @app.get("/")
    def page():
        return HTMLResponse(PAGE)

    @app.get("/t/stream")
    def stream(status: str = "ok"):
        cap = build_tool_capability_payload(tool="demo", status=status, result_text=SENT + "_" + status.upper())
        return StreamingResponse(iter([_sse("capability", cap)]), media_type="text/event-stream")

    @app.get("/t/log")
    def log():
        trace = {"type": "trace", "detail": SENT + "_TRACE", "args": {"k": SENT + "_ARG"}}
        return StreamingResponse(iter([_sse("trace", project_visible_trace(trace))]), media_type="text/event-stream")

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    t0 = time.monotonic()
    while not server.started and time.monotonic() - t0 < 10:
        time.sleep(0.05)
    assert server.started
    yield f"http://127.0.0.1:{port}/?sid={sid}&tok={token}", f"http://127.0.0.1:{port}", token
    server.should_exit = True
    th.join(timeout=5)


def _measure(url, base, token):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto(url)
            page.wait_for_selector("body[data-ready='1']", timeout=15000)
            first = json.loads(page.inner_text("#out"))
            page.reload()  # reload: historikken hentes igen efter side-reload
            page.wait_for_selector("body[data-ready='1']", timeout=15000)
            after = json.loads(page.inner_text("#out"))
            zres = page.request.get(base + "/account/export.zip", headers={"Authorization": "Bearer " + token})
            assert zres.status == 200
            with zipfile.ZipFile(io.BytesIO(zres.body())) as z:
                zipped = z.read("data.json").decode("utf-8")
        finally:
            browser.close()
    return first, after, zipped


@pytest.mark.parametrize("projection", [False, True])
def test_row10_visibility_in_chromium(served, projection):
    url, base, token = served
    db_core.set_runtime_state_value("tool_client_projection_pilot", projection)
    first, after, zipped = _measure(url, base, token)
    surfaces = {
        "stream": first["stream"], "error": first["error"], "log": first["log"],
        "persist+reload": after["history"], "export": after["export"], "share(zip)": zipped,
    }
    for name, text in surfaces.items():
        assert text, name
        if projection:
            assert SENT not in text, f"{name} laekker ved flag ON"
        elif name in ("stream", "error", "persist+reload"):
            assert SENT in text, f"{name} skulle bevare legacy-adfaerd ved flag OFF"
    if projection:
        assert REDACTED in first["stream"] and REDACTED in first["error"]
        assert REDACTED in after["history"] or "PUBLIC_MODEL_TEXT" in after["history"]
        assert "PUBLIC_MODEL_TEXT" in after["export"] and "PUBLIC_MODEL_TEXT" in zipped
    assert first["httpStream"]["status"] == 200
    wire = first["httpStream"]["body"]
    assert "PUBLIC_HTTP_REPLY" in wire and "event: done" in wire
    for marker in ("_HTTP_OUTPUT", "_HTTP_TRACE", "_HTTP_ERROR"):
        assert (SENT + marker in wire) is not projection
    # reload er stabil: samme historik for og efter reload
    assert first["history"] == after["history"]
