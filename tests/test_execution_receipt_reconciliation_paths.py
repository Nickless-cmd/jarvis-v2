"""Receipt/reconciliation through the two production execution owners.

Only the external tool body is a deterministic boundary double.  The actual
visible wave executor, PTC dispatch, budget reservation, dispatch recording,
settlement, retry decision, event-source lookup and reconciliation run unchanged.
"""
from __future__ import annotations

import asyncio
import json
import uuid

import pytest

from core.services import execution_budget as eb
from core.services import ptc_dispatch as pd
from core.services import visible_tool_exec as vte
from core.services.ptc_bridge import Call


CONCLUSIONS = (
    ("confirmed_absent", True, True),
    ("confirmed_applied", True, False),
    ("confirmed_partial", True, False),
    ("compensated", True, False),
    ("unknown_outcome", False, False),
)


def test_simple_tools_persisterer_den_autoritative_receipt_i_eventkilden(
    isolated_runtime, tmp_path,
):
    """No mock: real tool handler -> real completed publisher -> SQLite lookup."""
    from core.eventbus.bus import event_bus
    from core.tools.simple_tools import execute_tool

    path = tmp_path / "receipt.txt"
    path.write_text("receipt-source", encoding="utf-8")
    call_id = f"receipt-{uuid.uuid4().hex[:8]}"
    operation_key = f"op-{uuid.uuid4().hex[:8]}"
    result = execute_tool("read_file", {
        "path": str(path),
        "_runtime_turn_id": "visible-real-receipt",
        "_runtime_tool_use_id": call_id,
        "_runtime_operation_key": operation_key,
        "_runtime_owner": "bjorn",
        "_runtime_workspace": "main",
        "_runtime_execution_target": "server:interactive",
        "_runtime_mandate": "mandate-real",
        "_runtime_round_key": "round-real",
    })
    assert result.get("status", "ok") == "ok"
    event_bus.flush(timeout=5.0)

    receipt = eb.valider_tool_completed_receipt(
        call_id, operation_key, run_id="visible-real-receipt",
    )
    assert receipt["tool"] == "read_file"
    assert receipt["owner"] == "bjorn"
    assert receipt["execution_target"] == "server:interactive"


def _insert_receipt(
    run_id, round_key, call_id, operation_key, scope, *,
    target_call, target_operation, conclusion,
):
    payload = {
        "tool": "verify_file_contains", "status": "ok", "run_id": run_id,
        "round_key": round_key, "tool_use_id": call_id, "call_id": call_id,
        "operation_key": operation_key, "owner": scope["owner"],
        "workspace": scope["workspace"], "execution_target": scope["target"],
        "mandate": scope["mandate"],
        "reconciliation_evidence": {
            "target_call_id": target_call,
            "target_operation_key": target_operation,
            "conclusion": conclusion,
            "detail": f"verifier documented {conclusion}",
            **({"compensation_policy": "policy:test-compensation:v1"}
               if conclusion == "compensated" else {}),
        },
    }
    with eb._conn() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "kind TEXT NOT NULL, payload_json TEXT NOT NULL, created_at TEXT NOT NULL)"
        )
        conn.execute(
            "INSERT INTO events(kind, payload_json, created_at) VALUES (?,?,?)",
            ("tool.completed", json.dumps(payload), "2026-12-08T12:00:00+00:00"),
        )


def _add_verifier(
    run_id, round_key, scope, suffix, *, target_call, target_operation, conclusion,
):
    call_id = f"verify-{suffix}"
    operation_key = f"verify-op-{suffix}"
    assert eb.reserver(
        run_id, round_key, call_id, operation_key=operation_key,
        effect_class="read_only", operation_scope=scope,
        tool_name="verify_file_contains",
    )
    assert eb.noter_dispatch(run_id, round_key, call_id)
    assert eb.afregn(run_id, round_key, call_id=call_id, udfald="ok")
    _insert_receipt(
        run_id, round_key, call_id, operation_key, scope,
        target_call=target_call, target_operation=target_operation,
        conclusion=conclusion,
    )
    return call_id, operation_key


def _reconcile(run_id, target_call, target_op, verifier, conclusion):
    if conclusion == "unknown_outcome":
        return
    verifier_call, verifier_op = verifier
    policy = "policy:test-compensation:v1" if conclusion == "compensated" else ""
    assert eb.afklar_operation(
        run_id, target_op,
        evidens=eb.ReconciliationEvidens(
            call_id=target_call,
            receipt_id=verifier_call,
            receipt_operation_key=verifier_op,
            verified_by="bjorn",
            konklusion=conclusion,
            detalje=f"verifier documented {conclusion}",
            compensation_policy=policy,
        ),
    ) == 1


def _row(run_id, call_id):
    with eb._conn() as conn:
        return conn.execute(
            "SELECT settled, outcome_state, reconciled, receipt "
            "FROM execution_budget_calls WHERE run_id = ? AND call_id = ?",
            (run_id, call_id),
        ).fetchone()


@pytest.mark.parametrize("conclusion,settled,retry_open", CONCLUSIONS)
def test_visible_produktionsvej_settlement_og_retry(
    isolated_runtime, monkeypatch, conclusion, settled, retry_open,
):
    """Visible executor owns dispatch/settlement and consults replay state on retry."""
    from core.tools import simple_tools

    suffix = uuid.uuid4().hex[:8]

    class Run:
        run_id = f"visible-receipt-{suffix}"
        session_id = f"session-{suffix}"
        user_id = "bjorn"
        origin = "interactive"
        autonomous = False
        local_tool_exec = False
        trust_all = False
        user_message = ""

    run = Run()
    monkeypatch.setattr(vte, "_bruger_til_stede", lambda _run: True)
    monkeypatch.setattr(
        eb, "haarde_graenser",
        lambda: eb.Graenser(max_dispatched=10, max_concurrent=5, max_attempts=3),
    )
    sent: list[str] = []

    def unknown_tool(_name, arguments, **_kw):
        sent.append(str(arguments.get("_runtime_tool_use_id") or ""))
        return {
            "status": "unknown_outcome", "outcome_state": "unknown_outcome",
            "outcome_unknown": True, "error": "transport lost after dispatch",
        }

    monkeypatch.setattr(simple_tools, "execute_tool", unknown_tool)
    monkeypatch.setattr(simple_tools, "execute_tool_force", unknown_tool)
    target_args = {"target": f"resource-{suffix}"}
    first = {
        "id": "target-1",
        "function": {"name": "receipt_mutation", "arguments": target_args},
    }
    op_key, scope, _effect, _tool, _idem = vte._operations_kontekst(
        first, run=run, tool_scope="",
    )

    async def execute(calls, round_key):
        out = {}
        async for _ in vte.run_tool_batch(
            calls, run=run, loop=asyncio.get_running_loop(), tool_scope="",
            step_counter=0, heartbeat_interval_s=0.05,
            heartbeat_phase="agentic_tools", out=out, round_key=round_key,
        ):
            pass
        return out

    asyncio.run(execute([first], f"{run.run_id}:round:0"))
    assert _row(run.run_id, "target-1")[:3] == (0, "unknown_outcome", 0)

    verifier = _add_verifier(
        run.run_id, f"{run.run_id}:round:0", scope, suffix,
        target_call="target-1", target_operation=op_key, conclusion=conclusion,
    )
    _reconcile(run.run_id, "target-1", op_key, verifier, conclusion)

    row = _row(run.run_id, "target-1")
    assert bool(row[0]) is settled
    assert row[1] == conclusion
    assert bool(row[2]) is (conclusion != "unknown_outcome")
    if conclusion == "confirmed_partial":
        assert "confirmed_partial" in row[3]
    if conclusion != "unknown_outcome":
        history = eb.reconciliation_historik(run.run_id, op_key)
        assert history[-1]["call_id"] == "target-1"
        assert history[-1]["til_tilstand"] == conclusion
        assert history[-1]["receipt"] == verifier[0]

    def ok_tool(_name, arguments, **_kw):
        sent.append(str(arguments.get("_runtime_tool_use_id") or ""))
        return {"status": "ok", "text": "done"}

    monkeypatch.setattr(simple_tools, "execute_tool", ok_tool)
    monkeypatch.setattr(simple_tools, "execute_tool_force", ok_tool)
    retry = {
        "id": "target-2",
        "function": {"name": "receipt_mutation", "arguments": target_args},
    }
    out = asyncio.run(execute([retry], f"{run.run_id}:round:1"))

    assert ("target-2" in sent) is retry_open
    disposition = out["exec_plan"]["disposition"]["target-2"]
    assert (disposition["status"] == "ok") is retry_open


@pytest.mark.parametrize("conclusion,settled,retry_open", CONCLUSIONS)
def test_ptc_produktionsvej_settlement_og_retry(
    isolated_runtime, monkeypatch, conclusion, settled, retry_open,
):
    """PTC dispatch owns the same ledger contract without a parallel policy."""
    suffix = uuid.uuid4().hex[:8]
    run_id = f"ptc-receipt-{suffix}"
    round_key = f"{run_id}:round:0"
    eb.aabn_runde(run_id, round_key, bestilt=10)
    monkeypatch.setattr("core.tools.tool_scoping.is_tool_allowed", lambda **_: True)
    ctx = pd.for_run(
        run_id=run_id, round_key=round_key, session_id=f"s-{suffix}",
        role="owner", mandate="mandate-1", target="server:ptc",
        owner="bjorn", workspace="main", allow_mutations=True,
        parent_call_id="parent-A",
    )
    args = {"target": f"resource-{suffix}"}
    op_key, scope = eb.byg_operationsnoegle(
        "receipt_mutation", args, owner="bjorn", workspace="main",
        target="server:ptc", session_id=f"s-{suffix}", mandate="mandate-1",
    )

    def lost(_name, _args):
        raise RuntimeError("transport lost after dispatch")

    dispatch = pd.build_dispatch(ctx, execute=lost)
    with pytest.raises(RuntimeError):
        dispatch(Call(1, "receipt_mutation", args))
    assert _row(run_id, "parent-A-1")[:3] == (0, "unknown_outcome", 0)

    verifier = _add_verifier(
        run_id, round_key, scope, suffix,
        target_call="parent-A-1", target_operation=op_key, conclusion=conclusion,
    )
    _reconcile(run_id, "parent-A-1", op_key, verifier, conclusion)
    row = _row(run_id, "parent-A-1")
    assert bool(row[0]) is settled
    assert row[1] == conclusion
    assert bool(row[2]) is (conclusion != "unknown_outcome")

    retry_ctx = pd.for_run(
        run_id=run_id, round_key=round_key, session_id=f"s-{suffix}",
        role="owner", mandate="mandate-1", target="server:ptc",
        owner="bjorn", workspace="main", allow_mutations=True,
        parent_call_id="parent-B",
    )
    retry = pd.build_dispatch(
        retry_ctx, execute=lambda _name, _args: {"status": "ok", "done": True},
    )(Call(2, "receipt_mutation", args))
    assert retry.ok is retry_open


def test_legacy_confirmed_forbruges_konservativt_og_blokerer_replay(
    isolated_runtime,
):
    """Den tvetydige legacy-label må aldrig åbne et nyt mutationsforsøg."""
    suffix = uuid.uuid4().hex[:8]
    run_id, round_key = f"legacy-{suffix}", "round-0"
    scope = {
        "owner": "bjorn", "workspace": "main", "target": "server:legacy",
        "session_id": "s1", "mandate": "mandate-1", "tool_scope": "",
    }
    eb.aabn_runde(run_id, round_key, bestilt=3)
    assert eb.reserver(
        run_id, round_key, "target-1", operation_key="target-op",
        effect_class="non_idempotent_write", operation_scope=scope,
    )
    assert eb.noter_dispatch(run_id, round_key, "target-1")
    assert eb.noter_ukendt_udfald(run_id, round_key, "target-1")
    verifier = _add_verifier(
        run_id, round_key, scope, suffix,
        target_call="target-1", target_operation="target-op", conclusion="confirmed",
    )
    _reconcile(run_id, "target-1", "target-op", verifier, "confirmed")

    assert _row(run_id, "target-1")[:3] == (1, "confirmed", 1)
    assert eb.reserver(
        run_id, round_key, "target-2", operation_key="target-op",
        effect_class="non_idempotent_write", operation_scope=scope,
    ) is False


@pytest.mark.parametrize("cancelled", [False, True])
def test_workflow_checkpoint_reconciles_effect_before_next_step(isolated_runtime, monkeypatch, cancelled):
    from core.runtime.db_agent_wait import block_wakes_for_run, run_is_stopped
    from core.services import agentic_checkpoints as checkpoints
    from importlib import reload

    run_id = f"workflow-{uuid.uuid4().hex[:8]}"
    session_id = f"session-{run_id}"
    scope = dict(owner="bjorn", workspace="main", target="server:ptc",
                 session_id=session_id, mandate="workflow-mandate")
    args = {"target": "first"}
    op_key, operation_scope = eb.byg_operationsnoegle("receipt_mutation", args, **scope)
    effects = []
    monkeypatch.setattr("core.tools.tool_scoping.is_tool_allowed", lambda **_: True)

    def dispatcher(round_key, parent, execute):
        eb.aabn_runde(run_id, round_key, bestilt=10)
        ctx = pd.for_run(run_id=run_id, round_key=round_key, role="owner",
                         parent_call_id=parent, allow_mutations=True, **scope)
        return pd.build_dispatch(ctx, execute=execute, er_afbrudt=lambda: run_is_stopped(run_id))

    def lost(_name, arguments):
        effects.append(arguments["target"])
        raise RuntimeError("effect applied, response lost")

    first_round = f"{run_id}:round:0"
    first = dispatcher(first_round, "first", lost)
    with pytest.raises(RuntimeError):
        first(Call(1, "receipt_mutation", args))
    assert effects == ["first"]
    checkpoints.save_checkpoint(run_id=run_id, session_id=session_id, user_message="workflow",
        provider="mock", model="mock", round_index=0, phase="interrupted", exchanges=[],
        partial_text="first dispatched", evidence={"operation_key": op_key})
    if cancelled:
        block_wakes_for_run(run_id=run_id)
    assert reload(checkpoints).latest_for_session(session_id)["evidence"]["operation_key"] == op_key
    receipt = _add_verifier(run_id, first_round, operation_scope, run_id,
        target_call="first-1", target_operation=op_key, conclusion="confirmed_applied")
    _reconcile(run_id, "first-1", op_key, receipt, "confirmed_applied")
    assert _row(run_id, "first-1")[:3] == (1, "confirmed_applied", 1)

    def apply(_name, arguments):
        effects.append(arguments["target"])
        return {"status": "ok"}

    resumed = dispatcher(f"{run_id}:round:1", "resumed", apply)
    assert not resumed(Call(1, "receipt_mutation", args)).ok
    next_step = resumed(Call(2, "receipt_mutation", {"target": "second"}))
    assert next_step.ok is (not cancelled)
    assert effects == (["first"] if cancelled else ["first", "second"])
