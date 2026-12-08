"""Authoritative token budgets for delegated agents.

Allocation and own consumption remain in ``agent_registry``.  Run-scoped
authorization is stored on the existing ``execution_budget_runs`` row, while
identity-based reservations live beside the execution budget ledger.  Every
write transaction opens exactly one connection and keeps using it until commit.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Any

from core.runtime.db_core import _now_iso, connect
from core.runtime.db_agent_runtime import _ensure_agent_runtime_tables
from core.services.execution_budget import _ensure as _ensure_execution_budget


class BudgetState(StrEnum):
    """The authority state of a parent token pool."""

    ALLOCATED = "allocated"
    EXHAUSTED = "exhausted"
    UNKNOWN = "unknown"
    UNLIMITED = "unlimited"


@dataclass(frozen=True)
class BudgetSnapshot:
    """Measured budget components; ``None`` means unknown/not finite, never zero."""

    state: BudgetState
    allocated_tokens: int | None
    consumed_tokens: int | None
    reserved_tokens: int
    remaining_tokens: int | None
    unlimited_authorized: bool
    source: str
    reason: str

    def as_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["state"] = self.state.value
        return value


_AUTHORITY_PREFIXES = ("owner:", "runtime:")


def ensure_schema(conn: sqlite3.Connection) -> None:
    """Add agent-token fields to the existing execution-budget schema."""
    _ensure_agent_runtime_tables(conn)
    _ensure_execution_budget(conn)
    for column, definition in (
        ("token_budget_mode", "TEXT NOT NULL DEFAULT 'unknown'"),
        ("token_budget_allocated", "INTEGER NOT NULL DEFAULT 0"),
        ("token_budget_authorized_by", "TEXT NOT NULL DEFAULT ''"),
    ):
        try:
            conn.execute(
                f"ALTER TABLE execution_budget_runs ADD COLUMN {column} {definition}"
            )
        except sqlite3.OperationalError as exc:
            if "duplicate column" not in str(exc).lower():
                raise
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS execution_budget_agent_reservations (
            reservation_id TEXT PRIMARY KEY,
            parent_agent_id TEXT NOT NULL DEFAULT '',
            parent_run_id TEXT NOT NULL DEFAULT '',
            assignment_id TEXT NOT NULL DEFAULT '',
            requested_tokens INTEGER NOT NULL,
            granted_tokens INTEGER NOT NULL,
            consumed_tokens INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL CHECK(status IN ('active','settled','released')),
            decision_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            settled_at TEXT NOT NULL DEFAULT ''
        )
        """
    )
    for column, definition in (
        ("baseline_tokens", "INTEGER NOT NULL DEFAULT 0"),
        ("late_usage_pending", "INTEGER NOT NULL DEFAULT 0"),
    ):
        try:
            conn.execute(
                f"ALTER TABLE execution_budget_agent_reservations ADD COLUMN {column} {definition}"
            )
        except sqlite3.OperationalError as exc:
            if "duplicate column" not in str(exc).lower():
                raise
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_execution_agent_budget_parent "
        "ON execution_budget_agent_reservations(parent_agent_id, parent_run_id, status)"
    )


def _authorized_by(value: str) -> bool:
    authority = str(value or "").strip()
    return any(authority.startswith(prefix) and authority != prefix for prefix in _AUTHORITY_PREFIXES)


def authorize_run_budget(
    run_id: str,
    *,
    allocated_tokens: int | None = None,
    unlimited: bool = False,
    authorized_by: str,
) -> BudgetSnapshot:
    """Persist explicit owner/runtime authority for a root run token pool."""
    if not _authorized_by(authorized_by):
        raise PermissionError("ubegrænset eller tildelt run-budget kræver owner/runtime-autorisation")
    if unlimited and allocated_tokens is not None:
        raise ValueError("run-budget kan ikke være både tildelt og ubegrænset")
    if not unlimited and allocated_tokens is None:
        raise ValueError("et begrænset run-budget kræver allocated_tokens")
    allocated = 0 if allocated_tokens is None else int(allocated_tokens)
    if allocated < 0:
        raise ValueError("allocated_tokens må ikke være negativ")
    rid = str(run_id or "").strip()
    if not rid:
        raise ValueError("run_id er obligatorisk")

    # Læs config før låsen: haarde_graenser() kan selv åbne db_core.connect().
    from core.services.execution_budget import haarde_graenser
    limits = haarde_graenser()
    if limits.utilgaengelig:
        raise RuntimeError("execution-budgetgrænser er utilgængelige")
    conn = connect()
    ensure_schema(conn)
    conn.commit()
    conn.execute("BEGIN IMMEDIATE")
    try:
        existing = conn.execute(
            "SELECT token_budget_mode, token_budget_allocated FROM execution_budget_runs "
            "WHERE run_id=?", (rid,),
        ).fetchone()
        if existing is not None and str(existing["token_budget_mode"] or "unknown") != "unknown":
            old_mode = str(existing["token_budget_mode"])
            old_allocated = int(existing["token_budget_allocated"] or 0)
            new_mode = "unlimited" if unlimited else "allocated"
            if (old_mode, old_allocated) != (new_mode, allocated):
                raise PermissionError("run-budgettet er allerede autoriseret og kan ikke overskrives")
        if existing is None:
            conn.execute(
                "INSERT INTO execution_budget_runs "
                "(run_id,haard_loft,max_seconds,aabnet_at) VALUES (?,?,?,datetime('now'))",
                (rid, int(limits.max_dispatched), float(limits.max_seconds)),
            )
        conn.execute(
            "UPDATE execution_budget_runs SET token_budget_mode=?, "
            "token_budget_allocated=?, token_budget_authorized_by=? WHERE run_id=?",
            ("unlimited" if unlimited else "allocated", allocated, authorized_by, rid),
        )
        snapshot = _snapshot_in_tx(conn, "jarvis", rid)
        conn.commit()
        return snapshot
    except BaseException:
        conn.rollback()
        raise


def _reservation_totals(
    conn: sqlite3.Connection, parent_agent_id: str, parent_run_id: str, *, agent_exists: bool,
) -> tuple[int, int]:
    if agent_exists:
        where, params = "parent_agent_id=?", (parent_agent_id,)
    else:
        where, params = "parent_agent_id=? AND parent_run_id=?", (
            parent_agent_id,
            parent_run_id,
        )
    row = conn.execute(
        "SELECT COALESCE(SUM(CASE WHEN status='active' THEN granted_tokens ELSE 0 END),0), "
        "COALESCE(SUM(CASE WHEN status='settled' THEN consumed_tokens ELSE 0 END),0) "
        f"FROM execution_budget_agent_reservations WHERE {where}",
        params,
    ).fetchone()
    return int(row[0] or 0), int(row[1] or 0)


def _snapshot_in_tx(
    conn: sqlite3.Connection, parent_agent_id: str, parent_run_id: str,
) -> BudgetSnapshot:
    parent = str(parent_agent_id or "").strip()
    run = str(parent_run_id or "").strip()
    agent = conn.execute(
        "SELECT budget_tokens, tokens_burned FROM agent_registry WHERE agent_id=?",
        (parent,),
    ).fetchone()
    agent_exists = agent is not None and int(agent["budget_tokens"] or 0) > 0
    reserved, delegated_consumed = _reservation_totals(
        conn, parent, run, agent_exists=agent_exists,
    )
    if agent_exists:
        allocated = int(agent["budget_tokens"] or 0)
        consumed = int(agent["tokens_burned"] or 0) + delegated_consumed
        remaining = max(0, allocated - consumed - reserved)
        return BudgetSnapshot(
            state=BudgetState.EXHAUSTED if remaining == 0 else BudgetState.ALLOCATED,
            allocated_tokens=allocated,
            consumed_tokens=consumed,
            reserved_tokens=reserved,
            remaining_tokens=remaining,
            unlimited_authorized=False,
            source="agent_registry",
            reason="parentens tildeling minus eget/afregnet forbrug og aktive reservationer",
        )

    # Run-autorisationen tilhører den beskyttede root-identitet. En child med
    # budget_tokens=0 er UKENDT; den må aldrig falde gennem til rootens pulje,
    # selv om den bærer samme parent_run_id.
    run_row = None
    if parent == "jarvis":
        run_row = conn.execute(
            "SELECT token_budget_mode, token_budget_allocated, token_budget_authorized_by "
            "FROM execution_budget_runs WHERE run_id=?",
            (run,),
        ).fetchone()
    if run_row is not None and _authorized_by(str(run_row["token_budget_authorized_by"] or "")):
        mode = str(run_row["token_budget_mode"] or "unknown")
        if mode == "unlimited":
            return BudgetSnapshot(
                state=BudgetState.UNLIMITED,
                allocated_tokens=None,
                consumed_tokens=delegated_consumed,
                reserved_tokens=reserved,
                remaining_tokens=None,
                unlimited_authorized=True,
                source="execution_budget_runs",
                reason="runnet er eksplicit autoriseret ubegrænset",
            )
        if mode == "allocated":
            allocated = int(run_row["token_budget_allocated"] or 0)
            remaining = max(0, allocated - delegated_consumed - reserved)
            return BudgetSnapshot(
                state=BudgetState.EXHAUSTED if remaining == 0 else BudgetState.ALLOCATED,
                allocated_tokens=allocated,
                consumed_tokens=delegated_consumed,
                reserved_tokens=reserved,
                remaining_tokens=remaining,
                unlimited_authorized=False,
                source="execution_budget_runs",
                reason="run-tildeling minus afregnet forbrug og aktive reservationer",
            )

    return BudgetSnapshot(
        state=BudgetState.UNKNOWN,
        allocated_tokens=None,
        consumed_tokens=None,
        reserved_tokens=reserved,
        remaining_tokens=None,
        unlimited_authorized=False,
        source="none",
        reason="ingen autoritativ tildeling eller eksplicit ubegrænset autorisation",
    )


def budget_snapshot(parent_agent_id: str, parent_run_id: str) -> BudgetSnapshot:
    conn = connect()
    ensure_schema(conn)
    conn.commit()
    return _snapshot_in_tx(conn, parent_agent_id, parent_run_id)


def reserve(
    *,
    parent_agent_id: str,
    parent_run_id: str,
    reservation_id: str,
    requested_tokens: int,
    decision: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Atomically reserve up to the currently available authoritative tokens."""
    requested = int(requested_tokens)
    if requested <= 0:
        raise ValueError("requested_tokens skal være positiv")
    key = str(reservation_id or "").strip()
    if not key:
        raise ValueError("reservation_id er obligatorisk")
    parent, run = str(parent_agent_id or "").strip(), str(parent_run_id or "").strip()

    conn = connect()
    ensure_schema(conn)
    conn.commit()
    conn.execute("BEGIN IMMEDIATE")
    try:
        # Et crash mellem reservation og assignment-binding må ikke låse puljen
        # permanent. Bundne/in-flight reservationer berøres aldrig.
        conn.execute(
            "UPDATE execution_budget_agent_reservations SET status='released', settled_at=? "
            "WHERE status='active' AND assignment_id='' "
            "AND datetime(created_at) < datetime('now','-5 minutes')",
            (_now_iso(),),
        )
        prior = conn.execute(
            "SELECT * FROM execution_budget_agent_reservations WHERE reservation_id=?",
            (key,),
        ).fetchone()
        if prior is not None and prior["status"] != "released":
            accepted = prior["status"] in ("active", "settled")
            conn.commit()
            return {
                "accepted": accepted,
                "replayed": True,
                "reservation_id": key,
                "granted_tokens": int(prior["granted_tokens"] if accepted else 0),
                "reason": (
                    f"idempotent {prior['status']} replay"
                    if accepted else f"reservation {prior['status']}"
                ),
            }

        before = _snapshot_in_tx(conn, parent, run)
        if before.state in (BudgetState.UNKNOWN, BudgetState.EXHAUSTED):
            conn.commit()
            return {
                "accepted": False,
                "reservation_id": key,
                "granted_tokens": 0,
                "reason": before.reason,
                "budget": before.as_dict(),
            }
        granted = requested
        if before.state is BudgetState.ALLOCATED:
            granted = min(requested, int(before.remaining_tokens or 0))
        if granted <= 0:
            conn.commit()
            return {
                "accepted": False,
                "reservation_id": key,
                "granted_tokens": 0,
                "reason": "budgettet er opbrugt",
                "budget": before.as_dict(),
            }
        now = _now_iso()
        if prior is not None:
            conn.execute(
                "UPDATE execution_budget_agent_reservations SET parent_agent_id=?, "
                "parent_run_id=?, assignment_id='', requested_tokens=?, granted_tokens=?, "
                "consumed_tokens=0, status='active', decision_json=?, created_at=?, "
                "settled_at='' WHERE reservation_id=? AND status='released'",
                (parent, run, requested, granted, json.dumps(decision or {}), now, key),
            )
        else:
            conn.execute(
                "INSERT INTO execution_budget_agent_reservations "
                "(reservation_id,parent_agent_id,parent_run_id,requested_tokens,granted_tokens,"
                "status,decision_json,created_at) VALUES (?,?,?,?,?,'active',?,?)",
                (key, parent, run, requested, granted, json.dumps(decision or {}), now),
            )
        after = _snapshot_in_tx(conn, parent, run)
        conn.commit()
        return {
            "accepted": True,
            "replayed": False,
            "reservation_id": key,
            "granted_tokens": granted,
            "reason": "eksplicit ubegrænset autorisation"
            if before.state is BudgetState.UNLIMITED
            else "reserveret fra autoritativ restpulje",
            "budget_before": before.as_dict(),
            "budget_after": after.as_dict(),
        }
    except BaseException:
        conn.rollback()
        raise


def release(reservation_id: str) -> bool:
    """Release an active reservation after dispatch was refused."""
    conn = connect()
    ensure_schema(conn)
    conn.commit()
    conn.execute("BEGIN IMMEDIATE")
    try:
        cur = conn.execute(
            "UPDATE execution_budget_agent_reservations SET status='released', settled_at=? "
            "WHERE reservation_id=? AND status='active' AND assignment_id=''",
            (_now_iso(), str(reservation_id)),
        )
        conn.commit()
        return cur.rowcount == 1
    except BaseException:
        conn.rollback()
        raise


def bind_in_tx(conn: sqlite3.Connection, reservation_id: str, assignment_id: str) -> bool:
    """Bind during assignment admission using the caller's transaction."""
    row = conn.execute(
        "SELECT aa.agent_id, ar.tokens_burned FROM agent_assignments aa "
        "JOIN agent_registry ar ON ar.agent_id=aa.agent_id WHERE aa.assignment_id=?",
        (str(assignment_id),),
    ).fetchone()
    if row is None:
        return False
    cur = conn.execute(
        "UPDATE execution_budget_agent_reservations SET "
        "baseline_tokens=CASE WHEN assignment_id='' THEN ? ELSE baseline_tokens END, "
        "assignment_id=? "
        "WHERE reservation_id=? AND status='active' AND assignment_id IN ('',?)",
        (int(row["tokens_burned"] or 0), str(assignment_id),
         str(reservation_id), str(assignment_id)),
    )
    return cur.rowcount == 1


def bind(reservation_id: str, assignment_id: str) -> bool:
    """Adopt a replayed/pre-upgrade assignment into its reservation."""
    conn = connect()
    ensure_schema(conn)
    conn.commit()
    conn.execute("BEGIN IMMEDIATE")
    try:
        bound = bind_in_tx(conn, reservation_id, assignment_id)
        if bound:
            assignment = conn.execute(
                "SELECT agent_id,status FROM agent_assignments WHERE assignment_id=?",
                (str(assignment_id),),
            ).fetchone()
            if assignment is not None and assignment["status"] in (
                "completed", "failed", "cancelled", "timed_out", "declined", "expired",
            ):
                settle_assignment_in_tx(conn, str(assignment_id), str(assignment["agent_id"]))
        conn.commit()
        return bound
    except BaseException:
        conn.rollback()
        raise


def reconcile_agent_consumption(agent_id: str) -> bool:
    """Refresh a settled reservation when usage arrives after cancellation."""
    conn = connect()
    ensure_schema(conn)
    conn.commit()
    conn.execute("BEGIN IMMEDIATE")
    try:
        agent = conn.execute(
            "SELECT tokens_burned FROM agent_registry WHERE agent_id=?", (str(agent_id),),
        ).fetchone()
        if agent is None:
            conn.commit()
            return False
        cur = conn.execute(
            "UPDATE execution_budget_agent_reservations SET "
            "status='settled', consumed_tokens=MAX(0, ?-baseline_tokens), "
            "settled_at=?, late_usage_pending=0 "
            "WHERE assignment_id IN (SELECT assignment_id FROM agent_assignments WHERE agent_id=?) "
            "AND status='active' AND late_usage_pending=1",
            (int(agent["tokens_burned"] or 0), _now_iso(), str(agent_id)),
        )
        conn.commit()
        return cur.rowcount > 0
    except BaseException:
        conn.rollback()
        raise


def settle_assignment_in_tx(
    conn: sqlite3.Connection, assignment_id: str, agent_id: str,
) -> bool:
    """Settle an assignment reservation on the caller's open transaction."""
    row = conn.execute(
        "SELECT budget_json FROM agent_assignments WHERE assignment_id=?",
        (assignment_id,),
    ).fetchone()
    if row is None:
        return False
    try:
        budget = json.loads(row["budget_json"] or "{}")
    except (TypeError, ValueError):  # ugyldig budget-JSON betyder "ingen reservation at afregne": fail-closed, intet frigives
        return False
    reservation_id = str((budget.get("decision") or {}).get("reservation_id") or "")
    if not reservation_id:
        bound = conn.execute(
            "SELECT reservation_id FROM execution_budget_agent_reservations "
            "WHERE assignment_id=? AND status='active'", (assignment_id,),
        ).fetchone()
        reservation_id = str(bound["reservation_id"] or "") if bound is not None else ""
    if not reservation_id:
        return False
    agent = conn.execute(
        "SELECT tokens_burned FROM agent_registry WHERE agent_id=?", (agent_id,)
    ).fetchone()
    reservation = conn.execute(
        "SELECT baseline_tokens FROM execution_budget_agent_reservations "
        "WHERE reservation_id=?", (reservation_id,),
    ).fetchone()
    baseline = int(reservation["baseline_tokens"] or 0) if reservation is not None else 0
    consumed = max(0, (int(agent["tokens_burned"] or 0) if agent is not None else 0) - baseline)
    assignment = conn.execute(
        "SELECT status FROM agent_assignments WHERE assignment_id=?", (assignment_id,),
    ).fetchone()
    started = conn.execute(
        "SELECT 1 FROM agent_runs WHERE assignment_id=? AND started_at!='' "
        "AND COALESCE(finished_at,'')=''",
        (assignment_id,),
    ).fetchone()
    pending = int(
        assignment is not None
        and assignment["status"] in ("cancelled", "timed_out")
        and started is not None
    )
    cur = conn.execute(
        "UPDATE execution_budget_agent_reservations SET status=?, consumed_tokens=?, "
        "assignment_id=?, settled_at=?, late_usage_pending=? "
        "WHERE reservation_id=? AND status='active'",
        ("active" if pending else "settled", consumed, assignment_id,
         _now_iso(), pending, reservation_id),
    )
    return cur.rowcount == 1


def release_assignment_in_tx(conn: sqlite3.Connection, assignment_id: str) -> bool:
    """Release only after the caller proved the bound assignment never started."""
    cur = conn.execute(
        "UPDATE execution_budget_agent_reservations SET status='released', settled_at=? "
        "WHERE assignment_id=? AND status='active'",
        (_now_iso(), str(assignment_id)),
    )
    return cur.rowcount > 0


__all__ = [
    "BudgetSnapshot",
    "BudgetState",
    "authorize_run_budget",
    "bind",
    "bind_in_tx",
    "budget_snapshot",
    "ensure_schema",
    "release",
    "release_assignment_in_tx",
    "reconcile_agent_consumption",
    "reserve",
    "settle_assignment_in_tx",
]
