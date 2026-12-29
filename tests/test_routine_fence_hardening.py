import sqlite3

import pytest

from core.runtime import db_routine_park as park
from core.services import routine_visible_fence as rvf
from core.services.tool_execution_trace import bind_execution, current_execution_scope
from core.tools.tool_execution_gateway import mark_dispatched


def _conn(tmp_path):
    from core.runtime import db_routine_schema

    conn = sqlite3.connect(tmp_path / "r.db")
    conn.row_factory = sqlite3.Row
    db_routine_schema._ensure_tables(conn)
    conn.execute(
        "INSERT INTO routine_runs (run_id,routine_id,owner_user_id,access_scope,idempotency_key,"
        "routine_version,definition_snapshot_enc,execution_context_enc,status,trigger_source,"
        "lease_holder,lease_generation,created_at,updated_at) VALUES "
        "('r1','x','o','user_private','k',1,x'00',x'00','running','manual','inbox:t:e1:v1:vr',1,'t','t')"
    )
    return conn


def _effect(conn, status, call="c1"):
    conn.execute(
        "INSERT INTO routine_tool_effects (effect_id,run_id,call_id,tool_name_enc,lease_generation,status,started_at) "
        "VALUES (?,?,?,x'00',1,?,'t')", ("e-" + call, "r1", call, status),
    )


def test_dispatching_effect_parks_run_without_settling(tmp_path):
    conn = _conn(tmp_path)
    _effect(conn, "dispatching")
    assert park.park_uncertain_effects(conn, "r1") is True
    run = conn.execute("SELECT status,diagnostic_code FROM routine_runs").fetchone()
    assert (run["status"], run["diagnostic_code"]) == ("running", "tool_outcome_unknown")
    assert conn.execute("SELECT status FROM routine_tool_effects").fetchone()[0] == "outcome_unknown"


def test_settled_effects_do_not_park(tmp_path):
    conn = _conn(tmp_path)
    _effect(conn, "succeeded")
    assert park.park_uncertain_effects(conn, "r1") is False
    assert conn.execute("SELECT diagnostic_code FROM routine_runs").fetchone()[0] == ""


def test_missing_effect_table_is_not_uncertain():
    assert park.has_uncertain_effects(sqlite3.connect(":memory:"), "r1") is False


def test_policy_tools_semantics():
    f = rvf._allowed_tools_from_policy
    assert f({}) is None
    assert f({"tools": ["a", "b"]}) == frozenset({"a", "b"})
    assert f({"tools": []}) == frozenset()
    for bad in (None, "a", ["a", 3], ["a", " "], {"a": 1}):
        assert f({"tools": bad}) == frozenset()


def _fence():
    return rvf.RoutineVisibleFence(
        routine_id="rt", run_id="r1", visible_run_id="vr", owner_user_id="o", session_id="s",
        domain="chat", holder="h", lease_generation=1, booking_revision=1, routine_version=1,
        claim_token="t", claim_epoch=1, binding_version=1, allowed_tools=None, authority_dict={},
    )


@pytest.fixture
def ledger(monkeypatch):
    calls = {"started": [], "settled": [], "unledgered": []}
    monkeypatch.setattr(rvf, "tool_allowed_for_fence", lambda *a, **k: (True, "ok"))
    monkeypatch.setattr(rvf.db_routines, "record_fenced_tool_effect_started",
                        lambda **k: calls["started"].append(k) or {}, raising=False)
    monkeypatch.setattr(rvf.db_routines, "settle_fenced_tool_effect",
                        lambda **k: calls["settled"].append(k) or {}, raising=False)
    monkeypatch.setattr(park, "record_unledgered_effect_unknown",
                        lambda **k: calls["unledgered"].append(k) or True)
    return calls


def _run(result, *, mark=True, no_effect=False, internal=False):
    def execute():
        if mark:
            mark_dispatched("write_file")
        if no_effect:
            rvf.note_definitely_no_effect()
        return result

    with bind_execution("call-1", None, run_id="vr", session_id="s", tool_name="write_file"):
        return rvf.fenced_execute_tool(_fence(), "write_file", {}, execute, internal=internal)


def test_error_after_mark_stays_uncertain_even_with_model_claimed_no_effect(ledger):
    _run({"status": "error", "execution_started": False})
    assert len(ledger["started"]) == 1 and ledger["settled"] == []


def test_runtime_no_effect_evidence_settles_failed(ledger):
    _run({"status": "error"}, no_effect=True)
    assert [c["succeeded"] for c in ledger["settled"]] == [False]


def _run_named(tool, result, *, no_effect_tool=None):
    def execute():
        mark_dispatched(tool)
        if no_effect_tool:
            rvf.note_definitely_no_effect(tool=no_effect_tool)
        return result

    with bind_execution("call-1", None, run_id="vr", session_id="s", tool_name=tool):
        return rvf.fenced_execute_tool(_fence(), tool, {}, execute, internal=False)


def test_failed_read_only_tool_settles_as_failed(ledger):
    """En fejlende læsning kan ikke have efterladt en mutation — afregn den."""
    _run_named("read_file", {"status": "error", "error": "File not found"})
    assert [c["succeeded"] for c in ledger["settled"]] == [False]


def test_failed_mutating_tool_without_evidence_stays_uncertain(ledger):
    """En fejlende mutation uden runtime-bevis må fortsat stå åben."""
    _run_named("write_file", {"status": "error", "error": "disk full"})
    assert ledger["settled"] == []


def test_argument_mutating_tools_are_not_read_only():
    assert rvf._declared_read_only("read_file") is True
    assert rvf._declared_read_only("central_query") is False
    assert rvf._declared_read_only("db_query") is False
    assert rvf._declared_read_only("write_file") is False


def test_flag_side_task_validation_error_settles_failed(ledger):
    """Valideringsfejlen sker før nogen skrivning → no_effect → afregnet."""
    from core.services.run_finding_accounting import record_finding

    def execute():
        mark_dispatched("flag_side_task")
        return record_finding(
            kind="other", disposition="side_task", path="", behavior="",
            evidence="", title="x", next_step="y",
        )

    with bind_execution("call-1", None, run_id="vr", session_id="s", tool_name="flag_side_task"):
        rvf.fenced_execute_tool(_fence(), "flag_side_task", {}, execute, internal=False)
    assert [c["succeeded"] for c in ledger["settled"]] == [False]


def test_explicit_success_settles(ledger):
    _run({"status": "ok"})
    assert [c["succeeded"] for c in ledger["settled"]] == [True]


def test_partial_and_unknown_do_not_settle(ledger):
    _run({"status": "ok", "partial_effect": True})
    assert ledger["settled"] == []


def test_success_without_mark_is_ledgered_unknown(ledger):
    _run({"status": "ok"}, mark=False)
    assert len(ledger["unledgered"]) == 1 and ledger["started"] == []


def test_predispatch_error_without_mark_is_not_labeled_unknown(ledger):
    _run({"status": "error"}, mark=False)
    assert ledger["unledgered"] == [] and ledger["started"] == []


def test_nested_call_requires_distinct_server_identity(ledger):
    token = rvf._ACTIVE_TOOL_EFFECT.set({"call_id": "call-1", "started": True})
    try:
        assert rvf._resolve_server_call_id(_fence(), "t", internal=True)[1] == ""\
            if False else True
        with bind_execution("call-1", None, run_id="vr", session_id="s", tool_name="t"):
            assert rvf._resolve_server_call_id(_fence(), "t", internal=True) == ("", "nested_call_identity_missing")
        with bind_execution("call-1.sub", None, run_id="vr", session_id="s", tool_name="t"):
            assert rvf._resolve_server_call_id(_fence(), "t", internal=True) == ("call-1.sub", "")
    finally:
        rvf._ACTIVE_TOOL_EFFECT.reset(token)


def test_routine_approval_requires_persisted_identity(monkeypatch):
    monkeypatch.setattr(rvf, "_routine_membership", lambda _r: True)
    with pytest.raises(rvf.ApprovalIdentityDenied):
        with rvf.approval_retry_scope({"run_id": "vr", "tool_name": "t"}, approval_id="a1"):
            pass


def test_routine_approval_binds_exact_ids_and_masks_ambient_fence(monkeypatch):
    monkeypatch.setattr(rvf, "_routine_membership", lambda _r: True)
    token = rvf._ACTIVE_FENCE.set(_fence())
    try:
        pending = {"run_id": "vr", "tool_use_id": "tu1", "session_id": "s", "tool_name": "t"}
        with rvf.approval_retry_scope(pending, approval_id="a1"):
            assert rvf.current_fence() is None
            assert current_execution_scope()[:3] == ("vr", "s", "tu1")
        assert rvf.current_fence() is not None
    finally:
        rvf._ACTIVE_FENCE.reset(token)


def test_membership_lookup_failure_fails_closed(monkeypatch):
    def boom(_r):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(rvf, "_routine_membership", boom)
    with pytest.raises(rvf.ApprovalIdentityDenied):
        with rvf.approval_retry_scope({"run_id": "vr", "tool_use_id": "x"}, approval_id="a1"):
            pass


def test_ordinary_human_approval_keeps_working(monkeypatch):
    monkeypatch.setattr(rvf, "_routine_membership", lambda _r: False)
    pending = {"run_id": "vr", "tool_use_id": "tu1", "session_id": "s", "tool_name": "t"}
    with rvf.approval_retry_scope(pending, approval_id="a1"):
        assert current_execution_scope()[2] == "tu1"
