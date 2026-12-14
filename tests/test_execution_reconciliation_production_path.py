"""Tests for dispatched-afregning og produktionskobling af execution_reconciliation.

Dækker de fire bærende krav:
1. Manglende eller utilstrækkelig evidens (og ``forbrugt_ms == 0.0``) må aldrig
   afregnes.
2. Evidens-baseret afregning virker for både ``dispatched`` (via
   ``afklar_dispatched_operation``) og ``unknown_outcome`` (via
   ``afklar_operation``), og ``dispatched`` kan aldrig blanket-stemples
   ``confirmed_absent``.
3. Bulk-stempling er umulig — hver række afregnes med egen identitet og evidens.
4. Append-only overgangshistorik bevares i ``execution_budget_transitions``, og
   produktionskalderne (``visible_tool_exec``, ``ptc_dispatch``,
   ``session_boot_reconciler``) kalder mekanismen end-to-end.
"""
from __future__ import annotations

import asyncio
import importlib
import json
import sqlite3
import uuid

import pytest

from core.services import execution_budget as eb
from core.services import execution_reconciliation as er
from core.services import ptc_dispatch as pd
from core.services import visible_tool_exec as vte
from core.services.ptc_bridge import Call


def _scope(run_id: str, owner: str = "bjorn") -> dict[str, str]:
    return {
        "owner": owner,
        "workspace": "main",
        "target": "server:test",
        "session_id": f"sess-{run_id}",
        "mandate": f"mandate-{run_id}",
        "tool_scope": "",
    }


def _insert_tool_completed(payload: dict[str, object], created_at: str = "2026-12-09T12:00:00+00:00") -> int:
    with eb._conn() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS events ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "kind TEXT NOT NULL, payload_json TEXT NOT NULL, created_at TEXT NOT NULL)"
        )
        cur = conn.execute(
            "INSERT INTO events(kind, payload_json, created_at) VALUES (?, ?, ?)",
            ("tool.completed", json.dumps(payload), created_at),
        )
        conn.commit()
        return int(cur.lastrowid)


def _seed_dispatched(
    run_id: str,
    round_key: str,
    call_id: str,
    op_key: str,
    *,
    tool_name: str = "edit_file",
    effect_class: str = "non_idempotent_write",
    scope: dict[str, str] | None = None,
    age_minutes: int = 30,
) -> None:
    try:
        eb.aabn_runde(run_id, round_key, bestilt=10)
    except eb.RundeFindes:
        pass
    assert eb.reserver(
        run_id,
        round_key,
        call_id,
        operation_key=op_key,
        effect_class=effect_class,
        operation_scope=scope or _scope(run_id),
        tool_name=tool_name,
    )
    assert eb.noter_dispatch(run_id, round_key, call_id)
    if age_minutes > 0:
        with eb._conn() as conn:
            conn.execute(
                "UPDATE execution_budget_ledger "
                "SET aabnet_at = datetime('now', ?) "
                "WHERE run_id = ? AND round_key = ?",
                (f"-{int(age_minutes)} minutes", run_id, round_key),
            )
            conn.commit()


def _call_row(run_id: str, call_id: str) -> tuple[int, int, str, int, str]:
    with eb._conn() as conn:
        row = conn.execute(
            "SELECT dispatched, settled, outcome_state, reconciled, receipt "
            "FROM execution_budget_calls WHERE run_id = ? AND call_id = ?",
            (run_id, call_id),
        ).fetchone()
    assert row is not None
    return (int(row[0]), int(row[1]), str(row[2]), int(row[3]), str(row[4]))


# ── 1. Manglende eller utilstrækkelig evidens må aldrig afregnes ──────────────


def test_dispatched_uden_evidens_og_med_nul_forbrugt_ms_afregnes_ikke(isolated_runtime):
    run_id = f"run-noev-{uuid.uuid4().hex[:8]}"
    rk = f"{run_id}:round:0"
    _seed_dispatched(run_id, rk, "c-noev", "op-noev")

    # Bekræft at forbrugt_ms er 0.0 i ledgeren — men det må ALDRIG give afregning.
    assert eb.tilstand(run_id, rk)["forbrugt_ms"] == 0.0

    with pytest.raises(ValueError, match="ingen tool.completed-evidens"):
        er.afklar_dispatched_operation(
            run_id, "op-noev", call_id="c-noev", verified_by="sweep",
        )

    assert _call_row(run_id, "c-noev")[:4] == (1, 0, "dispatched", 0)
    assert er.reconciliation_historik(run_id) == []


@pytest.mark.parametrize(
    "status",
    ["timeout", "accepted", "asked", "approval_requested", "pending", "unknown_outcome", "partial", "", "weird_status"],
)
def test_dispatched_med_ikke_afsluttende_status_forbliver_uafklaret(isolated_runtime, status):
    run_id = f"run-nonterm-{uuid.uuid4().hex[:8]}"
    rk = f"{run_id}:round:0"
    sc = _scope(run_id)
    _seed_dispatched(run_id, rk, "c-1", "op-1", tool_name="Task", scope=sc)
    _insert_tool_completed({
        "tool": "Task",
        "status": status,
        "run_id": run_id,
        "call_id": "c-1",
        "operation_key": "op-1",
        "owner": sc["owner"],
        "workspace": sc["workspace"],
        "execution_target": sc["target"],
        "mandate": sc["mandate"],
    })

    with pytest.raises(ValueError, match="ikke tilstraekkelig afsluttende"):
        er.afklar_dispatched_operation(
            run_id, "op-1", call_id="c-1", verified_by="sweep",
        )

    assert _call_row(run_id, "c-1")[:4] == (1, 0, "dispatched", 0)
    assert er.reconciliation_historik(run_id) == []


def test_dispatched_afviser_confirmed_absent_og_modstridende_evidens(isolated_runtime):
    run_id = f"run-noconfabs-{uuid.uuid4().hex[:8]}"
    rk = f"{run_id}:round:0"
    sc = _scope(run_id)
    _seed_dispatched(run_id, rk, "c-1", "op-1", tool_name="edit_file", scope=sc)
    _insert_tool_completed({
        "tool": "edit_file",
        "status": "guard_blocked",
        "run_id": run_id,
        "call_id": "c-1",
        "operation_key": "op-1",
        "owner": sc["owner"],
        "workspace": sc["workspace"],
        "execution_target": sc["target"],
        "mandate": sc["mandate"],
    })

    with pytest.raises(ValueError, match="confirmed_absent"):
        er.afklar_dispatched_operation(
            run_id, "op-1", call_id="c-1", verified_by="sweep",
            konklusion="confirmed_absent",
        )

    # Forsøg på at overstyre guard_blocked til known_effect afvises også.
    with pytest.raises(ValueError, match="stemmer ikke overens"):
        er.afklar_dispatched_operation(
            run_id, "op-1", call_id="c-1", verified_by="sweep",
            konklusion="known_effect",
        )

    # Rækken er stadig urørt efter afviste forsøg.
    assert _call_row(run_id, "c-1")[:4] == (1, 0, "dispatched", 0)

    # afklar_operation må heller ikke afregne en dispatched-række (egen særskilt vej).
    assert er.afklar_operation(
        run_id,
        "op-1",
        evidens=er.ReconciliationEvidens(
            call_id="c-1",
            receipt_id="c-other",
            receipt_operation_key="op-other",
            verified_by="bjorn",
            konklusion="confirmed_absent",
            detalje="maa ikke ramme dispatched",
        ),
    ) == 0
    assert _call_row(run_id, "c-1")[:4] == (1, 0, "dispatched", 0)


def test_dispatched_afviser_forkert_operation_autoritet_og_duplikater(isolated_runtime):
    run_id = f"run-badbind-{uuid.uuid4().hex[:8]}"
    rk = f"{run_id}:round:0"
    sc = _scope(run_id)

    # 1. Forkert operation_key
    _seed_dispatched(run_id, rk, "c-wrongop", "op-real", tool_name="edit_file", scope=sc)
    _insert_tool_completed({
        "tool": "edit_file", "status": "ok", "run_id": run_id,
        "call_id": "c-wrongop", "operation_key": "op-other",
        "owner": sc["owner"], "workspace": sc["workspace"],
        "execution_target": sc["target"], "mandate": sc["mandate"],
    })
    with pytest.raises(ValueError, match="ikke bundet"):
        er.afklar_dispatched_operation(run_id, "op-real", call_id="c-wrongop", verified_by="sweep")
    assert _call_row(run_id, "c-wrongop")[:4] == (1, 0, "dispatched", 0)

    # 2. Forkert autoritet
    _seed_dispatched(run_id, rk, "c-wrongauth", "op-auth", tool_name="edit_file", scope=sc)
    _insert_tool_completed({
        "tool": "edit_file", "status": "ok", "run_id": run_id,
        "call_id": "c-wrongauth", "operation_key": "op-auth",
        "owner": "intruder", "workspace": sc["workspace"],
        "execution_target": sc["target"], "mandate": sc["mandate"],
    })
    with pytest.raises(ValueError, match="autoritet"):
        er.afklar_dispatched_operation(run_id, "op-auth", call_id="c-wrongauth", verified_by="sweep")
    assert _call_row(run_id, "c-wrongauth")[:4] == (1, 0, "dispatched", 0)

    # 3. Tvetydige duplikat-events
    _seed_dispatched(run_id, rk, "c-dup", "op-dup", tool_name="edit_file", scope=sc)
    for _ in range(2):
        _insert_tool_completed({
            "tool": "edit_file", "status": "ok", "run_id": run_id,
            "call_id": "c-dup", "operation_key": "op-dup",
            "owner": sc["owner"], "workspace": sc["workspace"],
            "execution_target": sc["target"], "mandate": sc["mandate"],
        })
    with pytest.raises(ValueError, match="tvetydig"):
        er.afklar_dispatched_operation(run_id, "op-dup", call_id="c-dup", verified_by="sweep")
    assert _call_row(run_id, "c-dup")[:4] == (1, 0, "dispatched", 0)


# ── 2. Evidens-baseret afregning, replay-værn, idempotens & append-only ──────


def test_dispatched_ok_afregnes_som_known_effect_blokerer_replay_og_bevarer_historik(
    isolated_runtime,
):
    run_id = f"run-ok-{uuid.uuid4().hex[:8]}"
    rk = f"{run_id}:round:0"
    sc = _scope(run_id)
    _seed_dispatched(run_id, rk, "c-ok", "op-write", tool_name="write_file", scope=sc)
    ev_id = _insert_tool_completed({
        "tool": "write_file",
        "status": "ok",
        "run_id": run_id,
        "call_id": "c-ok",
        "operation_key": "op-write",
        "owner": sc["owner"],
        "workspace": sc["workspace"],
        "execution_target": sc["target"],
        "mandate": sc["mandate"],
    })

    assert er.afklar_dispatched_operation(
        run_id, "op-write", call_id="c-ok", verified_by="execution_reconciliation_sweep",
    ) == 1

    # Idempotent 2. kald gør intet og dobbelttæller ikke settled.
    assert er.afklar_dispatched_operation(
        run_id, "op-write", call_id="c-ok", verified_by="execution_reconciliation_sweep",
    ) == 0

    assert _call_row(run_id, "c-ok")[:4] == (1, 1, "known_effect", 1)
    assert eb.tilstand(run_id, rk)["settled"] == 1
    assert eb.tilstand(run_id, rk)["uafgjorte"] == 0
    assert eb.run_tilstand(run_id)["settled"] == 1

    # Replay-værnet holder efter afregning som known_effect.
    assert eb.reserver(
        run_id, rk, "c-ok-retry",
        operation_key="op-write", effect_class="non_idempotent_write",
        operation_scope=sc, tool_name="write_file",
    ) is False

    # Append-only historik i execution_budget_transitions.
    hist = er.reconciliation_historik(run_id, "op-write")
    assert len(hist) == 1
    assert hist[0]["call_id"] == "c-ok"
    assert hist[0]["fra_tilstand"] == "dispatched"
    assert hist[0]["til_tilstand"] == "known_effect"
    assert hist[0]["receipt"] == f"event:{ev_id}:c-ok"
    assert hist[0]["verified_by"] == "execution_reconciliation_sweep"


def test_dispatched_guard_blocked_og_legacy_tool_use_id_virker_uden_confirmed_absent(
    isolated_runtime,
):
    run_id = f"run-legacy-{uuid.uuid4().hex[:8]}"
    rk = f"{run_id}:round:0"
    sc = _scope(run_id)
    _seed_dispatched(run_id, rk, "c-guard", "op-guard", tool_name="edit_file", scope=sc)
    _seed_dispatched(run_id, rk, "c-err", "op-err", tool_name="bash", scope=sc)

    # Legacy event-format (før ddefa6746): tool_use_id + run_id + tool, ingen call_id/op_key.
    _insert_tool_completed({
        "tool": "edit_file",
        "status": "guard_blocked",
        "run_id": run_id,
        "tool_use_id": "c-guard",
    })
    _insert_tool_completed({
        "tool": "bash",
        "status": "failed",
        "run_id": run_id,
        "tool_use_id": "c-err",
    })

    assert er.afklar_dispatched_operation(
        run_id, "op-guard", call_id="c-guard", verified_by="sweep",
    ) == 1
    assert _call_row(run_id, "c-guard")[:4] == (1, 1, "rejected_before_execution", 1)
    assert _call_row(run_id, "c-guard")[2] != "confirmed_absent"

    assert er.afklar_dispatched_operation(
        run_id, "op-err", call_id="c-err", verified_by="sweep",
    ) == 1
    assert _call_row(run_id, "c-err")[:4] == (1, 1, "failed_documented", 1)

    hist = er.reconciliation_historik(run_id)
    assert len(hist) == 2
    assert [(h["call_id"], h["fra_tilstand"], h["til_tilstand"]) for h in hist] == [
        ("c-guard", "dispatched", "rejected_before_execution"),
        ("c-err", "dispatched", "failed_documented"),
    ]


# ── 3. Bulk-stempling er umulig ───────────────────────────────────────────────


def test_bulk_stempling_er_umulig_kun_evidens_raekker_afregnes(isolated_runtime):
    run_id = f"run-nobulk-{uuid.uuid4().hex[:8]}"
    rk = f"{run_id}:round:0"
    sc = _scope(run_id)
    _seed_dispatched(run_id, rk, "c-1", "op-1", tool_name="edit_file", scope=sc, age_minutes=30)
    _seed_dispatched(run_id, rk, "c-2", "op-2", tool_name="edit_file", scope=sc, age_minutes=30)
    _seed_dispatched(run_id, rk, "c-3", "op-3", tool_name="wait_agents", scope=sc, age_minutes=30)
    # Frisk in-flight dispatched-række (åbnet lige nu) i en anden runde.
    rk_fresh = f"{run_id}:round:1"
    _seed_dispatched(run_id, rk_fresh, "c-fresh", "op-fresh", tool_name="edit_file", scope=sc, age_minutes=0)

    _insert_tool_completed({
        "tool": "edit_file", "status": "guard_blocked", "run_id": run_id,
        "call_id": "c-1", "operation_key": "op-1",
        "owner": sc["owner"], "workspace": sc["workspace"],
        "execution_target": sc["target"], "mandate": sc["mandate"],
    })
    _insert_tool_completed({
        "tool": "edit_file", "status": "ok", "run_id": run_id,
        "call_id": "c-2", "operation_key": "op-2",
        "owner": sc["owner"], "workspace": sc["workspace"],
        "execution_target": sc["target"], "mandate": sc["mandate"],
    })
    _insert_tool_completed({
        "tool": "edit_file", "status": "ok", "run_id": run_id,
        "call_id": "c-fresh", "operation_key": "op-fresh",
        "owner": sc["owner"], "workspace": sc["workspace"],
        "execution_target": sc["target"], "mandate": sc["mandate"],
    })
    # c-3 har INGEN tool.completed-event!

    # Enkelt-kald rører kun c-1, ikke c-2 eller c-3.
    assert er.afklar_dispatched_operation(
        run_id, "op-1", call_id="c-1", verified_by="manual-test",
    ) == 1
    assert _call_row(run_id, "c-1")[:4] == (1, 1, "rejected_before_execution", 1)
    assert _call_row(run_id, "c-2")[:4] == (1, 0, "dispatched", 0)
    assert _call_row(run_id, "c-3")[:4] == (1, 0, "dispatched", 0)

    # Sweep tager nu kun den forældede c-2 med evidens; c-3 (ingen evidens) og
    # c-fresh (nyere end min_alder_s=120) forbliver urørte.
    summary = er.reconcile_uafklarede_kald(limit=50, min_alder_s=120.0)
    assert summary["afklaret_dispatched"] == 1
    assert summary["stadig_uafklaret"] >= 2
    assert _call_row(run_id, "c-2")[:4] == (1, 1, "known_effect", 1)
    assert _call_row(run_id, "c-3")[:4] == (1, 0, "dispatched", 0)
    assert _call_row(run_id, "c-fresh")[:4] == (1, 0, "dispatched", 0)

    # Append-only historik har begge separate overgange i rækkefølge.
    hist = er.reconciliation_historik(run_id)
    assert [(h["call_id"], h["til_tilstand"]) for h in hist] == [
        ("c-1", "rejected_before_execution"),
        ("c-2", "known_effect"),
    ]


# ── 4. Produktionskobling: session_boot_reconciler, visible_tool_exec, ptc ───


def test_session_boot_reconciler_kobler_baade_afklar_operation_og_dispatched_ind(
    isolated_runtime, tmp_path, monkeypatch,
):
    from core.runtime import state_store
    from core.runtime.db import set_runtime_state_value

    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path / "state")
    rec = importlib.reload(importlib.import_module("core.services.session_boot_reconciler"))
    monkeypatch.setattr(rec, "_observe", lambda _payload: None)

    run_id = f"run-prod-sweep-{uuid.uuid4().hex[:8]}"
    rk = f"{run_id}:round:0"
    sc = _scope(run_id)

    # 1) unknown_outcome-kald med autoriseret verifier-event (skal gennem afklar_operation)
    _seed_dispatched(run_id, rk, "c-unk", "op-unk", tool_name="write_file", scope=sc, age_minutes=30)
    assert eb.noter_ukendt_udfald(run_id, rk, "c-unk", grund="timeout")
    # Verifier-operation i samme run og autoritet
    assert eb.reserver(
        run_id, rk, "c-ver", operation_key="op-ver",
        effect_class="read_only", operation_scope=sc, tool_name="verify_file_contains",
    )
    assert eb.noter_dispatch(run_id, rk, "c-ver")
    assert eb.afregn(run_id, rk, call_id="c-ver", udfald="ok")
    _insert_tool_completed({
        "tool": "verify_file_contains", "status": "ok", "run_id": run_id,
        "call_id": "c-ver", "operation_key": "op-ver",
        "owner": sc["owner"], "workspace": sc["workspace"],
        "execution_target": sc["target"], "mandate": sc["mandate"],
        "reconciliation_evidence": {
            "target_call_id": "c-unk",
            "target_operation_key": "op-unk",
            "conclusion": "confirmed_applied",
            "detail": "filen indeholder forventet indhold",
        },
    })

    # 2) Forældet dispatched-kald med tool.completed-evidens (skal gennem afklar_dispatched_operation)
    _seed_dispatched(run_id, rk, "c-disp-ev", "op-disp-ev", tool_name="edit_file", scope=sc, age_minutes=30)
    _insert_tool_completed({
        "tool": "edit_file", "status": "guard_blocked", "run_id": run_id,
        "call_id": "c-disp-ev", "operation_key": "op-disp-ev",
        "owner": sc["owner"], "workspace": sc["workspace"],
        "execution_target": sc["target"], "mandate": sc["mandate"],
    })

    # 3) Forældet dispatched-kald UDEN evidens (skal forblive uafklaret)
    _seed_dispatched(run_id, rk, "c-disp-noev", "op-disp-noev", tool_name="wait_agents", scope=sc, age_minutes=30)

    # Boot med session_persistence OFF -> dry-run, INTET må skrives!
    set_runtime_state_value("session_persistence", "off")
    boot_shadow = rec.reconcile_on_boot()
    assert boot_shadow["execution_ledger"]["dry_run"] is True
    assert boot_shadow["execution_ledger"]["afklaret_via_verifier"] == 1
    assert boot_shadow["execution_ledger"]["afklaret_dispatched"] == 1
    assert _call_row(run_id, "c-unk")[:4] == (1, 0, "unknown_outcome", 0)
    assert _call_row(run_id, "c-disp-ev")[:4] == (1, 0, "dispatched", 0)

    # Periodisk sweep (kaldes af cluster_infra i produktion) -> afregner KUN rækker med evidens.
    periodic = rec.ryd_visible_drift_periodisk()
    assert periodic["execution_ledger"]["dry_run"] is False
    assert periodic["execution_ledger"]["afklaret_via_verifier"] == 1
    assert periodic["execution_ledger"]["afklaret_dispatched"] == 1
    assert _call_row(run_id, "c-unk")[:4] == (1, 1, "confirmed_applied", 1)
    assert _call_row(run_id, "c-disp-ev")[:4] == (1, 1, "rejected_before_execution", 1)
    assert _call_row(run_id, "c-disp-noev")[:4] == (1, 0, "dispatched", 0)

    hist = er.reconciliation_historik(run_id)
    assert len(hist) == 2
    assert {(h["call_id"], h["fra_tilstand"], h["til_tilstand"]) for h in hist} == {
        ("c-unk", "unknown_outcome", "confirmed_applied"),
        ("c-disp-ev", "dispatched", "rejected_before_execution"),
    }


def test_visible_tool_exec_kalder_afklar_operation_automatisk_ved_verifier_evidens(
    isolated_runtime, monkeypatch,
):
    from core.tools import simple_tools

    suffix = uuid.uuid4().hex[:8]

    class Run:
        run_id = f"visible-autowire-{suffix}"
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

    target_args = {"target": f"res-{suffix}"}
    first_tc = {"id": "mut-1", "function": {"name": "receipt_mutation", "arguments": target_args}}
    target_op, target_scope, _, _, _ = vte._operations_kontekst(first_tc, run=run, tool_scope="")

    def _unknown_tool(_name, _arguments, **_kw):
        return {
            "status": "unknown_outcome",
            "outcome_state": "unknown_outcome",
            "outcome_unknown": True,
            "error": "transport lost",
        }

    monkeypatch.setattr(simple_tools, "execute_tool", _unknown_tool)
    monkeypatch.setattr(simple_tools, "execute_tool_force", _unknown_tool)

    async def _run_batch(calls, round_key):
        out = {}
        async for _ in vte.run_tool_batch(
            calls, run=run, loop=asyncio.get_running_loop(), tool_scope="",
            step_counter=0, heartbeat_interval_s=0.05,
            heartbeat_phase="agentic_tools", out=out, round_key=round_key,
        ):
            pass
        return out

    asyncio.run(_run_batch([first_tc], f"{run.run_id}:round:0"))
    assert _call_row(run.run_id, "mut-1")[:4] == (1, 0, "unknown_outcome", 0)

    # Runde 1: verifier-værktøj kører gennem visible_tool_exec og returnerer
    # reconciliation_evidence samt persisterer sin tool.completed-event.
    # Bemærk: ingen manuel kald til afklar_operation i testen — produktionsvejen
    # i visible_tool_exec skal selv koble afklar_operation ind!
    verify_tc = {
        "id": "ver-1",
        "function": {"name": "verify_file_contains", "arguments": {"path": f"/tmp/{suffix}"}},
    }
    ver_op, _, _, _, _ = vte._operations_kontekst(verify_tc, run=run, tool_scope="")
    evidence = {
        "target_call_id": "mut-1",
        "target_operation_key": target_op,
        "conclusion": "confirmed_applied",
        "detail": "verifier bekraeftede effekten i produktionsvejen",
    }

    def _verifier_tool(_name, arguments, **_kw):
        _insert_tool_completed({
            "tool": "verify_file_contains",
            "status": "ok",
            "run_id": run.run_id,
            "round_key": f"{run.run_id}:round:1",
            "tool_use_id": "ver-1",
            "call_id": str(arguments.get("_runtime_tool_use_id") or "ver-1"),
            "operation_key": str(arguments.get("_runtime_operation_key") or ver_op),
            "owner": str(arguments.get("_runtime_owner") or target_scope["owner"]),
            "workspace": str(arguments.get("_runtime_workspace") or target_scope["workspace"]),
            "execution_target": str(arguments.get("_runtime_execution_target") or target_scope["target"]),
            "mandate": str(arguments.get("_runtime_mandate") or target_scope["mandate"]),
            "reconciliation_evidence": evidence,
        })
        return {"status": "ok", "exists": True, "reconciliation_evidence": evidence}

    monkeypatch.setattr(simple_tools, "execute_tool", _verifier_tool)
    monkeypatch.setattr(simple_tools, "execute_tool_force", _verifier_tool)

    asyncio.run(_run_batch([verify_tc], f"{run.run_id}:round:1"))

    assert _call_row(run.run_id, "mut-1")[:4] == (1, 1, "confirmed_applied", 1)
    hist = er.reconciliation_historik(run.run_id, target_op)
    assert len(hist) == 1
    assert hist[0]["call_id"] == "mut-1"
    assert hist[0]["til_tilstand"] == "confirmed_applied"
    assert hist[0]["receipt"] == "ver-1"


def test_ptc_dispatch_kalder_afklar_operation_automatisk_ved_verifier_evidens(
    isolated_runtime, monkeypatch,
):
    suffix = uuid.uuid4().hex[:8]
    run_id = f"ptc-autowire-{suffix}"
    round_key = f"{run_id}:round:0"
    eb.aabn_runde(run_id, round_key, bestilt=10)
    monkeypatch.setattr("core.tools.tool_scoping.is_tool_allowed", lambda **_: True)
    ctx = pd.for_run(
        run_id=run_id, round_key=round_key, session_id=f"s-{suffix}",
        role="owner", mandate="mandate-ptc", target="server:ptc",
        owner="bjorn", workspace="main", allow_mutations=True,
        parent_call_id="ptc-A",
    )
    args = {"target": f"res-{suffix}"}
    target_op, _ = eb.byg_operationsnoegle(
        "receipt_mutation", args, owner="bjorn", workspace="main",
        target="server:ptc", session_id=f"s-{suffix}", mandate="mandate-ptc",
    )

    def _lost(_name, _args):
        raise RuntimeError("transport lost")

    with pytest.raises(RuntimeError):
        pd.build_dispatch(ctx, execute=_lost)(Call(1, "receipt_mutation", args))
    assert _call_row(run_id, "ptc-A-1")[:4] == (1, 0, "unknown_outcome", 0)

    evidence = {
        "target_call_id": "ptc-A-1",
        "target_operation_key": target_op,
        "conclusion": "confirmed_absent",
        "detail": "verifier bekraeftede at intet blev skrevet",
    }

    def _verify(_name, call_args):
        _insert_tool_completed({
            "tool": "verify_file_contains",
            "status": "ok",
            "run_id": run_id,
            "round_key": round_key,
            "tool_use_id": call_args["_runtime_tool_use_id"],
            "call_id": call_args["_runtime_tool_use_id"],
            "operation_key": call_args["_runtime_operation_key"],
            "owner": call_args["_runtime_owner"],
            "workspace": call_args["_runtime_workspace"],
            "execution_target": call_args["_runtime_execution_target"],
            "mandate": call_args["_runtime_mandate"],
            "reconciliation_evidence": evidence,
        })
        return {"status": "ok", "reconciliation_evidence": evidence}

    verify_ctx = pd.for_run(
        run_id=run_id, round_key=round_key, session_id=f"s-{suffix}",
        role="owner", mandate="mandate-ptc", target="server:ptc",
        owner="bjorn", workspace="main", allow_mutations=True,
        parent_call_id="ptc-B",
    )
    res = pd.build_dispatch(verify_ctx, execute=_verify)(Call(1, "verify_file_contains", {"path": "/tmp/x"}))
    assert res.ok is True
    assert _call_row(run_id, "ptc-A-1")[:4] == (1, 1, "confirmed_absent", 1)
    hist = er.reconciliation_historik(run_id, target_op)
    assert len(hist) == 1
    assert hist[0]["call_id"] == "ptc-A-1"
    assert hist[0]["til_tilstand"] == "confirmed_absent"
    assert hist[0]["receipt"] == "ptc-B-1"
