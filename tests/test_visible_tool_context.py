"""Visible worker scope is temporary even when execution raises."""
from types import SimpleNamespace


def test_worker_context_is_restored(isolated_runtime):
    from core.identity.workspace_context import current_session_id
    from core.services import run_autonomy_context as autonomy
    from core.services import visible_tool_context as ctx
    from core.tools.tool_scoping import current_local_exec, current_tool_scope

    def snapshot():
        return current_session_id(), current_tool_scope(), current_local_exec()

    run = SimpleNamespace(session_id="test-code", run_id="visible-test", origin="chat")
    before = snapshot()
    with autonomy.run_identity_scope("previous"):
        tokens = ctx._etabler_kontekst(run, "code", local=True)
        try:
            assert snapshot() == (run.session_id, "code", True)
            assert autonomy.current_run_id() == run.run_id
        finally:
            ctx._nulstil_kontekst(tokens)
    assert snapshot() == before


def test_human_presence_wins_for_a_visible_wakeup(monkeypatch):
    from core.services import run_autonomy_context as autonomy
    from core.services.visible_tool_context import _bruger_til_stede

    monkeypatch.setattr(autonomy, "user_present", lambda: True)
    assert _bruger_til_stede(SimpleNamespace(autonomous=True))
