"""Owner- and workspace-scoped routine listing refuses anything else."""
from types import SimpleNamespace

from core.tools import routine_readonly_tool as tool

DENIED = {"status": "error", "error": "Rutinerne er ikke tilgængelige."}


def test_definition_declares_the_read_only_tool():
    fn = tool.DEFINITION["function"]
    assert fn["name"] == "list_my_routines"
    assert fn["parameters"]["additionalProperties"] is False


def test_requester_supplied_arguments_are_rejected(monkeypatch):
    monkeypatch.setattr(tool, "enabled", lambda: True)
    assert tool.list_routines({"owner": "someone"}) == DENIED


def test_disabled_tool_is_denied(monkeypatch):
    monkeypatch.setattr(tool, "enabled", lambda: False)
    assert tool.list_routines({"_runtime_user_id": "user-1"}) == DENIED


def test_non_dict_arguments_are_denied(monkeypatch):
    monkeypatch.setattr(tool, "enabled", lambda: True)
    assert tool.list_routines(["x"]) == DENIED


def _wire(monkeypatch, *, principal="user-1", scope="chat", rows=None):
    from core.services import attachment_authorization, routine_identity, routine_service
    from core.identity import workspace_context
    from core.runtime import db_routines
    from core.tools import tool_scoping

    monkeypatch.setattr(attachment_authorization, "current_verified_principal", lambda: principal)
    monkeypatch.setattr(workspace_context, "current_user_id", lambda: principal)
    monkeypatch.setattr(workspace_context, "current_workspace_name", lambda: "w1")
    monkeypatch.setattr(tool_scoping, "current_tool_scope", lambda: scope)
    monkeypatch.setattr(routine_identity, "resolve_principal",
                        lambda subject: SimpleNamespace(canonical_user_id=subject))
    monkeypatch.setattr(routine_service, "RoutineService",
                        lambda actor: SimpleNamespace(list=lambda: (rows or [])))
    monkeypatch.setattr(db_routines, "get_routine",
                        lambda rid, decrypt_for=None: {"owner_user_id": principal,
                                                       "workspace": {"name": "w1"}})


def test_listing_returns_normalized_names_in_the_current_workspace(monkeypatch):
    monkeypatch.setattr(tool, "enabled", lambda: True)
    rows = [SimpleNamespace(routine_id="r1", name="  Min   rutine ", status="paused")]
    _wire(monkeypatch, rows=rows)
    out = tool.list_routines({"_runtime_user_id": "user-1"})
    assert out["status"] == "ok"
    assert out["items"] == [{"name": "Min rutine", "status": "paused"}]
    assert out["more"] is False


def test_routines_bound_to_another_workspace_are_filtered_out(monkeypatch):
    monkeypatch.setattr(tool, "enabled", lambda: True)
    rows = [SimpleNamespace(routine_id="r1", name="Min", status="paused")]
    _wire(monkeypatch, rows=rows)
    from core.runtime import db_routines
    monkeypatch.setattr(db_routines, "get_routine",
                        lambda rid, decrypt_for=None: {"owner_user_id": "user-1",
                                                       "workspace": {"name": "andet"}})
    out = tool.list_routines({"_runtime_user_id": "user-1"})
    assert out["status"] == "ok"
    assert out["items"] == []


def test_missing_verified_principal_is_denied(monkeypatch):
    monkeypatch.setattr(tool, "enabled", lambda: True)
    _wire(monkeypatch)
    from core.services import attachment_authorization
    monkeypatch.setattr(attachment_authorization, "current_verified_principal", lambda: "")
    assert tool.list_routines({"_runtime_user_id": "user-1"}) == DENIED


def test_code_scope_requires_the_projection_flag(monkeypatch):
    monkeypatch.setattr(tool, "enabled", lambda: True)
    _wire(monkeypatch, scope="code")
    from core.services import tool_client_projection
    monkeypatch.setattr(tool_client_projection, "_enabled", lambda: False)
    assert tool.list_routines({"_runtime_user_id": "user-1"}) == DENIED


def test_unknown_scope_is_denied(monkeypatch):
    monkeypatch.setattr(tool, "enabled", lambda: True)
    _wire(monkeypatch, scope="other")
    assert tool.list_routines({"_runtime_user_id": "user-1"}) == DENIED
