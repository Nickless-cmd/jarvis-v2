"""Række 65: RIGTIG MCP-server (subprocess, stdio) gennem mcp_manager-broen.

Ingen stub af klient/manager: MCPClient starter serveren, handshaker, lister
værktøjer; instansbindingen sker via mcp_tool.exec_mcp -> mcp_apps.publish ->
bind_app_instance, og app-kald verificeres mod serveren.
"""
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from apps.api.jarvis_api.routes import account
from core.services import mcp_apps, mcp_manager, mcp_registry, mcp_trust
from core.tools import mcp_tool

SERVER = str(Path(__file__).with_name("_mcp_app_stdio_server.py"))
URI = "ui://vejr/app"
NAVN = "vejr"
BASE = f"/account/mcp/{NAVN}/apps/"


@pytest.fixture
def env(monkeypatch):
    st = {"allowlist": [NAVN], "pins": {}}
    monkeypatch.setattr(mcp_trust, "_load", lambda: {"allowlist": list(st["allowlist"]),
                                                     "pins": dict(st["pins"])})
    monkeypatch.setattr(mcp_trust, "_save", lambda d: st.update(d))
    monkeypatch.setattr(mcp_registry, "list_mcp_servers", lambda: [
        {"name": NAVN, "id": NAVN, "transport": "stdio", "command": sys.executable,
         "args": [SERVER]}])
    who = {"id": "owner-a"}
    monkeypatch.setattr("core.identity.workspace_context.current_context_snapshot",
                        lambda: {"user_id": who["id"]})
    monkeypatch.setattr(account, "current_context_snapshot", lambda: {"user_id": who["id"]})
    monkeypatch.setattr(account, "_current_role", lambda u: "owner")
    monkeypatch.setattr("core.services.tool_client_projection._enabled", lambda: False)
    fanget = {}
    rigtig_bind = mcp_apps.bind_app_instance

    def _publish(**kw):  # kun fil/attachment-sidevirkning erstattes; bindingen er ægte
        fanget["inst"] = rigtig_bind(principal=kw["principal"], server=kw["server"],
                                     tool_name=kw["tool_name"], resource=kw["resource"],
                                     run_id=kw["run_id"])
        fanget["html"] = kw["html"]
        return {}

    monkeypatch.setattr(mcp_apps, "publish", _publish)
    mcp_apps.release_app_instances()
    mcp_manager.disconnect_all()
    app = FastAPI()
    app.include_router(account.router)
    yield TestClient(app), who, fanget
    mcp_manager.disconnect_all()
    mcp_apps.release_app_instances()


def _kald_model(fanget):
    r = mcp_tool.exec_mcp({"action": "call", "server": NAVN, "tool": "forecast",
                           "arguments": {"by": "Aarhus"}, "_runtime_run_id": "r1"})
    assert "inst" in fanget, r
    return r


def test_rigtig_server_binder_og_app_kald_virker(env):
    c, _, fanget = env
    _kald_model(fanget)
    assert "vejr-app" in fanget["html"]  # HTML kom fra den rigtige server
    iid = fanget["inst"]
    r = mcp_manager.call_raw(NAVN, "app_refresh", {}, app_instance=iid, principal="owner-a")
    assert r["content"][0]["text"] == "opdateret"
    res = mcp_manager.read_resource(NAVN, URI, app_instance=iid, principal="owner-a")
    assert "vejr-app" in res["contents"][0]["text"]
    # og samme sti over HTTP-ruten
    r = c.post(BASE + "call", json={"tool": "app_refresh", "app_instance": iid})
    assert r.status_code == 200 and r.json()["content"][0]["text"] == "opdateret"
    r = c.post(BASE + "resource", json={"uri": URI, "app_instance": iid})
    assert r.status_code == 200 and "vejr-app" in r.json()["contents"][0]["text"]


def test_rigtig_server_afviser_fremmed_principal_uri_og_modelonly(env):
    c, who, fanget = env
    _kald_model(fanget)
    iid = fanget["inst"]
    fejl = mcp_manager._APP_DENIED
    assert mcp_manager.call_raw(NAVN, "app_refresh", {}, app_instance=iid,
                                principal="owner-b")["error"] == fejl
    assert mcp_manager.read_resource(NAVN, "ui://vejr/andet", app_instance=iid,
                                     principal="owner-a")["error"] == fejl
    assert mcp_manager.call_raw(NAVN, "model_only", {}, app_instance=iid,
                                principal="owner-a")["error"] == fejl
    assert mcp_manager.call_raw(NAVN, "app_refresh", {}, principal="owner-a")["error"] == fejl
    who["id"] = "owner-b"
    assert c.post(BASE + "call", json={"tool": "app_refresh", "app_instance": iid}).status_code == 403
    assert c.post(BASE + "resource", json={"uri": URI, "app_instance": iid}).status_code == 403


def test_rigtig_server_app_only_skjult_for_model_og_tilbagekaldelse(env):
    _, _, fanget = env
    navne = {t["navn"] for t in mcp_manager.list_tools(NAVN)["vaerktoejer"]}
    assert "app_refresh" not in navne and {"forecast", "model_only"} <= navne
    _kald_model(fanget)
    iid = fanget["inst"]
    mcp_trust.revoke(NAVN)
    assert mcp_apps.verify_app_instance(iid, principal="owner-a", server=NAVN) is None
    assert mcp_manager.call_raw(NAVN, "app_refresh", {}, app_instance=iid,
                                principal="owner-a")["error"] == mcp_manager._APP_DENIED
