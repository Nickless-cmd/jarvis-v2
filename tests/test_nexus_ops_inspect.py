"""Tests for the Nexus inspect operations (fase 1).

Dækker at de fire inspect-operationer er i det lukkede register og i
capability-gaten med samme capability, at handleren åbner/udfører/lukker
gennem gatewayen, og at manglende principal eller gateway-afvisning
returneres som fejl uden at omgå gatewayen.
"""
from __future__ import annotations

import pytest

from core.services import mcp_capabilities as gate
from core.services import nexus_collaboration as collab
from core.services import nexus_ops_inspect as ops_i
from core.services import nexus_worker_gateway as gateway

MANDATE = {"principal_id": "external:chatgpt", "capabilities": [ops_i.CAP_INSPECT_READ]}
OP_IDS = ("inspect.status", "inspect.read", "inspect.log", "inspect.diff")


def test_alle_fire_operationer_er_i_gate_og_register():
    for op_id in OP_IDS:
        assert op_id in ops_i.OPERATIONS
        capability, mutation = gate.required_for_operation(op_id)
        assert capability == ops_i.CAP_INSPECT_READ
        assert mutation is False


def test_kapabiliteten_er_tilladt_for_eksterne_og_tildelt_chatgpt():
    assert ops_i.CAP_INSPECT_READ in collab.EXTERNAL_CAPABILITIES
    assert ops_i.CAP_INSPECT_READ in collab.EXTERNAL_PRINCIPALS["external:chatgpt"]["capabilities"]


def test_handler_aabner_udfoerer_og_lukker(monkeypatch):
    calls = []

    def fake_open(principal, **kw):
        calls.append(("open", principal))
        return {"session_id": "ws-1"}

    def fake_execute(session_id, principal, operation, params=None, **kw):
        calls.append(("execute", session_id, principal, operation, params))
        return {"head": "abc", "changed_files": 0}

    def fake_close(session_id, principal, **kw):
        calls.append(("close", session_id, principal))
        return {"closed": True}

    monkeypatch.setattr(gateway, "open_session", fake_open)
    monkeypatch.setattr(gateway, "execute", fake_execute)
    monkeypatch.setattr(gateway, "close_session", fake_close)

    out = ops_i.OPERATIONS["inspect.status"].load(MANDATE, {})

    assert out["status"] == "ok"
    assert out["result"]["changed_files"] == 0
    assert calls[0] == ("open", "external:chatgpt")
    assert calls[1][3] == "inspect.status"
    assert calls[2] == ("close", "ws-1", "external:chatgpt")


def test_read_sender_parametre_videre(monkeypatch):
    seen = {}

    monkeypatch.setattr(gateway, "open_session", lambda *a, **k: {"session_id": "ws-3"})

    def fake_execute(session_id, principal, operation, params=None, **kw):
        seen["op"] = operation
        seen["params"] = params
        return {"content": "x = 1"}

    monkeypatch.setattr(gateway, "execute", fake_execute)
    monkeypatch.setattr(gateway, "close_session", lambda *a, **k: {"closed": True})

    out = ops_i.OPERATIONS["inspect.read"].load(MANDATE, {"path": "core/x.py", "start": 1, "end": 5})
    assert out["status"] == "ok"
    assert seen["op"] == "inspect.read"
    assert seen["params"]["path"] == "core/x.py"


def test_manglende_principal_afvises_uden_gateway(monkeypatch):
    def fail(*a, **k):
        pytest.fail("gateway må ikke kaldes uden principal")

    monkeypatch.setattr(gateway, "open_session", fail)
    out = ops_i.OPERATIONS["inspect.status"].load({}, {})
    assert out["status"] == "error"
    assert out["code"] == "DENIED"


def test_gateway_afvisning_returneres_som_fejl(monkeypatch):
    monkeypatch.setattr(gateway, "open_session", lambda *a, **k: {"session_id": "ws-2"})

    def boom(*a, **k):
        raise gateway.GatewayError("PATH_OUTSIDE_WORKSPACE", "stien skal være relativ")

    monkeypatch.setattr(gateway, "execute", boom)
    monkeypatch.setattr(gateway, "close_session", lambda *a, **k: {"closed": True})

    out = ops_i.OPERATIONS["inspect.read"].load(MANDATE, {"path": "../etc/passwd"})
    assert out["status"] == "error"
    assert out["code"] == "PATH_OUTSIDE_WORKSPACE"
