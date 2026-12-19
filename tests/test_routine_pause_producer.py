"""Narrow tool producer for an owner-approved routine pause surface."""
from core.tools.routine_pause_producer import DEFINITION, prepare_pause


def test_definition_shape():
    fn = DEFINITION["function"]
    assert fn["name"] == "prepare_routine_pause"
    assert fn["parameters"]["required"] == ["routine_id"]


def test_disabled_or_bad_arguments_return_error(monkeypatch):
    monkeypatch.setattr("core.services.routine_pause_run_scope.enabled", lambda: False)
    assert prepare_pause({"routine_id": "r1"})["status"] == "error"
    monkeypatch.setattr("core.services.routine_pause_run_scope.enabled", lambda: True)
    assert prepare_pause("not-a-dict")["status"] == "error"
    assert prepare_pause({})["status"] == "error"
    assert prepare_pause({"routine_id": ""})["status"] == "error"
    assert prepare_pause({"routine_id": "r1", "extra": 1})["status"] == "error"


def test_runtime_fields_are_stripped_before_validation(monkeypatch):
    monkeypatch.setattr("core.services.routine_pause_run_scope.enabled", lambda: True)
    called = []
    monkeypatch.setattr("core.services.routine_pause_transaction.prepare_from_tool", lambda rid: called.append(rid))
    out = prepare_pause({"routine_id": "r1", "_runtime_owner": "x"})
    assert out == {"status": "approval_pending"}
    assert called == ["r1"]
