"""Durable register for the External Agent Pool — delegations and their lineage.

Two tables, both in the agent-contract database so they live beside the
assignments they point at:

``external_pool_delegations``
    One row per delegation. Binds the verified external principal to the agent,
    assignment and run the engine created, and to the mandate ceiling that was
    checked. The row is the ONLY place «whose run is this» is answered — every
    lifecycle call filters on ``principal_id``.

``external_pool_lineage``
    Append-only trail: principal → agent → mandate → model → tool call →
    result → evidence → resource use. One row per stage. Nothing here is
    updated or deleted, so a lineage can be audited after the fact.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from typing import Any

from core.runtime.db_core import _now_iso

#: The lineage stages, in the order the chain is read.
LINEAGE_STAGES = (
    "principal", "agent", "mandate", "model", "tool_call",
    "result", "evidence", "resource",
)


def ensure_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS external_pool_delegations (
            delegation_id TEXT PRIMARY KEY,
            principal_id TEXT NOT NULL,
            role TEXT NOT NULL,
            agent_id TEXT NOT NULL,
            assignment_id TEXT NOT NULL,
            run_id TEXT NOT NULL DEFAULT '',
            mandate_id TEXT NOT NULL,
            granted_side_effect TEXT NOT NULL,
            principal_ceiling TEXT NOT NULL,
            budget_tokens INTEGER NOT NULL,
            idempotency_key TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL,
            result_text TEXT NOT NULL DEFAULT '',
            result_status TEXT NOT NULL DEFAULT '',
            tokens_used INTEGER NOT NULL DEFAULT 0,
            cost_usd REAL NOT NULL DEFAULT 0,
            settled INTEGER NOT NULL DEFAULT 0,
            cancel_requested_at TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_ext_pool_principal "
        "ON external_pool_delegations(principal_id, created_at)"
    )
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_ext_pool_idem "
        "ON external_pool_delegations(principal_id, idempotency_key) "
        "WHERE idempotency_key != ''"
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS external_pool_lineage (
            seq INTEGER PRIMARY KEY AUTOINCREMENT,
            delegation_id TEXT NOT NULL,
            principal_id TEXT NOT NULL,
            stage TEXT NOT NULL,
            ref TEXT NOT NULL DEFAULT '',
            data_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_ext_pool_lineage "
        "ON external_pool_lineage(delegation_id, seq)"
    )


def _conn() -> sqlite3.Connection:
    from core.runtime.db_agent_contract import _conn as contract_conn

    conn = contract_conn()
    ensure_tables(conn)
    return conn


def _row(r: sqlite3.Row | None) -> dict[str, Any] | None:
    return None if r is None else {k: r[k] for k in r.keys()}


def new_delegation_id() -> str:
    return "xdl-" + uuid.uuid4().hex[:16]


def insert_delegation(row: dict[str, Any]) -> dict[str, Any]:
    now = _now_iso()
    conn = _conn()
    conn.execute(
        "INSERT INTO external_pool_delegations (delegation_id, principal_id, role, agent_id, "
        "assignment_id, run_id, mandate_id, granted_side_effect, principal_ceiling, "
        "budget_tokens, idempotency_key, status, created_at, updated_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (row["delegation_id"], row["principal_id"], row["role"], row["agent_id"],
         row["assignment_id"], row.get("run_id") or "", row["mandate_id"],
         row["granted_side_effect"], row["principal_ceiling"], int(row["budget_tokens"]),
         row.get("idempotency_key") or "", row.get("status") or "accepted", now, now),
    )
    conn.commit()
    return get(row["delegation_id"]) or {}


def get(delegation_id: str) -> dict[str, Any] | None:
    return _row(_conn().execute(
        "SELECT * FROM external_pool_delegations WHERE delegation_id=?",
        (str(delegation_id),)).fetchone())


def get_for_principal(delegation_id: str, principal_id: str) -> dict[str, Any] | None:
    """The delegation — but ONLY if it belongs to this principal.

    Someone else's delegation and a non-existent one both return ``None``, so a
    caller can never learn that another principal's run exists.
    """
    return _row(_conn().execute(
        "SELECT * FROM external_pool_delegations WHERE delegation_id=? AND principal_id=?",
        (str(delegation_id), str(principal_id))).fetchone())


def find_by_key(principal_id: str, idempotency_key: str) -> dict[str, Any] | None:
    if not idempotency_key:
        return None
    return _row(_conn().execute(
        "SELECT * FROM external_pool_delegations WHERE principal_id=? AND idempotency_key=?",
        (str(principal_id), str(idempotency_key))).fetchone())


def list_for_principal(principal_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
    rows = _conn().execute(
        "SELECT * FROM external_pool_delegations WHERE principal_id=? "
        "ORDER BY created_at DESC, delegation_id LIMIT ?",
        (str(principal_id), max(1, min(int(limit), 200)))).fetchall()
    return [dict(r) for r in rows]


def update(delegation_id: str, **fields: Any) -> None:
    allowed = {"run_id", "status", "result_text", "result_status", "tokens_used",
               "cost_usd", "settled", "cancel_requested_at"}
    bad = set(fields) - allowed
    if bad:
        raise ValueError(f"ukendt felt: {sorted(bad)}")
    if not fields:
        return
    sets = ", ".join(f"{k}=?" for k in fields)
    conn = _conn()
    conn.execute(
        f"UPDATE external_pool_delegations SET {sets}, updated_at=? WHERE delegation_id=?",
        (*fields.values(), _now_iso(), delegation_id))
    conn.commit()


def usage_since(principal_id: str, since_iso: str) -> int:
    """Tokens BUDGETED to this principal's delegations since a time.

    Counts the granted budget, not the realised use: a delegation reserves its
    budget the moment it is accepted, so a burst of cheap-looking requests
    cannot slip under a cap that is only checked against past spend.
    """
    r = _conn().execute(
        "SELECT COALESCE(SUM(budget_tokens),0) FROM external_pool_delegations "
        "WHERE principal_id=? AND created_at>=? AND status!='rejected'",
        (str(principal_id), since_iso)).fetchone()
    return int(r[0] or 0)


def active_count(principal_id: str = "") -> int:
    q = ("SELECT COUNT(*) FROM external_pool_delegations WHERE settled=0 "
         "AND status IN ('accepted','running','queued','active','cancel_requested')")
    args: tuple = ()
    if principal_id:
        q += " AND principal_id=?"
        args = (str(principal_id),)
    return int(_conn().execute(q, args).fetchone()[0])


def add_lineage(delegation_id: str, principal_id: str, stage: str, *,
                ref: str = "", data: dict[str, Any] | None = None) -> None:
    if stage not in LINEAGE_STAGES:
        raise ValueError(f"ukendt lineage-trin: {stage}")
    conn = _conn()
    conn.execute(
        "INSERT INTO external_pool_lineage (delegation_id, principal_id, stage, ref, "
        "data_json, created_at) VALUES (?,?,?,?,?,?)",
        (delegation_id, principal_id, stage, str(ref)[:200],
         json.dumps(data or {}, ensure_ascii=False, default=str, sort_keys=True), _now_iso()))
    conn.commit()


def lineage(delegation_id: str) -> list[dict[str, Any]]:
    rows = _conn().execute(
        "SELECT seq, stage, ref, data_json, created_at FROM external_pool_lineage "
        "WHERE delegation_id=? ORDER BY seq", (delegation_id,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        try:
            d["data"] = json.loads(d.pop("data_json") or "{}")
        except ValueError:
            d["data"] = {}
        out.append(d)
    return out
