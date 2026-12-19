"""Række 65: autoriserede HTTP-kald til /apps/call og /apps/resource + krydsprincipal."""
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from apps.api.jarvis_api.routes import account
from core.services import mcp_apps, mcp_manager

URI = "ui://vejr/app"
BASE = "/account/mcp/vejr/apps/"


class _Klient:
    connected = True
    connect_error = None

    def __init__(self):
        self.kald = []

    def tool(self, navn):
        if navn == "app_ok":
            return {"name": navn, "_meta": {"ui": {"resourceUri": URI, "visibility": ["app"]}}}
        return None

    def call_tool_raw(self, navn, args):
        self.kald.append(("call", navn))
        return {"content": [{"type": "text", "text": "ok"}]}

    def read_resource(self, uri):
        self.kald.append(("read", uri))
        return {"contents": [{"uri": uri, "text": "<html></html>"}]}


@pytest.fixture
def env(monkeypatch):
    k = _Klient()
    monkeypatch.setattr(mcp_manager, "get_client", lambda n, connect=True: k)
    who = {"id": "owner-a"}
    monkeypatch.setattr(account, "current_context_snapshot", lambda: {"user_id": who["id"]})
    monkeypatch.setattr(account, "_current_role",
                        lambda u: "owner" if u.startswith("owner") else "member")
    mcp_apps.release_app_instances()
    app = FastAPI()
    app.include_router(account.router)
    yield TestClient(app), k, who
    mcp_apps.release_app_instances()


def _bind(principal="owner-a", server="vejr"):
    return mcp_apps.bind_app_instance(principal=principal, server=server,
                                      tool_name="forecast", resource=URI)


def test_gyldig_principal_og_instans_virker(env):
    c, k, _ = env
    iid = _bind()
    r = c.post(BASE + "call", json={"tool": "app_ok", "arguments": {}, "app_instance": iid})
    assert r.status_code == 200 and r.json()["content"][0]["text"] == "ok"
    r = c.post(BASE + "resource", json={"uri": URI, "app_instance": iid})
    assert r.status_code == 200 and r.json()["contents"][0]["uri"] == URI
    assert k.kald == [("call", "app_ok"), ("read", URI)]


def test_anden_principal_afvises_selv_som_owner(env):
    c, k, who = env
    iid = _bind(principal="owner-a")
    who["id"] = "owner-b"
    for path, body in (("call", {"tool": "app_ok"}), ("resource", {"uri": URI})):
        r = c.post(BASE + path, json={**body, "app_instance": iid})
        assert r.status_code == 403
        assert iid not in r.text
    assert k.kald == []


def test_ikke_owner_afvises_foer_noget_kald(env):
    c, k, who = env
    iid = _bind(principal="member-x")
    who["id"] = "member-x"
    for path, body in (("call", {"tool": "app_ok"}), ("resource", {"uri": URI})):
        assert c.post(BASE + path, json={**body, "app_instance": iid}).status_code == 403
    assert k.kald == []


def test_principal_i_kroppen_ignoreres(env):
    c, k, who = env
    iid = _bind(principal="owner-a")
    who["id"] = "owner-b"
    r = c.post(BASE + "call", json={"tool": "app_ok", "app_instance": iid, "principal": "owner-a"})
    assert r.status_code == 403 and k.kald == []


def test_forkert_server_ubunden_og_gaettet_instans_afvises(env):
    c, k, _ = env
    iid = _bind(server="andenserver")
    assert c.post(BASE + "call", json={"tool": "app_ok", "app_instance": iid}).status_code == 403
    assert c.post(BASE + "call", json={"tool": "app_ok"}).status_code == 400
    assert c.post(BASE + "call", json={"tool": "app_ok", "app_instance": "mcpapp_gaet"}).status_code == 403
    assert k.kald == []


def test_fremmed_uri_og_ikke_app_vaerktoej_afvises(env):
    c, k, _ = env
    iid = _bind()
    assert c.post(BASE + "resource", json={"uri": "ui://andet/app", "app_instance": iid}).status_code == 403
    assert c.post(BASE + "call", json={"tool": "model_only", "app_instance": iid}).status_code == 403
    assert k.kald == []


def test_tilbagekaldt_server_frigiver_instans(env):
    c, k, _ = env
    iid = _bind()
    mcp_apps.release_app_instances(server="vejr")
    assert c.post(BASE + "call", json={"tool": "app_ok", "app_instance": iid}).status_code == 403
    assert k.kald == []


@pytest.mark.parametrize("path", ["call", "resource"])
def test_misdannet_krop_ekkoes_ikke(env, path):
    c, k, _ = env
    for kw in ({"json": "PRIVATE_SENTINEL"},
               {"content": "{PRIVATE_SENTINEL", "headers": {"content-type": "application/json"}}):
        r = c.post(BASE + path, **kw)
        assert r.status_code == 400 and "PRIVATE_SENTINEL" not in r.text
    assert k.kald == []
