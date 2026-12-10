"""Durable, mechanically enforceable mandate for one agent assignment.

The mandate is data, not prose: exact tools, target, workspace roots, resource
limits, ordered side-effect classes, and (since multi-hop delegation) explicit
ancestor-chain links, remaining depth (``max_depth``), fanout (``max_fanout``),
provenance (``authority_kind``, ``issuer_principal``, ``grant_id``), and
revocation state.

Backwards compatibility:
    Existing mandates with ``max_depth = 0`` and ``max_fanout = 0`` mean
    *execution-only, zero onward delegation permitted*. They continue executing
    their own in-scope tools unchanged, and any attempt to delegate onward is
    mechanically refused via ``recursion_guard``.
"""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import UTC, datetime
from typing import Any

from core.runtime.db_core import _now_iso
from core.services import recursion_guard

SIDE_EFFECT_LEVELS = {
    "none": 0,
    "read": 1,
    "worktree-write": 2,
    "external-write": 3,
    "host-write": 4,
    "destructive": 5,
}

AUTHORITY_KINDS = frozenset({"owner_direct", "delegated", "verified_delegated"})
MAX_CHAIN_HOPS = 16


class MandateDelegationError(ValueError):
    """Fail-closed refusal for mandate chain / delegation bound violations.

    Subclasses ``ValueError`` so existing facade callers catching ``ValueError``
    keep working while contract/service layers can inspect ``.code``.
    """

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _add_columns(conn: sqlite3.Connection, table: str, columns: list[tuple[str, str]]) -> None:
    have = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
    for name, decl in columns:
        if name not in have:
            try:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
            except sqlite3.OperationalError as exc:
                if "duplicate column" not in str(exc).lower():
                    raise


def ensure_mandate_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS agent_assignment_mandates (
            mandate_id TEXT PRIMARY KEY,
            assignment_id TEXT NOT NULL UNIQUE,
            owner_user_id TEXT NOT NULL,
            origin_session_id TEXT NOT NULL,
            parent_run_id TEXT NOT NULL DEFAULT '',
            original_mandate_id TEXT NOT NULL DEFAULT '',
            target TEXT NOT NULL,
            workspace_roots_json TEXT NOT NULL DEFAULT '[]',
            allowed_tools_json TEXT NOT NULL DEFAULT '[]',
            tool_policy TEXT NOT NULL,
            granted_side_effect TEXT NOT NULL,
            original_side_effect TEXT NOT NULL,
            budget_tokens INTEGER NOT NULL,
            max_turns INTEGER NOT NULL,
            max_depth INTEGER NOT NULL,
            max_fanout INTEGER NOT NULL,
            deadline_at TEXT NOT NULL,
            expected_result TEXT NOT NULL,
            return_address TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    _add_columns(
        conn,
        "agent_assignment_mandates",
        [
            ("parent_mandate_id", "TEXT NOT NULL DEFAULT ''"),
            ("root_mandate_id", "TEXT NOT NULL DEFAULT ''"),
            ("depth", "INTEGER NOT NULL DEFAULT 0"),
            ("authority_kind", "TEXT NOT NULL DEFAULT 'owner_direct'"),
            ("issuer_principal", "TEXT NOT NULL DEFAULT ''"),
            ("grant_id", "TEXT NOT NULL DEFAULT ''"),
            ("revoked_at", "TEXT NOT NULL DEFAULT ''"),
            ("revoked_reason", "TEXT NOT NULL DEFAULT ''"),
        ],
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_agent_mandate_owner "
        "ON agent_assignment_mandates(owner_user_id, origin_session_id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_agent_mandate_parent "
        "ON agent_assignment_mandates(parent_mandate_id)"
    )


def _conn():
    from core.runtime.db_agent_contract import _conn as contract_conn

    conn = contract_conn()
    ensure_mandate_tables(conn)
    return conn


def _parse_deadline(value: str) -> datetime:
    raw = str(value or "").strip()
    if not raw:
        raise MandateDelegationError("MANDATE_EXPIRED", "deadline mangler")
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise MandateDelegationError("MANDATE_EXPIRED", "deadline kan ikke verificeres") from exc
    if dt.tzinfo is None:
        raise MandateDelegationError("MANDATE_EXPIRED", "deadline mangler tidszone")
    return dt


def _path_inside_roots(value: str, roots: list[str]) -> bool:
    if not roots:
        return True
    if not value or not os.path.isabs(value):
        return False
    real = os.path.realpath(value)
    return any(
        real == os.path.realpath(root) or real.startswith(os.path.realpath(root) + os.sep)
        for root in roots
    )


def _roots_are_subset(child_roots: list[str], parent_roots: list[str]) -> bool:
    if not parent_roots:
        return True
    if not child_roots:
        return False
    return all(_path_inside_roots(r, parent_roots) for r in child_roots)


def _verify_backing_grant(grant_id: str, *, now: datetime) -> dict[str, Any]:
    try:
        from core.services import nexus_delegated_authority as auth

        return auth.verify_grant(grant_id=grant_id, now=now)
    except Exception as exc:
        code = str(getattr(exc, "code", "") or "GRANT_INVALID")
        raise MandateDelegationError(code, str(exc)) from exc


def _get_by_mandate_id_in_tx(conn: sqlite3.Connection, mandate_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM agent_assignment_mandates WHERE mandate_id=?",
        (mandate_id,),
    ).fetchone()
    return None if row is None else _decode(row)


def _count_children_in_tx(conn: sqlite3.Connection, mandate_id: str) -> int:
    row = conn.execute(
        "SELECT COUNT(*) FROM agent_assignment_mandates WHERE parent_mandate_id=?",
        (mandate_id,),
    ).fetchone()
    return int(row[0] if row is not None else 0)


def _verify_chain_in_tx(
    conn: sqlite3.Connection, mandate_id: str, *, now: datetime
) -> list[dict[str, Any]]:
    """Walk leaf -> root and validate every ancestor in the chain fail-closed."""
    mid = str(mandate_id or "").strip()
    if not mid:
        raise MandateDelegationError("INVALID_MANDATE", "mandate_id mangler")

    leaf_to_root: list[dict[str, Any]] = []
    seen: set[str] = set()
    cursor = mid
    while cursor:
        if cursor in seen:
            raise MandateDelegationError("CYCLE_DETECTED", f"cyklus i mandat-kaede ved {cursor}")
        if len(seen) > MAX_CHAIN_HOPS + 1:
            raise MandateDelegationError("MAX_DEPTH_EXCEEDED", "mandat-kaeden overstiger maksimum dybde")
        seen.add(cursor)
        node = _get_by_mandate_id_in_tx(conn, cursor)
        if node is None:
            code = "MANDATE_NOT_FOUND" if not leaf_to_root else "MISSING_ANCESTOR"
            raise MandateDelegationError(code, f"mandat {cursor!r} findes ikke")
        leaf_to_root.append(node)
        cursor = str(node.get("parent_mandate_id") or "").strip()

    chain = list(reversed(leaf_to_root))
    root = chain[0]
    expected_root_id = str(root.get("root_mandate_id") or root["mandate_id"])
    if expected_root_id != root["mandate_id"]:
        raise MandateDelegationError("INVALID_CHAIN", "rod-mandatet har inkonsistent root_mandate_id")

    for idx, node in enumerate(chain):
        if str(node.get("revoked_at") or "").strip():
            reason = str(node.get("revoked_reason") or "").strip()
            raise MandateDelegationError(
                "MANDATE_REVOKED",
                f"mandat {node['mandate_id']} er tilbagekaldt" + (f" ({reason})" if reason else ""),
            )
        if now > _parse_deadline(node["deadline_at"]):
            raise MandateDelegationError("MANDATE_EXPIRED", f"mandat {node['mandate_id']} er udloebet")
        if int(node.get("depth") or 0) != idx:
            raise MandateDelegationError("INVALID_CHAIN", "mandat-dybde matcher ikke kaedelaengden")
        node_root = str(node.get("root_mandate_id") or node["mandate_id"])
        if node_root != root["mandate_id"]:
            raise MandateDelegationError("INVALID_CHAIN", "root_mandate_id matcher ikke kaedens rod")
        gid = str(node.get("grant_id") or "").strip()
        if gid:
            _verify_backing_grant(gid, now=now)
        if idx > 0:
            parent = chain[idx - 1]
            if str(node.get("authority_kind") or "") == "owner_direct":
                raise MandateDelegationError("INVALID_CHAIN", "et child-mandat maa aldrig vaere owner_direct")
            if not recursion_guard.can_spawn(0, max_depth=int(parent["max_depth"])):
                raise MandateDelegationError("MAX_DEPTH_EXCEEDED", "parent-mandatets max_depth er 0")
            if int(node["max_depth"]) > int(parent["max_depth"]) - 1:
                raise MandateDelegationError("MANDATE_SCOPE_EXCEEDED", "child max_depth overstiger parent - 1")
            if int(node["max_fanout"]) > int(parent["max_fanout"]):
                raise MandateDelegationError("MANDATE_SCOPE_EXCEEDED", "child max_fanout overstiger parent")
            if side_effect_exceeds(node["granted_side_effect"], parent["granted_side_effect"]):
                raise MandateDelegationError("MANDATE_SCOPE_EXCEEDED", "child side-effect overstiger parent")
            if side_effect_exceeds(node["original_side_effect"], parent["original_side_effect"]):
                raise MandateDelegationError(
                    "MANDATE_SCOPE_EXCEEDED", "child original_side_effect overstiger parent"
                )
            if int(node["budget_tokens"]) > int(parent["budget_tokens"]):
                raise MandateDelegationError("MANDATE_SCOPE_EXCEEDED", "child budget overstiger parent")
            if _parse_deadline(node["deadline_at"]) > _parse_deadline(parent["deadline_at"]):
                raise MandateDelegationError("MANDATE_SCOPE_EXCEEDED", "child deadline overstiger parent")
            if node["target"] != parent["target"]:
                raise MandateDelegationError("MANDATE_SCOPE_EXCEEDED", "child target matcher ikke parent")
            if not set(node["allowed_tools"]).issubset(set(parent["allowed_tools"])):
                raise MandateDelegationError("MANDATE_SCOPE_EXCEEDED", "child allowed_tools overstiger parent")
            if not _roots_are_subset(node["workspace_roots"], parent["workspace_roots"]):
                raise MandateDelegationError("MANDATE_SCOPE_EXCEEDED", "child workspace_roots overstiger parent")
    return chain


def _validate_delegation_in_tx(
    conn: sqlite3.Connection,
    *,
    parent_mandate_id: str,
    child_mandate: dict[str, Any] | None = None,
    requested_children: int = 1,
    requested_max_depth: int | None = None,
    requested_max_fanout: int | None = None,
    now: datetime,
) -> dict[str, Any]:
    chain = _verify_chain_in_tx(conn, parent_mandate_id, now=now)
    parent = chain[-1]
    used_fanout = _count_children_in_tx(conn, parent["mandate_id"])
    allowed, code, reason = recursion_guard.delegation_hop_allowed(
        remaining_depth=int(parent["max_depth"]),
        used_fanout=used_fanout,
        max_fanout=int(parent["max_fanout"]),
        requested_children=requested_children,
    )
    if not allowed:
        raise MandateDelegationError(code, reason)

    max_child_depth = int(parent["max_depth"]) - 1
    max_child_fanout = int(parent["max_fanout"])
    if requested_max_depth is not None:
        d = int(requested_max_depth)
        if d < 0 or d > max_child_depth:
            raise MandateDelegationError(
                "MAX_DEPTH_EXCEEDED" if d > max_child_depth else "INVALID_DELEGATION_BOUNDS",
                f"anmodet max_depth ({d}) overstiger tilladt restdybde ({max_child_depth})",
            )
    if requested_max_fanout is not None:
        f = int(requested_max_fanout)
        if f < 0 or f > max_child_fanout:
            raise MandateDelegationError(
                "MAX_FANOUT_EXCEEDED" if f > max_child_fanout else "INVALID_DELEGATION_BOUNDS",
                f"anmodet max_fanout ({f}) overstiger parent max_fanout ({max_child_fanout})",
            )

    if child_mandate is not None:
        c_depth_cap = int(child_mandate["max_depth"])
        c_fanout_cap = int(child_mandate["max_fanout"])
        if c_depth_cap < 0 or c_depth_cap > max_child_depth:
            raise MandateDelegationError(
                "MAX_DEPTH_EXCEEDED",
                f"child max_depth ({c_depth_cap}) overstiger parent max_depth - 1 ({max_child_depth})",
            )
        if c_fanout_cap < 0 or c_fanout_cap > max_child_fanout:
            raise MandateDelegationError(
                "MAX_FANOUT_EXCEEDED",
                f"child max_fanout ({c_fanout_cap}) overstiger parent max_fanout ({max_child_fanout})",
            )
        if (c_depth_cap > 0) != (c_fanout_cap > 0):
            raise MandateDelegationError(
                "INVALID_DELEGATION_BOUNDS",
                "max_depth og max_fanout skal begge vaere 0 eller begge > 0",
            )
        expected_depth = int(parent.get("depth") or 0) + 1
        if int(child_mandate.get("depth", expected_depth)) != expected_depth:
            raise MandateDelegationError(
                "INVALID_CHAIN",
                f"child depth skal vaere {expected_depth}",
            )
        expected_root = str(parent.get("root_mandate_id") or parent["mandate_id"])
        child_root = str(child_mandate.get("root_mandate_id") or expected_root)
        if child_root != expected_root:
            raise MandateDelegationError("INVALID_CHAIN", "child root_mandate_id matcher ikke parent")
        if str(child_mandate.get("authority_kind") or "delegated") == "owner_direct":
            raise MandateDelegationError("INVALID_CHAIN", "et child-mandat maa aldrig vaere owner_direct")
        if side_effect_exceeds(child_mandate["granted_side_effect"], parent["granted_side_effect"]):
            raise MandateDelegationError(
                "MANDATE_SCOPE_EXCEEDED",
                f"child side-effect ({child_mandate['granted_side_effect']}) overstiger parent "
                f"({parent['granted_side_effect']})",
            )
        if side_effect_exceeds(child_mandate["original_side_effect"], parent["original_side_effect"]):
            raise MandateDelegationError(
                "MANDATE_SCOPE_EXCEEDED",
                f"child original_side_effect ({child_mandate['original_side_effect']}) overstiger parent "
                f"({parent['original_side_effect']})",
            )
        if str(child_mandate["target"]) != str(parent["target"]):
            raise MandateDelegationError("MANDATE_SCOPE_EXCEEDED", "child target matcher ikke parent")
        if int(child_mandate["budget_tokens"]) > int(parent["budget_tokens"]):
            raise MandateDelegationError("MANDATE_SCOPE_EXCEEDED", "child budget overstiger parent")
        if _parse_deadline(child_mandate["deadline_at"]) > _parse_deadline(parent["deadline_at"]):
            raise MandateDelegationError("MANDATE_SCOPE_EXCEEDED", "child deadline overstiger parent")
        child_tools = set(child_mandate.get("allowed_tools") or [])
        parent_tools = set(parent.get("allowed_tools") or [])
        if not child_tools.issubset(parent_tools):
            extra = sorted(child_tools - parent_tools)
            raise MandateDelegationError(
                "MANDATE_SCOPE_EXCEEDED",
                f"child allowed_tools overstiger parent: {', '.join(extra)}",
            )
        if not _roots_are_subset(
            list(child_mandate.get("workspace_roots") or []),
            list(parent.get("workspace_roots") or []),
        ):
            raise MandateDelegationError(
                "MANDATE_SCOPE_EXCEEDED", "child workspace_roots ligger uden for parent"
            )
        parent_gid = str(parent.get("grant_id") or "").strip()
        child_gid = str(child_mandate.get("grant_id") or "").strip()
        if parent_gid:
            if not child_gid:
                raise MandateDelegationError("INVALID_CHAIN", "child-mandat mangler parentets grant_id")
            if child_gid != parent_gid:
                verified = _verify_backing_grant(child_gid, now=now)
                if parent_gid not in set(verified.get("chain_ids") or ()):
                    raise MandateDelegationError(
                        "INVALID_CHAIN", "child grant_id er ikke en efterkommer af parentets grant_id"
                    )

    return {
        "parent": parent,
        "chain": chain,
        "used_fanout": used_fanout,
        "max_child_depth": max_child_depth,
        "max_child_fanout": max_child_fanout,
    }


def record(*, assignment_id: str, mandate: dict[str, Any]) -> dict[str, Any]:
    """Persist one immutable mandate. A conflicting second value or invalid delegation is refused."""
    required = {
        "mandate_id", "owner_user_id", "origin_session_id", "target", "tool_policy",
        "granted_side_effect", "original_side_effect", "budget_tokens", "max_turns",
        "max_depth", "max_fanout", "deadline_at", "expected_result", "return_address",
    }
    missing = sorted(k for k in required if mandate.get(k) in (None, ""))
    if missing:
        raise ValueError(f"mandate mangler: {', '.join(missing)}")
    for key in ("granted_side_effect", "original_side_effect"):
        if mandate[key] not in SIDE_EFFECT_LEVELS:
            raise ValueError(f"ukendt side-effect-klasse: {mandate[key]}")
    max_depth = int(mandate["max_depth"])
    max_fanout = int(mandate["max_fanout"])
    if max_depth < 0 or max_fanout < 0:
        raise MandateDelegationError("INVALID_DELEGATION_BOUNDS", "max_depth og max_fanout maa ikke vaere negative")
    if (max_depth > 0) != (max_fanout > 0):
        raise MandateDelegationError(
            "INVALID_DELEGATION_BOUNDS",
            "max_depth og max_fanout skal begge vaere 0 eller begge > 0",
        )

    mandate_id = str(mandate["mandate_id"])
    parent_mandate_id = str(mandate.get("parent_mandate_id") or "").strip()
    grant_id = str(mandate.get("grant_id") or "").strip()
    authority_kind = str(
        mandate.get("authority_kind")
        or ("delegated" if parent_mandate_id else "owner_direct")
    ).strip()
    if authority_kind not in AUTHORITY_KINDS:
        raise ValueError(f"ukendt authority_kind: {authority_kind}")
    issuer_principal = str(mandate.get("issuer_principal") or mandate["owner_user_id"]).strip()

    conn = _conn()
    now_dt = datetime.now(UTC)
    conn.execute("BEGIN IMMEDIATE")
    try:
        existing = conn.execute(
            "SELECT * FROM agent_assignment_mandates WHERE assignment_id=?", (assignment_id,),
        ).fetchone()
        if existing is not None:
            old = _decode(existing)
            comparable = {k: old[k] for k in mandate if k in old and k != "created_at"}
            wanted = {k: mandate[k] for k in comparable}
            if comparable != wanted:
                raise ValueError("assignmentet har allerede et andet mandat")
            conn.rollback()
            return old

        root_mandate_id = str(mandate.get("root_mandate_id") or "").strip()
        depth = int(mandate.get("depth") or 0)
        if parent_mandate_id:
            parent_row = _get_by_mandate_id_in_tx(conn, parent_mandate_id)
            if parent_row is None:
                raise MandateDelegationError("MISSING_ANCESTOR", f"parent-mandat {parent_mandate_id!r} findes ikke")
            if not root_mandate_id:
                root_mandate_id = str(parent_row.get("root_mandate_id") or parent_row["mandate_id"])
            if "depth" not in mandate:
                depth = int(parent_row.get("depth") or 0) + 1
            child_check = {
                **mandate,
                "parent_mandate_id": parent_mandate_id,
                "root_mandate_id": root_mandate_id,
                "depth": depth,
                "authority_kind": authority_kind,
                "grant_id": grant_id,
                "max_depth": max_depth,
                "max_fanout": max_fanout,
            }
            _validate_delegation_in_tx(
                conn,
                parent_mandate_id=parent_mandate_id,
                child_mandate=child_check,
                requested_children=1,
                now=now_dt,
            )
        else:
            if not root_mandate_id:
                root_mandate_id = mandate_id
            if depth != 0:
                raise MandateDelegationError("INVALID_CHAIN", "rod-mandat uden parent skal have depth=0")
            if grant_id:
                _verify_backing_grant(grant_id, now=now_dt)

        payload = (
            mandate_id, assignment_id, str(mandate["owner_user_id"]),
            str(mandate["origin_session_id"]), str(mandate.get("parent_run_id") or ""),
            str(mandate.get("original_mandate_id") or ""), str(mandate["target"]),
            json.dumps(sorted(set(mandate.get("workspace_roots") or []))),
            json.dumps(sorted(set(mandate.get("allowed_tools") or []))), str(mandate["tool_policy"]),
            str(mandate["granted_side_effect"]), str(mandate["original_side_effect"]),
            int(mandate["budget_tokens"]), int(mandate["max_turns"]), max_depth,
            max_fanout, str(mandate["deadline_at"]),
            str(mandate["expected_result"]), str(mandate["return_address"]), _now_iso(),
            parent_mandate_id, root_mandate_id, depth, authority_kind, issuer_principal,
            grant_id, "", "",
        )
        conn.execute(
            "INSERT INTO agent_assignment_mandates (mandate_id, assignment_id, owner_user_id, "
            "origin_session_id, parent_run_id, original_mandate_id, target, workspace_roots_json, "
            "allowed_tools_json, tool_policy, granted_side_effect, original_side_effect, "
            "budget_tokens, max_turns, max_depth, max_fanout, deadline_at, expected_result, "
            "return_address, created_at, parent_mandate_id, root_mandate_id, depth, "
            "authority_kind, issuer_principal, grant_id, revoked_at, revoked_reason) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            payload,
        )
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return get(assignment_id=assignment_id) or {}


def _decode(row) -> dict[str, Any]:
    out = {k: row[k] for k in row.keys()}
    out["workspace_roots"] = json.loads(out.pop("workspace_roots_json") or "[]")
    out["allowed_tools"] = json.loads(out.pop("allowed_tools_json") or "[]")
    return out


def get(*, assignment_id: str) -> dict[str, Any] | None:
    row = _conn().execute(
        "SELECT * FROM agent_assignment_mandates WHERE assignment_id=?", (assignment_id,),
    ).fetchone()
    return None if row is None else _decode(row)


def get_by_mandate_id(*, mandate_id: str) -> dict[str, Any] | None:
    row = _conn().execute(
        "SELECT * FROM agent_assignment_mandates WHERE mandate_id=?", (mandate_id,),
    ).fetchone()
    return None if row is None else _decode(row)


def get_for_agent(*, agent_id: str) -> dict[str, Any] | None:
    """Return the mandate for ``agent_id``'s open assignment (or None if unbound/no mandate)."""
    aid = str(agent_id or "").strip()
    if not aid:
        return None
    row = _conn().execute(
        "SELECT m.* FROM agent_assignment_mandates m "
        "JOIN agent_assignments a ON a.assignment_id = m.assignment_id "
        "WHERE a.agent_id=? AND a.status IN ('queued','active','waiting') "
        "ORDER BY a.created_at DESC LIMIT 1",
        (aid,),
    ).fetchone()
    return None if row is None else _decode(row)


def count_children(*, mandate_id: str) -> int:
    return _count_children_in_tx(_conn(), str(mandate_id or "").strip())


def verify_chain(*, mandate_id: str, now: datetime | None = None) -> list[dict[str, Any]]:
    return _verify_chain_in_tx(_conn(), mandate_id, now=now or datetime.now(UTC))


def check_delegation(
    *,
    parent_mandate_id: str,
    child_mandate: dict[str, Any] | None = None,
    requested_children: int = 1,
    requested_max_depth: int | None = None,
    requested_max_fanout: int | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    return _validate_delegation_in_tx(
        _conn(),
        parent_mandate_id=parent_mandate_id,
        child_mandate=child_mandate,
        requested_children=requested_children,
        requested_max_depth=requested_max_depth,
        requested_max_fanout=requested_max_fanout,
        now=now or datetime.now(UTC),
    )


def revoke(*, mandate_id: str, reason: str = "") -> dict[str, Any]:
    """Atomically revoke ``mandate_id`` and all descendant mandates."""
    mid = str(mandate_id or "").strip()
    if not mid:
        raise MandateDelegationError("INVALID_MANDATE", "mandate_id mangler")
    conn = _conn()
    conn.execute("BEGIN IMMEDIATE")
    try:
        if _get_by_mandate_id_in_tx(conn, mid) is None:
            raise MandateDelegationError("MANDATE_NOT_FOUND", f"mandat {mid!r} findes ikke")
        seen: list[str] = []
        visited: set[str] = set()
        queue: list[str] = [mid]
        while queue:
            cur = queue.pop(0)
            if cur in visited:
                continue
            visited.add(cur)
            seen.append(cur)
            rows = conn.execute(
                "SELECT mandate_id FROM agent_assignment_mandates WHERE parent_mandate_id=?",
                (cur,),
            ).fetchall()
            for r in rows:
                cid = str(r["mandate_id"])
                if cid not in visited:
                    queue.append(cid)
        now_iso = _now_iso()
        why = str(reason or "revoked").strip()
        placeholders = ",".join("?" for _ in seen)
        conn.execute(
            f"UPDATE agent_assignment_mandates SET revoked_at=?, revoked_reason=? "
            f"WHERE mandate_id IN ({placeholders}) AND revoked_at=''",
            [now_iso, why, *seen],
        )
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return {"mandate_id": mid, "revoked_ids": seen, "revoked_at": now_iso, "reason": why}


def side_effect_exceeds(actual: str, ceiling: str) -> bool:
    return SIDE_EFFECT_LEVELS.get(actual, SIDE_EFFECT_LEVELS["destructive"]) > SIDE_EFFECT_LEVELS.get(
        ceiling, -1
    )
