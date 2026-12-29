"""Only synthetic pages and dedicated browser state. Never attach to a live CDP."""
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from core.browser import handoff as h
from core.runtime import state_store


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path)


def test_drain_rejects_late_result_and_stale_jobs():
    started, finish = Event(), Event()
    def read(_):
        started.set()
        assert finish.wait(5)
        return "late"

    queued = h.agent_command(lambda _: pytest.fail("stale operation"))
    with h.panel("a") as panel, ThreadPoolExecutor(2) as pool:
        running = pool.submit(h.agent_command(read), None)
        assert started.wait(2)
        taking = pool.submit(panel.change, "take", panel.version)
        for _ in range(200):
            if h._read()[1]:
                break
            time.sleep(.005)
        assert h._read()[1] == "a"
        assert not taking.done()
        with pytest.raises(h.BrowserPaused):
            h.agent_command(read)
        finish.set()
        assert taking.result(2)["mode"] == "user"
        with pytest.raises(h.BrowserPaused):
            running.result(2)
        action = panel.command(lambda _: 42, panel.version)
        assert action(None) == 42
        assert panel.change("release", panel.version)["mode"] == "agent"
        for old in (queued, action):
            with pytest.raises(h.BrowserPaused):
                old(None)
        assert h.agent_command(lambda _: 1)(None) == 1


def test_reconnect_and_new_process_stay_paused(tmp_path):
    with h.panel("a") as panel:
        token = panel.change("take", panel.version)["version"]
        with pytest.raises(h.BrowserPaused), h.panel("a"):
            pytest.fail("second viewer")
    with pytest.raises(h.BrowserPaused), h.panel("b"):
        pytest.fail("wrong subject")
    subprocess.run([sys.executable, "-c", """
from core.browser import handoff as h
import sys, pathlib
h.state_store._STATE_DIR = pathlib.Path(sys.argv[1])
try:
    h.agent_command(lambda _: None)
except h.BrowserPaused:
    sys.exit(0)
sys.exit(1)
""", str(tmp_path)], check=True, timeout=15)
    with h.panel("a") as new:
        assert new.ready()["mode"] == "user"
        with pytest.raises(h.BrowserPaused):
            new.change("release", token)
        assert new.change("release", new.version)["mode"] == "agent"


def _control(ws, kind="control"):
    for _ in range(80):
        event = ws.receive()
        assert event["type"] == "websocket.send", event["type"]
        if event.get("text"):
            data = json.loads(event["text"])
            if data["type"] == kind:
                return data
    pytest.fail(f"no {kind} message")


def test_same_page_over_owner_socket(monkeypatch):
    pytest.importorskip("playwright")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.routes import browser_stream
    from core.browser import playwright_session as ps
    from core.runtime import ws_auth
    monkeypatch.setattr(ws_auth, "verificer", lambda _: {"sub": "a", "role": "owner"})
    monkeypatch.setattr(ps, "_cdp_port_open", lambda: False)
    monkeypatch.setattr(ps, "_start_headless_chrome", lambda: False)
    app = FastAPI()
    app.include_router(browser_stream.router)
    # Wait for the ASGI handler to detach the stream before TestClient
    # cancels its portal. Closing the socket alone only posts a disconnect.
    disconnected = Event()

    async def observed_app(scope, receive, send):
        await app(scope, receive, send)
        disconnected.set()

    try:
        try:
            ps.run_in_playwright(lambda c: c.page.set_content(
                """<input type=password oninput="document.title=this.value==='xy'?'ok':'wrong'">
                   <script>document.querySelector('input').focus()</script>"""))
        except Exception as exc:
            if "Executable doesn't exist" in str(exc):
                pytest.skip("install playwright chromium")
            raise
        with TestClient(observed_app).websocket_connect("/ws/browser") as ws:
            def refused(state):
                ws.send_json({"t": "field", "action": "select", "request": 1, "version": state["version"]})
                assert _control(ws, "field") == {
                    "type": "field", "request": 1, "version": state["version"], "status": "invalid",
                }

            start = _control(ws)
            assert start["fieldInput"]
            refused(start)
            assert start["mode"] == "agent" and start["canStop"]
            ws.send_json({"t": "control", "action": "stop", "version": start["version"]})
            stopped = _control(ws)
            assert stopped["mode"] == "stopped"
            refused(stopped)
            with pytest.raises(h.BrowserPaused):
                ps.run_in_playwright(lambda _: pytest.fail("observation during stop"))
            ws.send_json({"t": "text", "text": "z", "version": stopped["version"]})
            ws.send_json({"t": "control", "action": "release", "version": stopped["version"]})
            assert _control(ws) == stopped
            start = stopped
            ws.send_json({"t": "text", "text": "z", "version": start["version"]})
            ws.send_json({"t": "control", "action": "take", "version": start["version"]})
            held = _control(ws)
            assert held["mode"] == "user"
            refused(held)  # Password fields are never selected by the PWA keyboard.
            with pytest.raises(h.BrowserPaused):
                ps.run_in_playwright(lambda _: pytest.fail("observation during takeover"))
            ws.send_json({"t": "text", "text": "z", "version": start["version"]})
            ws.send_json({"t": "text", "text": "xy", "version": held["version"]})
            ws.send_json({"t": "control", "action": "release", "version": held["version"]})
            assert _control(ws)["mode"] == "agent"
            assert ps.run_in_playwright(lambda c: c.page.title()) == "ok"
            ws.close()
            assert disconnected.wait(8)
    finally:
        ps.stop_browser_session()


def test_corrupt_state_cannot_restore_automation(tmp_path):
    (tmp_path / "browser-handoff.json").write_text("{")
    with pytest.raises(h.BrowserPaused):
        h.agent_command(lambda _: None)
    with pytest.raises(h.BrowserPaused), h.panel("a"):
        pytest.fail("unreadable state")


@pytest.mark.parametrize("subject", ["", None, [], {}, "  "])
def test_socket_requires_owner_identity(monkeypatch, subject):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.routes import browser_stream
    from core.runtime import ws_auth
    monkeypatch.setattr(ws_auth, "verificer", lambda _: {"sub": subject, "role": "owner"})
    app = FastAPI()
    app.include_router(browser_stream.router)
    with TestClient(app).websocket_connect("/ws/browser") as ws:
        assert ws.receive()["code"] == 1008
