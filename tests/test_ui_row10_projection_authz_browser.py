"""Browser-maaling (Chromium) for acceptraekke 10 — det som
test_ui_row10_projection_visibility_browser.py IKKE daekker:

* de to lazy-expand-ruter for FULDE vaerktoejsresultater
  (`/chat/messages/{id}/tool-result/{tuid}` og `/api/tool-result/{rid}`),
* den autoriserede positive vej (ejeren faar offentlig tekst, aldrig privat
  payload ved flag ON; legacy-indhold ved flag OFF),
* afvisninger: anonym (ingen token) og en anden bruger faar hverken payload
  eller en forskel mellem flagtilstandene (ingen laek via afvisningen),
* afvisningssvarene selv indeholder ikke sentinel-tekster.

Begge flagtilstande af `tool_client_projection_pilot` (OFF = produktion).
"""
from __future__ import annotations

import json
import os
import socket
import threading
import time

import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from playwright.sync_api import sync_playwright

from core.runtime import db_core

SENT = "ROW10_AUTHZ_SENTINEL"

PAGE = """<!doctype html><html><body><pre id=out></pre><script>
const Q = new URLSearchParams(location.search);
async function get(url, tok){
  const h = tok ? {Authorization: 'Bearer ' + tok} : {};
  const r = await fetch(url, {headers: h});
  return {status: r.status, body: await r.text()};
}
(async () => {
  const o = {}, mid = Q.get('mid'), mp = Q.get('mp'), rid = Q.get('rid'), sid = Q.get('sid');
  for (const who of ['owner', 'other', 'anon']) {
    const tok = who === 'anon' ? '' : Q.get(who);
    o[who] = {
      msg: await get('/chat/messages/' + mid + '/tool-result/t1', tok),
      plain: await get('/chat/messages/' + mp + '/tool-result/t1', tok),
      stored: await get('/api/tool-result/' + rid, tok),
      history: await get('/chat/sessions/' + sid, tok),
    };
  }
  document.getElementById('out').textContent = JSON.stringify(o);
  document.body.setAttribute('data-ready', '1');
})();
</script></body></html>"""


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def served(isolated_runtime, monkeypatch, tmp_path):
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH",
                       os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or "/home/bs/.cache/ms-playwright")
    from core.services import tool_result_store
    monkeypatch.setattr(tool_result_store, "TOOL_RESULTS_DIR", tmp_path / "tool_results", raising=False)
    (tmp_path / "tool_results").mkdir()
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes.chat import router as chat_router
    from apps.api.jarvis_api.routes.jarvisx_sessions import router as sessions_router
    from core.identity import user_db
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions

    monkeypatch.setenv("JARVISX_AUTH_REQUIRED", "1")
    monkeypatch.setenv("JARVISX_AUTH_SECRET", "a" * 64)
    owner = user_db.create_user(email="r10own@example.test", name="Own", password="password123")
    other = user_db.create_user(email="r10oth@example.test", name="Oth", password="password123")
    ctx = set_context(user_id=owner["user_id"], workspace_name=owner["workspace"], role="owner")
    try:
        db_core.set_runtime_state_value("chat_crypto_v2_write_pilot", True)
        db_core.set_runtime_state_value("routine_classified_source_pilot", False)
        sid = chat_sessions.create_chat_session()["id"]
        blocks = [{"type": "tool_result", "tool_use_id": "t1", "name": "demo",
                   "content": SENT + "_FULL", "is_error": False}]
        msg = chat_sessions.append_chat_message(session_id=sid, role="assistant", content="PUBLIC_MODEL_TEXT",
                                                content_json=json.dumps(blocks))
        mid = str(msg.get("message_id") or msg.get("id"))
        # Legacy/ukrypteret raekke (aeldre data): samme blokke i klartekst, saa lazy-expand-
        # ruten kan maales ogsaa paa den vej der faktisk kan returnere indhold.
        msg2 = chat_sessions.append_chat_message(session_id=sid, role="assistant", content="PUBLIC2",
                                                 content_json=json.dumps(blocks))
        mid_plain = str(msg2.get("message_id") or msg2.get("id"))
        from core.runtime.db import connect
        with connect() as _c:
            _c.execute("UPDATE chat_messages SET content_json=?, encrypted=0 WHERE message_id=?",
                       (json.dumps(blocks), mid_plain))
        rid = tool_result_store.save_tool_result(
            "demo", {"_runtime_user_id": owner["user_id"], "k": SENT + "_ARG"}, SENT + "_STORED")
    finally:
        reset_context(ctx)
    tok = lambda u, r: issue_token(user_id=u["user_id"], role=r)["token"]
    t_owner, t_other = tok(owner, "owner"), tok(other, "member")

    app = FastAPI()
    app.middleware("http")(jarvisx_user_routing_middleware)
    app.include_router(chat_router)
    app.include_router(sessions_router)

    @app.get("/")
    def page():
        return HTMLResponse(PAGE)

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    t0 = time.monotonic()
    while not server.started and time.monotonic() - t0 < 10:
        time.sleep(0.05)
    assert server.started
    yield f"http://127.0.0.1:{port}/?sid={sid}&mid={mid}&mp={mid_plain}&rid={rid}&owner={t_owner}&other={t_other}"
    server.should_exit = True
    th.join(timeout=5)


def _run(url):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto(url)
            page.wait_for_selector("body[data-ready='1']", timeout=15000)
            return json.loads(page.inner_text("#out"))
        finally:
            browser.close()


@pytest.mark.parametrize("projection", [False, True])
def test_row10_authz_and_lazy_expand_in_chromium(served, projection):
    db_core.set_runtime_state_value("tool_client_projection_pilot", projection)
    o = _run(served)

    # Afvisninger: aldrig 200, aldrig sentinel/offentlig tekst i svaret — uafhaengigt af flag.
    for who in ("other", "anon"):
        for surf in ("msg", "plain", "stored", "history"):
            r = o[who][surf]
            assert r["status"] in (401, 403, 404), (who, surf, r["status"], projection)
            assert SENT not in r["body"] and "PUBLIC_MODEL_TEXT" not in r["body"], (who, surf)

    # Autoriseret positiv vej: ejeren faar 200 med offentlig tekst paa historik.
    own = o["owner"]
    assert own["history"]["status"] == 200 and "PUBLIC_MODEL_TEXT" in own["history"]["body"]
    # MAALT FUND: beskedens lazy-expand-rute laeser content_json raat; raekker skrevet med
    # chat_crypto_v2_write_pilot ligger som `enc:v2:...` og kan ikke parses -> 404 (fail-closed,
    # intet laek, men udfold-funktionen virker ikke for krypterede raekker). Pinnes her saa en
    # senere reparation (200 + projektion) goer testen roed og tvinger en opdatering.
    assert own["msg"]["status"] == 404, own["msg"]
    assert SENT not in own["msg"]["body"]
    assert own["stored"]["status"] == 200, own["stored"]
    assert own["plain"]["status"] == 200, own["plain"]
    if projection:
        assert "ikke vises sikkert" in own["plain"]["body"]
        for surf in ("plain", "stored", "history"):
            assert SENT not in own[surf]["body"], f"{surf} laekker ved flag ON"
        assert "ikke vises sikkert" in own["stored"]["body"]
    else:
        # Produktionsstandard: legacy-adfaerd bevares uaendret.
        assert SENT + "_STORED" in own["stored"]["body"]
        assert SENT + "_FULL" in own["plain"]["body"]
