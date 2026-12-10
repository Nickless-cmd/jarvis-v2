"""Durable SQLite persistence for versioned Nexus delegated authority grants.

Spec: ``docs/specs/2026-12-08-nexus-delegated-authority.md``.
Uses ``core.runtime.db_core.connect`` and ``BEGIN IMMEDIATE`` so grant creation,
fanout counting, root-budget reservation and cascading revocation are serialized
on one authoritative SQLite boundary. No second editable registry exists.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from core.runtime.db_core import _now_iso, connect

_ENSURED: set[str] = set()


def ensure_delegated_grant_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS nexus_delegated_grants (
            grant_id TEXT PRIMARY KEY,
            version INTEGER NOT NULL DEFAULT 1,
            authority_kind TEXT NOT NULL CHECK(authority_kind IN ('owner_direct', 'delegated')),
            root_owner_grant_id TEXT NOT NULL,
            parent_grant_id TEXT,
            issuer_principal TEXT NOT NULL,
            subject_principal TEXT NOT NULL,
            audience TEXT NOT NULL DEFAULT 'jarvis',
            tenant TEXT NOT NULL DEFAULT 'default',
            workspace_roots_json TEXT NOT NULL DEFAULT '[]',
            allowed_operations_json TEXT NOT NULL DEFAULT '[]',
            allowed_tools_json TEXT NOT NULL DEFAULT '[]',
            max_side_effect TEXT NOT NULL,
            can_delegate INTEGER NOT NULL DEFAULT 0,
            max_depth INTEGER NOT NULL DEFAULT 0,
            max_fanout INTEGER NOT NULL DEFAULT 0,
            depth INTEGER NOT NULL DEFAULT 0,
            permitted_delegates_json TEXT NOT NULL DEFAULT '[]',
            budget_tokens INTEGER NOT NULL DEFAULT 0,
            root_reservation_ref TEXT NOT NULL DEFAULT '',
            policy_version TEXT NOT NULL DEFAULT 'v1',
            revocation_epoch INTEGER NOT NULL DEFAULT 1,
            approval_ref TEXT NOT NULL DEFAULT '',
            payload_hash TEXT NOT NULL DEFAULT '',
            issued_at TEXT NOT NULL,
            not_before TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            revoked_at TEXT NOT NULL DEFAULT '',
            revoked_by TEXT NOT NULL DEFAULT '',
            revoked_reason TEXT NOT NULL DEFAULT '',
            audit_ref TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_nexus_grants_parent "
        "ON nexus_delegated_grants(parent_grant_id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_nexus_grants_root "
        "ON nexus_delegated_grants(root_owner_grant_id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_nexus_grants_subject "
        "ON nexus_delegated_grants(subject_principal)"
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS nexus_grant_reservations (
            reservation_id TEXT PRIMARY KEY,
            root_owner_grant_id TEXT NOT NULL,
            grant_id TEXT NOT NULL,
            subject_principal TEXT NOT NULL,
            effect_key TEXT NOT NULL UNIQUE,
            operation TEXT NOT NULL DEFAULT '',
            payload_hash TEXT NOT NULL DEFAULT '',
            reserved_tokens INTEGER NOT NULL,
            settled_tokens INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL CHECK(status IN ('active', 'settled', 'cancelled')),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_nexus_grant_res_root "
        "ON nexus_grant_reservations(root_owner_grant_id, status)"
    )


def _conn() -> sqlite3.Connection:
    from core.runtime import db_core

    conn = connect()
    key = str(db_core.DB_PATH)
    if key not in _ENSURED:
        ensure_delegated_grant_tables(conn)
        conn.commit()
        _ENSURED.add(key)
    return conn


def decode_grant(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    out = {k: row[k] for k in row.keys()}
    out["workspace_roots"] = json.loads(out.pop("workspace_roots_json") or "[]")
    out["allowed_operations"] = json.loads(out.pop("allowed_operations_json") or "[]")
    out["allowed_tools"] = json.loads(out.pop("allowed_tools_json") or "[]")
    out["permitted_delegates"] = json.loads(out.pop("permitted_delegates_json") or "[]")
    out["can_delegate"] = bool(int(out.get("can_delegate") or 0))
    return out


def get_grant_in_tx(conn: sqlite3.Connection, grant_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM nexus_delegated_grants WHERE grant_id=?",
        (grant_id,),
    ).fetchone()
    return decode_grant(row)


def get_grant(grant_id: str) -> dict[str, Any] | None:
    return get_grant_in_tx(_conn(), grant_id)


def list_grants_for_principal(principal_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
    lim = max(1, min(int(limit), 200))
    rows = _conn().execute(
        "SELECT * FROM nexus_delegated_grants "
        "WHERE issuer_principal=? OR subject_principal=? "
        "ORDER BY issued_at DESC, grant_id DESC LIMIT ?",
        (principal_id, principal_id, lim),
    ).fetchall()
    return [g for g in (decode_grant(r) for r in rows) if g is not None]


def count_direct_children_in_tx(conn: sqlite3.Connection, parent_grant_id: str) -> int:
    row = conn.execute(
        "SELECT COUNT(*) FROM nexus_delegated_grants WHERE parent_grant_id=?",
        (parent_grant_id,),
    ).fetchone()
    return int(row[0] if row is not None else 0)


def insert_grant_in_tx(conn: sqlite3.Connection, record: dict[str, Any]) -> dict[str, Any]:
    conn.execute(
        """
        INSERT INTO nexus_delegated_grants (
            grant_id, version, authority_kind, root_owner_grant_id, parent_grant_id,
            issuer_principal, subject_principal, audience, tenant,
            workspace_roots_json, allowed_operations_json, allowed_tools_json,
            max_side_effect, can_delegate, max_depth, max_fanout, depth,
            permitted_delegates_json, budget_tokens, root_reservation_ref,
            policy_version, revocation_epoch, approval_ref, payload_hash,
            issued_at, not_before, expires_at, revoked_at, revoked_by,
            revoked_reason, audit_ref
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            str(record["grant_id"]),
            int(record.get("version", 1)),
            str(record["authority_kind"]),
            str(record["root_owner_grant_id"]),
            record.get("parent_grant_id"),
            str(record["issuer_principal"]),
            str(record["subject_principal"]),
            str(record.get("audience") or "jarvis"),
            str(record.get("tenant") or "default"),
            json.dumps(sorted(set(record.get("workspace_roots") or []))),
            json.dumps(sorted(set(record.get("allowed_operations") or []))),
            json.dumps(sorted(set(record.get("allowed_tools") or []))),
            str(record["max_side_effect"]),
            1 if record.get("can_delegate") else 0,
            int(record.get("max_depth", 0)),
            int(record.get("max_fanout", 0)),
            int(record.get("depth", 0)),
            json.dumps(sorted(set(record.get("permitted_delegates") or []))),
            int(record.get("budget_tokens", 0)),
            str(record.get("root_reservation_ref") or ""),
            str(record.get("policy_version") or "v1"),
            int(record.get("revocation_epoch", 1)),
            str(record.get("approval_ref") or ""),
            str(record.get("payload_hash") or ""),
            str(record["issued_at"]),
            str(record["not_before"]),
            str(record["expires_at"]),
            str(record.get("revoked_at") or ""),
            str(record.get("revoked_by") or ""),
            str(record.get("revoked_reason") or ""),
            str(record.get("audit_ref") or ""),
        ),
    )
    out = get_grant_in_tx(conn, str(record["grant_id"]))
    assert out is not None
    return out


def list_descendant_ids_in_tx(conn: sqlite3.Connection, grant_id: str) -> list[str]:
    """Iterative BFS collecting grant_id and all descendants without infinite loops."""
    seen: list[str] = []
    visited: set[str] = set()
    queue: list[str] = [grant_id]
    while queue:
        current = queue.pop(0)
        if current in visited:
            continue
        visited.add(current)
        seen.append(current)
        children = conn.execute(
            "SELECT grant_id FROM nexus_delegated_grants WHERE parent_grant_id=?",
            (current,),
        ).fetchall()
        for row in children:
            cid = str(row["grant_id"])
            if cid not in visited:
                queue.append(cid)
    return seen


def root_reserved_tokens_in_tx(conn: sqlite3.Connection, root_owner_grant_id: str) -> int:
    row = conn.execute(
        "SELECT COALESCE(SUM(CASE "
        "WHEN status='active' THEN reserved_tokens "
        "WHEN status='settled' THEN settled_tokens "
        "ELSE 0 END), 0) "
        "FROM nexus_grant_reservations WHERE root_owner_grant_id=?",
        (root_owner_grant_id,),
    ).fetchone()
    return int(row[0] if row is not None else 0)


def get_reservation_by_effect_key_in_tx(
    conn: sqlite3.Connection, effect_key: str
) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM nexus_grant_reservations WHERE effect_key=?",
        (effect_key,),
    ).fetchone()
    return None if row is None else {k: row[k] for k in row.keys()}


def insert_reservation_in_tx(conn: sqlite3.Connection, record: dict[str, Any]) -> dict[str, Any]:
    now = _now_iso()
    conn.execute(
        """
        INSERT INTO nexus_grant_reservations (
            reservation_id, root_owner_grant_id, grant_id, subject_principal,
            effect_key, operation, payload_hash, reserved_tokens, settled_tokens,
            status, created_at, updated_at
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            str(record["reservation_id"]),
            str(record["root_owner_grant_id"]),
            str(record["grant_id"]),
            str(record["subject_principal"]),
            str(record["effect_key"]),
            str(record.get("operation") or ""),
            str(record.get("payload_hash") or ""),
            int(record["reserved_tokens"]),
            0,
            "active",
            now,
            now,
        ),
    )
    out = get_reservation_by_effect_key_in_tx(conn, str(record["effect_key"]))
    assert out is not None
    return out
