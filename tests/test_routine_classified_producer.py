"""Process-local classified handoff: fail-closed without capability or flag."""
import pytest

from core.services import routine_classified_producer as prod


def test_prepare_result_passes_through_when_disabled(monkeypatch):
    monkeypatch.setattr(prod, "_binding", lambda: None)
    monkeypatch.setattr(prod, "_enabled", lambda: False)
    r = {"items": []}
    assert prod.prepare_result(r) is r


def test_binding_rejects_non_chat_scope(monkeypatch):
    monkeypatch.setattr("core.services.tool_execution_trace.current_execution_scope",
                        lambda: ("visible-" + "a" * 32, "s1", "c1", "list_my_routines"))
    monkeypatch.setattr("core.tools.tool_scoping.current_tool_scope", lambda: "agent")
    assert prod._binding() is None


def test_binding_rejects_wrong_tool(monkeypatch):
    monkeypatch.setattr("core.services.tool_execution_trace.current_execution_scope",
                        lambda: ("visible-" + "a" * 32, "s1", "c1", "bash"))
    monkeypatch.setattr("core.tools.tool_scoping.current_tool_scope", lambda: "chat")
    assert prod._binding() is None


def test_binding_rejects_bad_run_id(monkeypatch):
    monkeypatch.setattr("core.services.tool_execution_trace.current_execution_scope",
                        lambda: ("run-1", "s1", "c1", "list_my_routines"))
    monkeypatch.setattr("core.tools.tool_scoping.current_tool_scope", lambda: "chat")
    assert prod._binding() is None


def test_binding_accepts_valid_scope(monkeypatch):
    binding = ("visible-" + "a" * 32, "s1", "c1", "list_my_routines")
    monkeypatch.setattr("core.services.tool_execution_trace.current_execution_scope", lambda: binding)
    monkeypatch.setattr("core.tools.tool_scoping.current_tool_scope", lambda: "chat")
    assert prod._binding() == binding


def test_enabled_false_on_db_error(monkeypatch):
    def boom():
        raise RuntimeError("db down")
    monkeypatch.setattr("core.runtime.db_core.connect", boom)
    assert prod._enabled() is False


def test_current_source_none_without_capability(monkeypatch):
    monkeypatch.setattr(prod, "_binding", lambda: None)
    assert prod.current_source(result={}) is None


def test_take_source_none_without_capability(monkeypatch):
    monkeypatch.setattr(prod, "_enabled", lambda: True)
    assert prod.take_source(session_id="s", run_id="r", call_id="c", result={}) is None


def test_claim_bound_source_rejects_foreign_object(monkeypatch):
    monkeypatch.setattr(prod, "_enabled", lambda: True)
    with pytest.raises(PermissionError):
        prod.claim_bound_source(object(), session_id="s", run_id="r")


def test_fingerprint_is_stable_and_keyed():
    a = prod._fingerprint({"a": 1})
    b = prod._fingerprint({"a": 1})
    c = prod._fingerprint({"a": 2})
    assert a == b and a != c
