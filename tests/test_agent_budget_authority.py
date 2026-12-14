"""Regressioner for den autoritative agent-tokenpulje."""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest


def test_opbrugt_er_en_egen_tilstand_og_aldrig_ubegraenset(isolated_runtime):
    from core.runtime.db_agent_runtime import create_agent_registry_entry, update_agent_registry_entry
    from core.services.agent_budget import BudgetState, budget_snapshot

    create_agent_registry_entry(
        agent_id="parent-exhausted", budget_tokens=100, tokens_burned=100,
    )

    budget = budget_snapshot("parent-exhausted", "run-parent-exhausted")

    assert budget.state is BudgetState.EXHAUSTED
    assert budget.allocated_tokens == 100
    assert budget.consumed_tokens == 100
    assert budget.reserved_tokens == 0
    assert budget.remaining_tokens == 0
    assert budget.unlimited_authorized is False


def test_ukendt_er_en_egen_tilstand(isolated_runtime):
    from core.services.agent_budget import BudgetState, budget_snapshot

    budget = budget_snapshot("findes-ikke", "run-ukendt")

    assert budget.state is BudgetState.UNKNOWN
    assert budget.allocated_tokens is None
    assert budget.consumed_tokens is None
    assert budget.remaining_tokens is None
    assert budget.unlimited_authorized is False


def test_eksplicit_ubegraenset_kraever_autorisation(isolated_runtime):
    from core.services.agent_budget import (
        BudgetState,
        authorize_run_budget,
        budget_snapshot,
    )

    with pytest.raises(PermissionError):
        authorize_run_budget(
            "run-root", unlimited=True, authorized_by="",
        )
    with pytest.raises(PermissionError):
        authorize_run_budget(
            "run-root", unlimited=True, authorized_by="owner:",
        )

    assert budget_snapshot("jarvis", "run-root").state is BudgetState.UNKNOWN

    authorize_run_budget(
        "run-root", unlimited=True, authorized_by="owner:bjorn",
    )
    budget = budget_snapshot("jarvis", "run-root")
    assert budget.state is BudgetState.UNLIMITED
    assert budget.unlimited_authorized is True
    assert budget.remaining_tokens is None
    child_view = budget_snapshot("vilkaarlig-child", "run-root")
    assert child_view.state is BudgetState.UNKNOWN, (
        "rootens autorisation maa ikke arves af et ikke-root parent-id"
    )


def test_ubegraenset_kan_ikke_overskrive_endelig_tildeling(isolated_runtime):
    from core.services.agent_budget import BudgetState, authorize_run_budget, budget_snapshot

    authorize_run_budget("run-finite", allocated_tokens=10, authorized_by="owner:bjorn")
    with pytest.raises(PermissionError, match="allerede autoriseret"):
        authorize_run_budget("run-finite", unlimited=True, authorized_by="owner:bjorn")
    assert budget_snapshot("jarvis", "run-finite").state is BudgetState.ALLOCATED


def test_tokenautorisation_blokerer_ikke_execution_run_lineage(isolated_runtime):
    from core.runtime.db_core import connect
    from core.services.agent_budget import authorize_run_budget
    from core.services.execution_budget import Graenser, _ensure_run_row

    authorize_run_budget("run-lineage", allocated_tokens=100, authorized_by="owner:bjorn")
    conn = connect()
    _ensure_run_row(
        conn, "run-lineage", g=Graenser(max_dispatched=7), adaptiv=2,
        parent_run_id="ancestor", shared_budget_id="shared", shared_loft=3,
    )
    conn.commit()
    row = conn.execute(
        "SELECT parent_run_id,shared_budget_id,haard_loft,adaptiv_loft,shared_loft "
        "FROM execution_budget_runs WHERE run_id='run-lineage'"
    ).fetchone()
    assert tuple(row) == ("ancestor", "shared", 7, 2, 3)

    _ensure_run_row(
        conn, "run-lineage", g=Graenser(max_dispatched=9), adaptiv=4,
        parent_run_id="anden", shared_budget_id="anden-shared", shared_loft=5,
    )
    conn.commit()
    row = conn.execute(
        "SELECT parent_run_id,shared_budget_id FROM execution_budget_runs "
        "WHERE run_id='run-lineage'"
    ).fetchone()
    assert tuple(row) == ("ancestor", "shared"), "et senere round maa ikke omskrive lineage"


def test_parallel_reservation_er_atomisk_mod_samme_pulje(isolated_runtime):
    from core.runtime.db_agent_runtime import create_agent_registry_entry
    from core.services.agent_budget import budget_snapshot, reserve

    create_agent_registry_entry(agent_id="parent-race", budget_tokens=100)
    barrier = threading.Barrier(2)

    def _reserve(reservation_id: str) -> dict:
        barrier.wait(timeout=5)
        return reserve(
            parent_agent_id="parent-race",
            parent_run_id="run-parent-race",
            reservation_id=reservation_id,
            requested_tokens=100,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(_reserve, ("reservation-a", "reservation-b")))

    assert sorted(result["accepted"] for result in results) == [False, True]
    assert sum(int(result["granted_tokens"]) for result in results) == 100
    state = budget_snapshot("parent-race", "run-parent-race")
    assert state.reserved_tokens == 100
    assert state.remaining_tokens == 0


def test_frigivet_reservation_kan_reserveres_igen_med_samme_id(isolated_runtime):
    from core.runtime.db_agent_runtime import create_agent_registry_entry
    from core.services.agent_budget import budget_snapshot, release, reserve

    create_agent_registry_entry(agent_id="parent-retry", budget_tokens=100)
    first = reserve(
        parent_agent_id="parent-retry", parent_run_id="run-retry",
        reservation_id="reservation-retry", requested_tokens=100,
    )
    assert first["accepted"] is True
    assert release("reservation-retry") is True
    assert budget_snapshot("parent-retry", "run-retry").remaining_tokens == 100

    retry = reserve(
        parent_agent_id="parent-retry", parent_run_id="run-retry",
        reservation_id="reservation-retry", requested_tokens=100,
    )
    assert retry["accepted"] is True
    assert retry["granted_tokens"] == 100
    assert budget_snapshot("parent-retry", "run-retry").reserved_tokens == 100


def test_forladt_ubundet_reservation_udloeber(isolated_runtime):
    from core.runtime.db_agent_runtime import create_agent_registry_entry
    from core.runtime.db_core import connect
    from core.services.agent_budget import budget_snapshot, reserve

    create_agent_registry_entry(agent_id="parent-stale", budget_tokens=100)
    reserve(parent_agent_id="parent-stale", parent_run_id="run-stale",
            reservation_id="stale-a", requested_tokens=100)
    conn = connect()
    conn.execute(
        "UPDATE execution_budget_agent_reservations SET created_at='2020-01-01T00:00:00+00:00' "
        "WHERE reservation_id='stale-a'"
    )
    conn.commit()

    fresh = reserve(parent_agent_id="parent-stale", parent_run_id="run-stale",
                    reservation_id="fresh-b", requested_tokens=100)

    assert fresh["accepted"] is True
    assert budget_snapshot("parent-stale", "run-stale").reserved_tokens == 100


def test_assignment_admission_kraever_aktiv_reservation(isolated_runtime):
    from core.runtime import db_agent_contract as contract
    from core.runtime.db_agent_runtime import create_agent_registry_entry
    from core.services.agent_budget import release, reserve

    create_agent_registry_entry(agent_id="parent-admission", budget_tokens=100)
    create_agent_registry_entry(agent_id="child-admission", parent_agent_id="parent-admission")
    conn = contract._conn()
    conn.execute("UPDATE agent_registry SET owner_user_id='bjorn' WHERE agent_id='child-admission'")
    conn.commit()
    reserve(parent_agent_id="parent-admission", parent_run_id="run-admission",
            reservation_id="reservation-admission", requested_tokens=100)
    assert release("reservation-admission") is True

    with pytest.raises(contract.ContractError, match="reservationen er ikke længere aktiv"):
        contract.accept_assignment(
            agent_id="child-admission", owner_user_id="bjorn",
            origin_session_id="session-admission", goal="må ikke starte",
            parent_agent_id="parent-admission", parent_run_id="run-admission",
            budget={"tokens": 100, "decision": {"reservation_id": "reservation-admission"}},
        )
    count = conn.execute(
        "SELECT COUNT(*) FROM agent_assignments WHERE agent_id='child-admission'"
    ).fetchone()[0]
    assert count == 0


def test_terminal_afregning_er_atomisk_og_idempotent(isolated_runtime):
    from core.runtime import db_agent_contract as contract
    from core.runtime.db_agent_runtime import create_agent_registry_entry, update_agent_registry_entry
    from core.services.agent_budget import budget_snapshot, reserve

    create_agent_registry_entry(agent_id="parent-settle", budget_tokens=1_000)
    create_agent_registry_entry(
        agent_id="child-settle", parent_agent_id="parent-settle",
        budget_tokens=100, tokens_burned=0,
    )
    conn = contract._conn()
    conn.execute(
        "UPDATE agent_registry SET owner_user_id='bjorn' WHERE agent_id='child-settle'"
    )
    conn.commit()

    reservation = reserve(
        parent_agent_id="parent-settle",
        parent_run_id="run-parent-settle",
        reservation_id="reservation-settle",
        requested_tokens=100,
    )
    assert reservation["accepted"] is True
    assignment = contract.accept_assignment(
        agent_id="child-settle",
        owner_user_id="bjorn",
        origin_session_id="session-settle",
        goal="afregn mig",
        parent_agent_id="parent-settle",
        parent_run_id="run-parent-settle",
        budget={
            "tokens": 100,
            "decision": {"reservation_id": "reservation-settle"},
        },
    )
    update_agent_registry_entry("child-settle", tokens_burned_delta=30)

    first = contract.commit_terminal_outcome(
        assignment_id=assignment["assignment_id"], status="completed",
    )
    second = contract.commit_terminal_outcome(
        assignment_id=assignment["assignment_id"], status="completed",
    )

    row = contract._conn().execute(
        "SELECT status, consumed_tokens, assignment_id FROM "
        "execution_budget_agent_reservations WHERE reservation_id='reservation-settle'"
    ).fetchone()
    assert first["committed"] is True
    assert second["committed"] is False
    assert tuple(row) == ("settled", 30, assignment["assignment_id"])
    state = budget_snapshot("parent-settle", "run-parent-settle")
    assert state.consumed_tokens == 30
    assert state.reserved_tokens == 0
    assert state.remaining_tokens == 970

    replay = reserve(
        parent_agent_id="parent-settle",
        parent_run_id="run-parent-settle",
        reservation_id="reservation-settle",
        requested_tokens=100,
    )
    assert replay["accepted"] is True
    assert replay["granted_tokens"] == 100
    replay_state = budget_snapshot("parent-settle", "run-parent-settle")
    assert replay_state.reserved_tokens == 0, "settled replay maa ikke reservere igen"
    assert replay_state.remaining_tokens == 970


def test_sen_tokenopdatering_rekoncilierer_afregnet_cancel(isolated_runtime):
    from core.runtime import db_agent_contract as contract
    from core.runtime.db_agent_runtime import create_agent_registry_entry, update_agent_registry_entry
    from core.services.agent_budget import budget_snapshot, reserve

    create_agent_registry_entry(agent_id="parent-late", budget_tokens=1_000)
    create_agent_registry_entry(
        agent_id="child-late", parent_agent_id="parent-late", budget_tokens=100,
    )
    conn = contract._conn()
    conn.execute("UPDATE agent_registry SET owner_user_id='bjorn' WHERE agent_id='child-late'")
    conn.commit()
    reserve(parent_agent_id="parent-late", parent_run_id="run-late",
            reservation_id="reservation-late", requested_tokens=100)
    assignment = contract.accept_assignment(
        agent_id="child-late", owner_user_id="bjorn", origin_session_id="session-late",
        goal="afregn sent", parent_agent_id="parent-late", parent_run_id="run-late",
        budget={"tokens": 100, "decision": {"reservation_id": "reservation-late"}},
    )
    conn.execute(
        "UPDATE agent_runs SET started_at='2026-12-08T00:00:00+00:00' "
        "WHERE assignment_id=?", (assignment["assignment_id"],),
    )
    conn.commit()
    contract.commit_terminal_outcome(assignment_id=assignment["assignment_id"], status="cancelled")
    pending_row = conn.execute(
        "SELECT status,late_usage_pending FROM execution_budget_agent_reservations "
        "WHERE reservation_id='reservation-late'"
    ).fetchone()
    assert tuple(pending_row) == ("active", 1)
    assert budget_snapshot("parent-late", "run-late").consumed_tokens == 0

    update_agent_registry_entry("child-late", tokens_burned_delta=35)

    state = budget_snapshot("parent-late", "run-late")
    assert state.consumed_tokens == 35
    assert state.remaining_tokens == 965
