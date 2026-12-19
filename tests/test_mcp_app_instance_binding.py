"""Række 65: MCP App-instans bundet til verificeret scope."""
import pytest

from core.services import mcp_apps, mcp_manager

URI = "ui://vejr/app"


class _Klient:
    connected = True
    connect_error = None
    tools = []

    def __init__(self):
        self.kald = []

    def tool(self, navn):
        meta = {
            "app_ok": {"ui": {"resourceUri": URI, "visibility": ["app"]}},
            "model_only": {"ui": {"visibility": ["model"]}},
            "app_other": {"ui": {"resourceUri": "ui://andet/app", "visibility": ["app"]}},
        }.get(navn)
        return None if meta is None else {"name": navn, "_meta": meta}

    def call_tool_raw(self, navn, args):
        self.kald.append(("call", navn))
        return {"content": [{"type": "text", "text": "ok"}]}

    def read_resource(self, uri):
        self.kald.append(("read", uri))
        return {"contents": [{"uri": uri, "text": "<html></html>"}]}


@pytest.fixture
def klient(monkeypatch):
    k = _Klient()
    monkeypatch.setattr(mcp_manager, "get_client", lambda n, connect=True: k)
    mcp_apps.release_app_instances()
    yield k
    mcp_apps.release_app_instances()


def _bind(principal="u1", server="vejr", resource=URI):
    return mcp_apps.bind_app_instance(principal=principal, server=server,
                                      tool_name="forecast", resource=resource)


def test_bundet_instans_kan_kalde_app_vaerktoej_og_laese_egen_resource(klient):
    iid = _bind()
    assert mcp_manager.call_raw("vejr", "app_ok", {}, app_instance=iid, principal="u1")["content"]
    assert mcp_manager.read_resource("vejr", URI, app_instance=iid, principal="u1")["contents"]
    assert klient.kald == [("call", "app_ok"), ("read", URI)]


def test_ubundet_kald_afvises(klient):
    assert mcp_manager.call_raw("vejr", "app_ok")["status"] == "error"
    assert mcp_manager.read_resource("vejr", URI)["status"] == "error"
    assert mcp_manager.call_raw("vejr", "app_ok", app_instance="mcpapp_gaet", principal="u1")["status"] == "error"
    assert klient.kald == []


def test_fremmed_principal_eller_server_afvises(klient):
    iid = _bind()
    assert mcp_manager.call_raw("vejr", "app_ok", app_instance=iid, principal="u2")["status"] == "error"
    assert mcp_manager.call_raw("anden", "app_ok", app_instance=iid, principal="u1")["status"] == "error"
    assert mcp_manager.call_raw("vejr", "app_ok", app_instance=iid, principal="")["status"] == "error"
    assert klient.kald == []


def test_vaerktoej_uden_for_scope_afvises(klient):
    iid = _bind()
    for navn in ("model_only", "app_other", "findes_ikke"):
        assert mcp_manager.call_raw("vejr", navn, app_instance=iid, principal="u1")["status"] == "error"
    assert klient.kald == []


def test_fremmed_resource_afvises(klient):
    iid = _bind()
    r = mcp_manager.read_resource("vejr", "ui://andet/app", app_instance=iid, principal="u1")
    assert r["status"] == "error" and "andet" not in r["error"]
    assert klient.kald == []


def test_udloebet_instans_afvises(klient):
    iid = mcp_apps.bind_app_instance(principal="u1", server="vejr", tool_name="f",
                                     resource=URI, now=0.0)
    assert mcp_apps.verify_app_instance(iid, principal="u1", server="vejr", now=1.0)
    assert mcp_apps.verify_app_instance(iid, principal="u1", server="vejr",
                                        now=mcp_apps.APP_INSTANCE_TTL_S + 1) is None


def test_tilbagekaldelse_frigiver_instanser(klient):
    iid = _bind()
    assert mcp_apps.release_app_instances(server="vejr") == 1
    assert mcp_manager.call_raw("vejr", "app_ok", app_instance=iid, principal="u1")["status"] == "error"


def test_bind_kraever_ui_resource_og_principal():
    with pytest.raises(ValueError):
        mcp_apps.bind_app_instance(principal="", server="s", tool_name="t", resource=URI)
    with pytest.raises(ValueError):
        mcp_apps.bind_app_instance(principal="u", server="s", tool_name="t", resource="https://x")
