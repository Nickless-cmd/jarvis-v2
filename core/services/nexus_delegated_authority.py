"""Authoritative Nexus delegated authority service (multi-hop scoped grants).

Spec: ``docs/specs/2026-12-08-nexus-delegated-authority.md`` and
``docs/specs/2026-12-08-jarvis-delegated-authority.md``.

Owns grant issuance, monotonic multi-hop delegation, complete ancestor-chain
verification, serialized root-budget reservations, and cascading revocation.
All depth and fanout checks delegate to ``core.services.recursion_guard``.
Fails closed on any missing ancestor, cycle, widening, revocation, expiry, or
storage error.
"""
from __future__ import annotations

import logging
import os
import sqlite3
import uuid
from datetime import UTC, datetime
from typing import Any

from core.runtime import db_delegated_grants as store
from core.runtime.db_agent_mandate import SIDE_EFFECT_LEVELS, side_effect_exceeds
from core.runtime.db_core import _now_iso
from core.services import recursion_guard

logger = logging.getLogger(__name__)

MAX_CHAIN_HOPS = 16

_DELEGATE_ALLOWED_KEYS = frozenset({
    "parent_grant_id",
    "subject_principal",
    "allowed_operations",
    "allowed_tools",
    "workspace_roots",
    "max_side_effect",
    "can_delegate",
    "max_depth",
    "max_fanout",
    "permitted_delegates",
    "budget_tokens",
    "not_before",
    "expires_at",
    "tenant",
    "audience",
    "approval_ref",
    "payload_hash",
})


class DelegationError(Exception):
    """Fail-closed authority refusal with stable machine-readable code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _audit(event_name: str, payload: dict[str, Any]) -> str:
    ref = f"aud-{uuid.uuid4().hex[:12]}"
    try:
        from core.eventbus.bus import event_bus

        event_bus.publish(event_name, {"audit_ref": ref, **payload})
    except Exception:
        logger.warning("nexus delegated authority audit failed event=%s", event_name, exc_info=True)
    return ref


def _parse_iso(value: str, field_name: str) -> datetime:
    raw = str(value or "").strip()
    if not raw:
        raise DelegationError("INVALID_TIMESTAMP", f"{field_name} mangler")
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise DelegationError("INVALID_TIMESTAMP", f"{field_name} er ikke gyldig ISO-8601") from exc
    if dt.tzinfo is None:
        raise DelegationError("INVALID_TIMESTAMP", f"{field_name} mangler tidszone")
    return dt


def _path_inside_any(path: str, roots: list[str]) -> bool:
    if not roots:
        return True
    if not path or not os.path.isabs(path):
        return False
    real = os.path.realpath(path)
    return any(
        real == os.path.realpath(root) or real.startswith(os.path.realpath(root) + os.sep)
        for root in roots
    )


def _roots_are_subset(child_roots: list[str], parent_roots: list[str]) -> bool:
    if not parent_roots:
        return True
    if not child_roots:
        # Parent restricted workspace roots; child cannot widen to unrestricted [].
        return False
    return all(_path_inside_any(r, parent_roots) for r in child_roots)


def _normalize_list(values: Any, field_name: str) -> list[str]:
    if values is None:
        return []
    if not isinstance(values, (list, tuple, set, frozenset)):
        raise DelegationError("INVALID_PARAMS", f"{field_name} skal vaere en liste")
    out: list[str] = []
    for item in values:
        text = str(item or "").strip()
        if text:
            out.append(text)
    return sorted(set(out))


def _check_side_effect(value: str) -> str:
    se = str(value or "").strip()
    if se not in SIDE_EFFECT_LEVELS:
        raise DelegationError("INVALID_SCOPE", f"ukendt side-effect-klasse: {se!r}")
    return se


def _validate_delegation_bounds(
    *, can_delegate: bool, max_depth: int, max_fanout: int
) -> tuple[bool, int, int]:
    try:
        d = int(max_depth)
        f = int(max_fanout)
    except (TypeError, ValueError) as exc:
        raise DelegationError("INVALID_PARAMS", "max_depth og max_fanout skal vaere heltal") from exc
    if d < 0 or f < 0:
        raise DelegationError("INVALID_PARAMS", "max_depth og max_fanout maa ikke vaere negative")
    if d > MAX_CHAIN_HOPS:
        raise DelegationError("MAX_DEPTH_EXCEEDED", f"max_depth overstiger systemloftet ({MAX_CHAIN_HOPS})")
    if can_delegate and (d <= 0 or f <= 0):
        raise DelegationError(
            "INVALID_DELEGATION_BOUNDS",
            "can_delegate=True kraever baade max_depth > 0 og max_fanout > 0",
        )
    if not can_delegate and (d > 0 or f > 0):
        raise DelegationError(
            "INVALID_DELEGATION_BOUNDS",
            "max_depth/max_fanout > 0 kraever can_delegate=True",
        )
    return bool(can_delegate), d, f


def _walk_and_validate_chain_in_tx(
    conn: sqlite3.Connection,
    grant_id: str,
    *,
    now: datetime,
    require_can_delegate_on_all: bool = False,
) -> list[dict[str, Any]]:
    """Walk leaf -> root and return ``[root, ..., leaf]`` after full validation.

    Verifies every link, detects cycles and missing ancestors, checks expiry,
    not_before, revocation, monotonic narrowing, and root authority_kind.
    """
    gid = str(grant_id or "").strip()
    if not gid:
        raise DelegationError("INVALID_GRANT", "grant_id mangler")

    chain_leaf_to_root: list[dict[str, Any]] = []
    seen: set[str] = set()
    cursor = gid
    while cursor:
        if cursor in seen:
            raise DelegationError("CYCLE_DETECTED", f"cyklus i grant-kaeden ved {cursor}")
        if len(seen) > MAX_CHAIN_HOPS + 1:
            raise DelegationError("MAX_DEPTH_EXCEEDED", "grant-kaeden overstiger maksimum dybde")
        seen.add(cursor)
        node = store.get_grant_in_tx(conn, cursor)
        if node is None:
            code = "GRANT_NOT_FOUND" if not chain_leaf_to_root else "MISSING_ANCESTOR"
            raise DelegationError(code, f"grant {cursor!r} findes ikke")
        chain_leaf_to_root.append(node)
        cursor = str(node.get("parent_grant_id") or "").strip()

    chain = list(reversed(chain_leaf_to_root))
    root = chain[0]
    if root["authority_kind"] != "owner_direct":
        raise DelegationError("INVALID_ROOT", "rod-grant skal have authority_kind='owner_direct'")
    if root["root_owner_grant_id"] != root["grant_id"] or root.get("parent_grant_id"):
        raise DelegationError("INVALID_CHAIN", "rod-grant har ugyldig root/parent-reference")
    if int(root["depth"]) != 0:
        raise DelegationError("INVALID_CHAIN", "rod-grant skal have depth=0")

    for idx, node in enumerate(chain):
        if str(node.get("revoked_at") or "").strip():
            raise DelegationError(
                "GRANT_REVOKED",
                f"grant {node['grant_id']} i kaeden er tilbagekaldt"
                + (f" ({node['revoked_reason']})" if node.get("revoked_reason") else ""),
            )
        nb = _parse_iso(node["not_before"], "not_before")
        exp = _parse_iso(node["expires_at"], "expires_at")
        if now < nb:
            raise DelegationError("GRANT_NOT_YET_VALID", f"grant {node['grant_id']} er ikke aktivt endnu")
        if now > exp:
            raise DelegationError("GRANT_EXPIRED", f"grant {node['grant_id']} er udloebet")
        if node["root_owner_grant_id"] != root["grant_id"]:
            raise DelegationError("INVALID_CHAIN", "root_owner_grant_id stemmer ikke med roden")
        if int(node["depth"]) != idx:
            raise DelegationError("INVALID_CHAIN", "grant-dybde stemmer ikke med kaedelaengden")
        is_ancestor = idx < len(chain) - 1
        if (is_ancestor or require_can_delegate_on_all) and not node["can_delegate"]:
            raise DelegationError(
                "DELEGATION_NOT_PERMITTED",
                f"grant {node['grant_id']} tillader ikke videre delegering",
            )
        if idx > 0:
            parent = chain[idx - 1]
            if node["authority_kind"] != "delegated":
                raise DelegationError("INVALID_CHAIN", "et child-grant maa aldrig vaere owner_direct")
            if node["issuer_principal"] != parent["subject_principal"]:
                raise DelegationError("INVALID_CHAIN", "issuer matcher ikke parent subject")
            if node["tenant"] != parent["tenant"]:
                raise DelegationError("TENANT_MISMATCH", "tenant afviger fra parent-grant")
            if node["audience"] != parent["audience"]:
                raise DelegationError("AUDIENCE_MISMATCH", "audience afviger fra parent-grant")
            if not recursion_guard.can_spawn(0, max_depth=int(parent["max_depth"])):
                raise DelegationError("MAX_DEPTH_EXCEEDED", "parent-grant har max_depth=0")
            if int(node["max_depth"]) > int(parent["max_depth"]) - 1:
                raise DelegationError("SCOPE_WIDENING", "child max_depth overstiger parent max_depth - 1")
            if int(node["max_fanout"]) > int(parent["max_fanout"]):
                raise DelegationError("SCOPE_WIDENING", "child max_fanout overstiger parent max_fanout")
            if side_effect_exceeds(node["max_side_effect"], parent["max_side_effect"]):
                raise DelegationError("SCOPE_WIDENING", "child side-effect overstiger parent")
            if int(node["budget_tokens"]) > int(parent["budget_tokens"]):
                raise DelegationError("BUDGET_WIDENING", "child budget overstiger parent")
            if _parse_iso(node["expires_at"], "expires_at") > _parse_iso(parent["expires_at"], "expires_at"):
                raise DelegationError("EXPIRY_WIDENING", "child udløb overstiger parent")
            if _parse_iso(node["not_before"], "not_before") < _parse_iso(parent["not_before"], "not_before"):
                raise DelegationError("EXPIRY_WIDENING", "child not_before er foer parent")
            if parent["allowed_operations"] and not set(node["allowed_operations"]).issubset(
                set(parent["allowed_operations"])
            ):
                raise DelegationError("SCOPE_WIDENING", "child operationer overstiger parent")
            if parent["allowed_tools"] and not set(node["allowed_tools"]).issubset(
                set(parent["allowed_tools"])
            ):
                raise DelegationError("SCOPE_WIDENING", "child vaerktoejer overstiger parent")
            if not _roots_are_subset(node["workspace_roots"], parent["workspace_roots"]):
                raise DelegationError("SCOPE_WIDENING", "child workspace_roots overstiger parent")
            if parent["permitted_delegates"] and node["subject_principal"] not in set(
                parent["permitted_delegates"]
            ):
                raise DelegationError("DELEGATE_NOT_PERMITTED", "subject er ikke tilladt af parent-grant")
    return chain


def _intersect_chain_scope(chain: list[dict[str, Any]]) -> dict[str, Any]:
    root = chain[0]
    eff_ops = set(root["allowed_operations"])
    eff_tools = set(root["allowed_tools"])
    eff_roots = list(root["workspace_roots"])
    eff_side_effect = root["max_side_effect"]
    eff_budget = int(root["budget_tokens"])
    eff_expires = root["expires_at"]
    for node in chain[1:]:
        eff_ops &= set(node["allowed_operations"])
        eff_tools &= set(node["allowed_tools"])
        if node["workspace_roots"]:
            eff_roots = list(node["workspace_roots"])
        if side_effect_exceeds(eff_side_effect, node["max_side_effect"]):
            eff_side_effect = node["max_side_effect"]
        eff_budget = min(eff_budget, int(node["budget_tokens"]))
        if _parse_iso(node["expires_at"], "expires_at") < _parse_iso(eff_expires, "expires_at"):
            eff_expires = node["expires_at"]
    return {
        "tenant": root["tenant"],
        "audience": root["audience"],
        "allowed_operations": sorted(eff_ops),
        "allowed_tools": sorted(eff_tools),
        "workspace_roots": sorted(set(eff_roots)),
        "max_side_effect": eff_side_effect,
        "budget_tokens": eff_budget,
        "expires_at": eff_expires,
    }


def issue_root_grant(
    *,
    issuer_principal: str,
    issuer_role: str,
    subject_principal: str,
    allowed_operations: list[str] | tuple[str, ...] = (),
    allowed_tools: list[str] | tuple[str, ...] = (),
    workspace_roots: list[str] | tuple[str, ...] = (),
    max_side_effect: str = "read",
    can_delegate: bool = False,
    max_depth: int = 0,
    max_fanout: int = 0,
    permitted_delegates: list[str] | tuple[str, ...] = (),
    budget_tokens: int = 0,
    expires_at: str,
    not_before: str = "",
    tenant: str = "default",
    audience: str = "jarvis",
    policy_version: str = "v1",
    approval_ref: str = "",
    payload_hash: str = "",
) -> dict[str, Any]:
    """Issue a root ``owner_direct`` grant. Strictly owner-only."""
    issuer = str(issuer_principal or "").strip()
    role = str(issuer_role or "").strip().lower()
    subject = str(subject_principal or "").strip()
    if role != "owner" or not issuer:
        raise DelegationError(
            "OWNER_APPROVAL_REQUIRED",
            "kun en autentificeret ejer (role='owner') kan udstede et owner_direct root-grant",
        )
    if not subject:
        raise DelegationError("INVALID_PARAMS", "subject_principal er obligatorisk")
    se = _check_side_effect(max_side_effect)
    can_del, depth_cap, fanout_cap = _validate_delegation_bounds(
        can_delegate=can_delegate, max_depth=max_depth, max_fanout=max_fanout
    )
    budget = int(budget_tokens)
    if budget < 0:
        raise DelegationError("INVALID_PARAMS", "budget_tokens maa ikke vaere negativ")
    now_iso = _now_iso()
    nb_iso = str(not_before or now_iso).strip()
    nb_dt = _parse_iso(nb_iso, "not_before")
    exp_dt = _parse_iso(expires_at, "expires_at")
    if exp_dt <= nb_dt:
        raise DelegationError("INVALID_TIMESTAMP", "expires_at skal ligge efter not_before")

    grant_id = f"grt-{uuid.uuid4().hex[:16]}"
    audit_ref = _audit(
        "nexus.grant_issued",
        {
            "grant_id": grant_id,
            "authority_kind": "owner_direct",
            "issuer_principal": issuer,
            "subject_principal": subject,
            "max_depth": depth_cap,
            "max_fanout": fanout_cap,
        },
    )
    record = {
        "grant_id": grant_id,
        "version": 1,
        "authority_kind": "owner_direct",
        "root_owner_grant_id": grant_id,
        "parent_grant_id": None,
        "issuer_principal": issuer,
        "subject_principal": subject,
        "audience": str(audience or "jarvis").strip() or "jarvis",
        "tenant": str(tenant or "default").strip() or "default",
        "workspace_roots": _normalize_list(workspace_roots, "workspace_roots"),
        "allowed_operations": _normalize_list(allowed_operations, "allowed_operations"),
        "allowed_tools": _normalize_list(allowed_tools, "allowed_tools"),
        "max_side_effect": se,
        "can_delegate": can_del,
        "max_depth": depth_cap,
        "max_fanout": fanout_cap,
        "depth": 0,
        "permitted_delegates": _normalize_list(permitted_delegates, "permitted_delegates"),
        "budget_tokens": budget,
        "root_reservation_ref": f"root-res:{grant_id}",
        "policy_version": str(policy_version or "v1").strip() or "v1",
        "revocation_epoch": 1,
        "approval_ref": str(approval_ref or "").strip(),
        "payload_hash": str(payload_hash or "").strip(),
        "issued_at": now_iso,
        "not_before": nb_iso,
        "expires_at": str(expires_at).strip(),
        "audit_ref": audit_ref,
    }
    conn = store._conn()
    conn.execute("BEGIN IMMEDIATE")
    try:
        saved = store.insert_grant_in_tx(conn, record)
        conn.commit()
        return saved
    except BaseException:
        conn.rollback()
        raise


def delegate_grant(
    *,
    caller_principal: str,
    params: dict[str, Any],
    now: datetime | None = None,
) -> dict[str, Any]:
    """Issue a strictly narrowed child grant (``authority_kind='delegated'``)."""
    caller = str(caller_principal or "").strip()
    if not caller:
        raise DelegationError("DENIED", "mangler autentificeret principal")
    if not isinstance(params, dict):
        raise DelegationError("INVALID_PARAMS", "params skal vaere et objekt")
    unknown = sorted(set(params.keys()) - _DELEGATE_ALLOWED_KEYS)
    if unknown:
        raise DelegationError(
            "UNKNOWN_AUTHORITY_FIELD",
            f"ukendte autoritetsfelter afvist fail-closed: {', '.join(unknown)}",
        )
    parent_id = str(params.get("parent_grant_id") or "").strip()
    subject = str(params.get("subject_principal") or "").strip()
    if not parent_id or not subject:
        raise DelegationError("INVALID_PARAMS", "parent_grant_id og subject_principal er obligatoriske")
    if subject == caller:
        raise DelegationError("SELF_DELEGATION", "en principal kan ikke delegere et grant til sig selv")

    now_dt = now or datetime.now(UTC)
    conn = store._conn()
    conn.execute("BEGIN IMMEDIATE")
    try:
        chain = _walk_and_validate_chain_in_tx(
            conn, parent_id, now=now_dt, require_can_delegate_on_all=True
        )
        parent = chain[-1]
        if parent["subject_principal"] != caller:
            raise DelegationError(
                "CALLER_NOT_SUBJECT",
                "kun parent-grantets autentificerede subject maa delegere videre",
            )
        # Reject cycles across principals (delegating back to an ancestor issuer).
        ancestor_principals = {n["issuer_principal"] for n in chain} | {n["subject_principal"] for n in chain}
        if subject in ancestor_principals:
            raise DelegationError(
                "CYCLE_DETECTED",
                f"delegation til {subject!r} danner en cyklus i principal-kaeden",
            )
        if parent["permitted_delegates"] and subject not in set(parent["permitted_delegates"]):
            raise DelegationError(
                "DELEGATE_NOT_PERMITTED",
                f"{subject!r} er ikke blandt parent-grantets permitted_delegates",
            )

        used_fanout = store.count_direct_children_in_tx(conn, parent_id)
        allowed, code, reason = recursion_guard.delegation_hop_allowed(
            remaining_depth=int(parent["max_depth"]),
            used_fanout=used_fanout,
            max_fanout=int(parent["max_fanout"]),
            requested_children=1,
        )
        if not allowed:
            raise DelegationError(code, reason)

        # Child bounds: strictly monotonic narrowing; defaults to execution-only (0, 0).
        child_can_delegate = bool(params.get("can_delegate", False))
        raw_depth = params.get("max_depth")
        raw_fanout = params.get("max_fanout")
        child_max_depth = 0 if raw_depth is None else int(raw_depth)
        child_max_fanout = 0 if raw_fanout is None else int(raw_fanout)
        if raw_depth is not None or raw_fanout is not None:
            if "can_delegate" not in params and (child_max_depth > 0 or child_max_fanout > 0):
                child_can_delegate = True
        child_can_delegate, child_max_depth, child_max_fanout = _validate_delegation_bounds(
            can_delegate=child_can_delegate,
            max_depth=child_max_depth,
            max_fanout=child_max_fanout,
        )
        if child_max_depth > int(parent["max_depth"]) - 1:
            raise DelegationError(
                "SCOPE_WIDENING",
                f"child max_depth ({child_max_depth}) overstiger parent max_depth - 1 "
                f"({int(parent['max_depth']) - 1})",
            )
        if child_max_fanout > int(parent["max_fanout"]):
            raise DelegationError(
                "SCOPE_WIDENING",
                f"child max_fanout ({child_max_fanout}) overstiger parent max_fanout ({parent['max_fanout']})",
            )

        tenant = str(params.get("tenant") or parent["tenant"]).strip()
        audience = str(params.get("audience") or parent["audience"]).strip()
        if tenant != parent["tenant"]:
            raise DelegationError("TENANT_MISMATCH", "kan ikke aendre tenant ved delegation")
        if audience != parent["audience"]:
            raise DelegationError("AUDIENCE_MISMATCH", "kan ikke aendre audience ved delegation")

        child_ops = (
            _normalize_list(params["allowed_operations"], "allowed_operations")
            if "allowed_operations" in params
            else list(parent["allowed_operations"])
        )
        if parent["allowed_operations"] and not set(child_ops).issubset(set(parent["allowed_operations"])):
            raise DelegationError("SCOPE_WIDENING", "child allowed_operations overstiger parent-grant")

        child_tools = (
            _normalize_list(params["allowed_tools"], "allowed_tools")
            if "allowed_tools" in params
            else list(parent["allowed_tools"])
        )
        if parent["allowed_tools"] and not set(child_tools).issubset(set(parent["allowed_tools"])):
            raise DelegationError("SCOPE_WIDENING", "child allowed_tools overstiger parent-grant")

        child_roots = (
            _normalize_list(params["workspace_roots"], "workspace_roots")
            if "workspace_roots" in params
            else list(parent["workspace_roots"])
        )
        if not _roots_are_subset(child_roots, parent["workspace_roots"]):
            raise DelegationError("SCOPE_WIDENING", "child workspace_roots ligger uden for parent-grant")

        child_se = _check_side_effect(str(params.get("max_side_effect") or parent["max_side_effect"]))
        if child_se == "destructive":
            raise DelegationError(
                "OWNER_APPROVAL_REQUIRED",
                "delegated grant kan ikke udstede destructive side-effect uden ejer-godkendelse",
            )
        if side_effect_exceeds(child_se, parent["max_side_effect"]):
            raise DelegationError(
                "SCOPE_WIDENING",
                f"child max_side_effect ({child_se}) overstiger parent ({parent['max_side_effect']})",
            )

        child_delegates = (
            _normalize_list(params["permitted_delegates"], "permitted_delegates")
            if "permitted_delegates" in params
            else list(parent["permitted_delegates"])
        )
        if parent["permitted_delegates"] and not set(child_delegates).issubset(
            set(parent["permitted_delegates"])
        ):
            raise DelegationError(
                "SCOPE_WIDENING", "child permitted_delegates overstiger parent-grant"
            )

        child_budget = (
            int(params["budget_tokens"])
            if params.get("budget_tokens") is not None
            else int(parent["budget_tokens"])
        )
        if child_budget < 0 or child_budget > int(parent["budget_tokens"]):
            raise DelegationError(
                "BUDGET_WIDENING",
                f"child budget_tokens ({child_budget}) overstiger parent ({parent['budget_tokens']})",
            )

        now_iso = now_dt.isoformat()
        child_nb = str(params.get("not_before") or now_iso).strip()
        child_exp = str(params.get("expires_at") or parent["expires_at"]).strip()
        nb_dt = _parse_iso(child_nb, "not_before")
        exp_dt = _parse_iso(child_exp, "expires_at")
        parent_nb = _parse_iso(parent["not_before"], "not_before")
        parent_exp = _parse_iso(parent["expires_at"], "expires_at")
        if nb_dt < parent_nb:
            raise DelegationError("EXPIRY_WIDENING", "child not_before maa ikke ligge foer parent")
        if exp_dt > parent_exp:
            raise DelegationError("EXPIRY_WIDENING", "child expires_at maa ikke overstige parent")
        if exp_dt <= nb_dt:
            raise DelegationError("INVALID_TIMESTAMP", "expires_at skal ligge efter not_before")

        grant_id = f"grt-{uuid.uuid4().hex[:16]}"
        audit_ref = _audit(
            "nexus.grant_delegated",
            {
                "grant_id": grant_id,
                "parent_grant_id": parent_id,
                "root_owner_grant_id": parent["root_owner_grant_id"],
                "issuer_principal": caller,
                "subject_principal": subject,
                "depth": int(parent["depth"]) + 1,
                "max_depth": child_max_depth,
                "max_fanout": child_max_fanout,
            },
        )
        record = {
            "grant_id": grant_id,
            "version": int(parent["version"]),
            "authority_kind": "delegated",
            "root_owner_grant_id": parent["root_owner_grant_id"],
            "parent_grant_id": parent_id,
            "issuer_principal": caller,
            "subject_principal": subject,
            "audience": audience,
            "tenant": tenant,
            "workspace_roots": child_roots,
            "allowed_operations": child_ops,
            "allowed_tools": child_tools,
            "max_side_effect": child_se,
            "can_delegate": child_can_delegate,
            "max_depth": child_max_depth,
            "max_fanout": child_max_fanout,
            "depth": int(parent["depth"]) + 1,
            "permitted_delegates": child_delegates,
            "budget_tokens": child_budget,
            "root_reservation_ref": parent["root_reservation_ref"],
            "policy_version": parent["policy_version"],
            "revocation_epoch": int(parent["revocation_epoch"]),
            "approval_ref": str(params.get("approval_ref") or parent["approval_ref"]).strip(),
            "payload_hash": str(params.get("payload_hash") or "").strip(),
            "issued_at": now_iso,
            "not_before": child_nb,
            "expires_at": child_exp,
            "audit_ref": audit_ref,
        }
        saved = store.insert_grant_in_tx(conn, record)
        conn.commit()
        return saved
    except BaseException:
        conn.rollback()
        raise


def verify_grant(
    *,
    grant_id: str,
    subject_principal: str = "",
    operation: str = "",
    tool_name: str = "",
    side_effect: str = "",
    workspace_path: str = "",
    tenant: str = "",
    audience: str = "",
    recipient_capabilities: frozenset[str] | None = None,
    operation_capability: str = "",
    now: datetime | None = None,
) -> dict[str, Any]:
    """Verify complete ancestor chain and return effective provenance envelope.

    Fails closed (raises ``DelegationError``) on any invalid/revoked/expired/out-of-scope grant.
    """
    now_dt = now or datetime.now(UTC)
    conn = store._conn()
    chain = _walk_and_validate_chain_in_tx(conn, grant_id, now=now_dt)
    leaf = chain[-1]
    root = chain[0]
    effective = _intersect_chain_scope(chain)

    subj = str(subject_principal or "").strip()
    if subj and leaf["subject_principal"] != subj:
        raise DelegationError(
            "SUBJECT_MISMATCH",
            f"grantet tilhoerer {leaf['subject_principal']!r}, ikke {subj!r}",
        )
    if tenant and effective["tenant"] != tenant:
        raise DelegationError("TENANT_MISMATCH", "tenant matcher ikke grant-kaeden")
    if audience and effective["audience"] != audience:
        raise DelegationError("AUDIENCE_MISMATCH", "audience matcher ikke grant-kaeden")

    op = str(operation or "").strip()
    if op:
        if effective["allowed_operations"] and op not in set(effective["allowed_operations"]):
            raise DelegationError("SCOPE_DENIED", f"operation {op!r} er ikke tilladt i grant-kaeden")
        if recipient_capabilities is not None and operation_capability:
            if "*" not in recipient_capabilities and operation_capability not in recipient_capabilities:
                raise DelegationError(
                    "CAPABILITY_DENIED",
                    f"modtageren mangler kapabiliteten {operation_capability!r}",
                )

    tool = str(tool_name or "").strip()
    if tool and effective["allowed_tools"] and tool not in set(effective["allowed_tools"]):
        raise DelegationError("SCOPE_DENIED", f"vaerktoej {tool!r} er ikke tilladt i grant-kaeden")

    se = str(side_effect or "").strip()
    if se:
        se = _check_side_effect(se)
        if se == "destructive" and leaf["authority_kind"] != "owner_direct":
            raise DelegationError(
                "OWNER_APPROVAL_REQUIRED",
                "delegeret autoritet kan ikke omgaa ejer-godkendelse for destructive handlinger",
            )
        if side_effect_exceeds(se, effective["max_side_effect"]):
            raise DelegationError(
                "SCOPE_DENIED",
                f"side-effect {se!r} overstiger grant-kaedens loft ({effective['max_side_effect']!r})",
            )

    wpath = str(workspace_path or "").strip()
    if wpath and not _path_inside_any(wpath, effective["workspace_roots"]):
        raise DelegationError("SCOPE_DENIED", "stien ligger uden for grant-kaedens workspace_roots")

    return {
        "valid": True,
        "grant_id": leaf["grant_id"],
        "version": leaf["version"],
        "authority_kind": (
            "owner_direct" if leaf["authority_kind"] == "owner_direct" else "verified_delegated"
        ),
        "raw_authority_kind": leaf["authority_kind"],
        "root_owner_grant_id": root["grant_id"],
        "root_owner_principal": root["issuer_principal"],
        "parent_grant_id": leaf["parent_grant_id"],
        "issuer_principal": leaf["issuer_principal"],
        "subject_principal": leaf["subject_principal"],
        "depth": int(leaf["depth"]),
        "can_delegate": bool(leaf["can_delegate"]),
        "max_depth": int(leaf["max_depth"]),
        "max_fanout": int(leaf["max_fanout"]),
        "revocation_epoch": int(leaf["revocation_epoch"]),
        "policy_version": leaf["policy_version"],
        "effective_scope": effective,
        "chain_ids": [n["grant_id"] for n in chain],
        "validated_at": now_dt.isoformat(),
    }


def revoke_grant(
    *,
    grant_id: str,
    actor_principal: str,
    actor_role: str = "",
    reason: str = "",
) -> dict[str, Any]:
    """Revoke ``grant_id`` and cascade to all descendants + active reservations atomically."""
    gid = str(grant_id or "").strip()
    actor = str(actor_principal or "").strip()
    role = str(actor_role or "").strip().lower()
    if not gid or not actor:
        raise DelegationError("INVALID_PARAMS", "grant_id og actor_principal er obligatoriske")

    conn = store._conn()
    conn.execute("BEGIN IMMEDIATE")
    try:
        target = store.get_grant_in_tx(conn, gid)
        if target is None:
            raise DelegationError("GRANT_NOT_FOUND", f"grant {gid!r} findes ikke")
        # Authorized revokers: owner OR any issuer along target's ancestor chain.
        authorized = role == "owner" or target["issuer_principal"] == actor
        if not authorized:
            cursor = str(target.get("parent_grant_id") or "").strip()
            seen: set[str] = {gid}
            while cursor and cursor not in seen:
                seen.add(cursor)
                anc = store.get_grant_in_tx(conn, cursor)
                if anc is None:
                    break
                if anc["issuer_principal"] == actor:
                    authorized = True
                    break
                cursor = str(anc.get("parent_grant_id") or "").strip()
        if not authorized:
            raise DelegationError("DENIED", "kun ejeren eller en udsteder i kaeden maa tilbagekalde grantet")

        ids = store.list_descendant_ids_in_tx(conn, gid)
        now_iso = _now_iso()
        why = str(reason or "revoked").strip()
        placeholders = ",".join("?" for _ in ids)
        conn.execute(
            f"UPDATE nexus_delegated_grants SET revoked_at=?, revoked_by=?, revoked_reason=?, "
            f"revocation_epoch=revocation_epoch+1 "
            f"WHERE grant_id IN ({placeholders}) AND revoked_at=''",
            [now_iso, actor, why, *ids],
        )
        cancelled = conn.execute(
            f"UPDATE nexus_grant_reservations SET status='cancelled', updated_at=? "
            f"WHERE grant_id IN ({placeholders}) AND status='active'",
            [now_iso, *ids],
        ).rowcount
        conn.commit()
    except BaseException:
        conn.rollback()
        raise

    audit_ref = _audit(
        "nexus.grant_revoked",
        {"grant_id": gid, "actor_principal": actor, "revoked_count": len(ids), "cancelled_reservations": cancelled},
    )
    return {
        "grant_id": gid,
        "revoked_ids": ids,
        "cancelled_reservations": int(cancelled or 0),
        "revoked_at": now_iso,
        "revoked_by": actor,
        "reason": why,
        "audit_ref": audit_ref,
    }


def reserve_root_budget(
    *,
    grant_id: str,
    subject_principal: str,
    effect_key: str,
    budget_tokens: int,
    operation: str = "",
    payload_hash: str = "",
    now: datetime | None = None,
) -> dict[str, Any]:
    """Atomically reserve shared root budget, serialized with revocation and idempotent by effect_key."""
    key = str(effect_key or "").strip()
    if not key:
        raise DelegationError("INVALID_PARAMS", "effect_key er obligatorisk")
    tokens = int(budget_tokens)
    if tokens <= 0:
        raise DelegationError("INVALID_PARAMS", "budget_tokens skal vaere > 0")
    now_dt = now or datetime.now(UTC)

    conn = store._conn()
    conn.execute("BEGIN IMMEDIATE")
    try:
        existing = store.get_reservation_by_effect_key_in_tx(conn, key)
        if existing is not None:
            if (
                existing["grant_id"] != grant_id
                or existing["subject_principal"] != subject_principal
                or int(existing["reserved_tokens"]) != tokens
                or str(existing["payload_hash"]) != str(payload_hash or "")
            ):
                raise DelegationError("IDEMPOTENCY_CONFLICT", "effect_key er allerede bundet til en anden handling")
            conn.commit()
            return {**existing, "replayed": True}

        chain = _walk_and_validate_chain_in_tx(conn, grant_id, now=now_dt)
        leaf = chain[-1]
        root = chain[0]
        if leaf["subject_principal"] != str(subject_principal or "").strip():
            raise DelegationError("SUBJECT_MISMATCH", "subject matcher ikke grantet")
        effective = _intersect_chain_scope(chain)
        if tokens > int(effective["budget_tokens"]):
            raise DelegationError(
                "BUDGET_EXCEEDED",
                f"anmodet budget ({tokens}) overstiger grantets loft ({effective['budget_tokens']})",
            )
        used = store.root_reserved_tokens_in_tx(conn, root["grant_id"])
        root_cap = int(root["budget_tokens"])
        if used + tokens > root_cap:
            raise DelegationError(
                "ROOT_BUDGET_EXHAUSTED",
                f"delt rod-budget opbrugt ({used}+{tokens} > {root_cap})",
            )
        saved = store.insert_reservation_in_tx(
            conn,
            {
                "reservation_id": f"gres-{uuid.uuid4().hex[:14]}",
                "root_owner_grant_id": root["grant_id"],
                "grant_id": grant_id,
                "subject_principal": subject_principal,
                "effect_key": key,
                "operation": operation,
                "payload_hash": str(payload_hash or ""),
                "reserved_tokens": tokens,
            },
        )
        conn.commit()
        return {**saved, "replayed": False}
    except BaseException:
        conn.rollback()
        raise


def settle_root_budget(*, effect_key: str, actual_tokens: int) -> dict[str, Any]:
    """Settle an active reservation to actual usage (idempotent once settled)."""
    key = str(effect_key or "").strip()
    used = int(actual_tokens)
    if used < 0:
        raise DelegationError("INVALID_PARAMS", "actual_tokens maa ikke vaere negativ")
    conn = store._conn()
    conn.execute("BEGIN IMMEDIATE")
    try:
        res = store.get_reservation_by_effect_key_in_tx(conn, key)
        if res is None:
            raise DelegationError("NOT_FOUND", f"reservation for {key!r} findes ikke")
        if res["status"] == "settled":
            conn.commit()
            return res
        if res["status"] == "cancelled":
            raise DelegationError("RESERVATION_CANCELLED", "reservationen er annulleret ved tilbagekaldelse")
        now_iso = _now_iso()
        conn.execute(
            "UPDATE nexus_grant_reservations SET status='settled', settled_tokens=?, updated_at=? "
            "WHERE effect_key=?",
            (used, now_iso, key),
        )
        updated = store.get_reservation_by_effect_key_in_tx(conn, key)
        conn.commit()
        assert updated is not None
        return updated
    except BaseException:
        conn.rollback()
        raise


def list_grants_for_caller(mandate: dict[str, Any] | None, params: dict[str, Any] | None) -> dict[str, Any]:
    pid = _caller_principal(mandate)
    limit = int((params or {}).get("limit") or 50)
    return {"grants": store.list_grants_for_principal(pid, limit=limit)}


def read_grant_for_caller(mandate: dict[str, Any] | None, params: dict[str, Any] | None) -> dict[str, Any]:
    pid = _caller_principal(mandate)
    gid = str((params or {}).get("grant_id") or "").strip()
    if not gid:
        raise DelegationError("INVALID_PARAMS", "grant_id er obligatorisk")
    g = store.get_grant(gid)
    if g is None or (g["issuer_principal"] != pid and g["subject_principal"] != pid):
        raise DelegationError("NOT_FOUND", "no such grant")
    return {"grant": g}


def verify_grant_for_caller(mandate: dict[str, Any] | None, params: dict[str, Any] | None) -> dict[str, Any]:
    pid = _caller_principal(mandate)
    p = params if isinstance(params, dict) else {}
    gid = str(p.get("grant_id") or "").strip()
    if not gid:
        raise DelegationError("INVALID_PARAMS", "grant_id er obligatorisk")
    g = store.get_grant(gid)
    if g is None or (g["issuer_principal"] != pid and g["subject_principal"] != pid):
        raise DelegationError("NOT_FOUND", "no such grant")
    return verify_grant(
        grant_id=gid,
        subject_principal=g["subject_principal"],
        operation=str(p.get("operation") or ""),
        tool_name=str(p.get("tool_name") or ""),
        side_effect=str(p.get("side_effect") or ""),
        workspace_path=str(p.get("workspace_path") or ""),
    )


def delegate_grant_for_caller(mandate: dict[str, Any] | None, params: dict[str, Any] | None) -> dict[str, Any]:
    pid = _caller_principal(mandate)
    return {"grant": delegate_grant(caller_principal=pid, params=dict(params or {}))}


def revoke_grant_for_caller(mandate: dict[str, Any] | None, params: dict[str, Any] | None) -> dict[str, Any]:
    pid = _caller_principal(mandate)
    role = str((mandate or {}).get("role") or "")
    p = params if isinstance(params, dict) else {}
    return revoke_grant(
        grant_id=str(p.get("grant_id") or ""),
        actor_principal=pid,
        actor_role=role,
        reason=str(p.get("reason") or ""),
    )


def _caller_principal(mandate: dict[str, Any] | None) -> str:
    if not isinstance(mandate, dict):
        raise DelegationError("DENIED", "no active mandate")
    if str(mandate.get("state") or "active").strip().lower() != "active":
        raise DelegationError("DENIED", "mandate is not active")
    pid = str(mandate.get("principal_id") or "").strip()
    if not pid:
        raise DelegationError("DENIED", "missing verified principal_id")
    return pid
