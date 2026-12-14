"""Validation helpers for receipts stored in the existing event source.

This module validates provenance only.  A ``tool.completed`` row proves that
the runtime completed a particular tool call; it does not prove that an
external side effect was applied, absent, partial, or compensated.
"""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from typing import Any


def validate_tool_completed_receipt(
    connect: Callable[[], sqlite3.Connection],
    call_id: str,
    operation_key: str,
    *,
    run_id: str = "",
) -> dict[str, Any]:
    """Return the one event bound to the exact call and logical operation.

    The returned payload is authenticated only as runtime event provenance.
    Callers must supply domain evidence before drawing an external-effect
    conclusion from it.
    """
    cid = str(call_id or "").strip()
    op = str(operation_key or "").strip()
    rid = str(run_id or "").strip()
    if not cid:
        raise ValueError("receipt-opslag kraever call_id")
    if not op:
        raise ValueError("receipt-opslag kraever operation_key")

    try:
        with connect() as conn:
            rows = conn.execute(
                "SELECT id, payload_json, created_at FROM events "
                "WHERE kind = 'tool.completed' "
                "AND CASE WHEN json_valid(payload_json) "
                "         THEN json_extract(payload_json, '$.call_id') "
                "         ELSE NULL END = ? "
                "AND (? = '' OR CASE WHEN json_valid(payload_json) "
                "                  THEN json_extract(payload_json, '$.run_id') "
                "                  ELSE NULL END = ?) "
                "ORDER BY id",
                (cid, rid, rid),
            ).fetchall()
    except sqlite3.OperationalError as exc:
        if "no such table" not in str(exc).lower():
            raise
        rows = []

    same_call: list[dict[str, Any]] = []
    for event_id, payload_json, created_at in rows:
        try:
            payload = json.loads(str(payload_json or "{}"))
        except (TypeError, ValueError):  # én ødelagt hændelses-post må ikke vælte søgningen efter de øvrige
            continue
        if not isinstance(payload, dict):
            continue
        if str(payload.get("call_id") or "").strip() != cid:
            continue
        if rid and str(payload.get("run_id") or "").strip() != rid:
            continue
        same_call.append({**payload, "event_id": int(event_id), "created_at": str(created_at)})

    if not same_call:
        raise ValueError(f"ingen tool.completed-receipt for call_id {cid!r}")
    exact = [
        receipt for receipt in same_call
        if str(receipt.get("operation_key") or "").strip() == op
    ]
    if not exact:
        raise ValueError(
            f"tool.completed for call_id {cid!r} er ikke bundet til operation {op!r}"
        )
    if len(exact) != 1:
        raise ValueError(
            f"tvetydig tool.completed-receipt for call_id {cid!r} og operation {op!r}"
        )
    return exact[0]


def validate_dispatched_completed_receipt(
    connect: Callable[[], sqlite3.Connection],
    call_id: str,
    operation_key: str,
    *,
    run_id: str,
    tool_name: str = "",
) -> dict[str, Any]:
    """Return the one ``tool.completed`` event proving a dispatched call finished.

    Unlike :func:`validate_tool_completed_receipt` (which validates a separate
    verifier call), this validates the dispatched call's own durable completion
    event.  It requires exact ``run_id`` + ``call_id`` (or legacy ``tool_use_id``)
    binding, rejects conflicting ``operation_key`` or ``tool`` metadata, and
    fails closed when zero or multiple matching events exist.
    """
    cid = str(call_id or "").strip()
    op = str(operation_key or "").strip()
    rid = str(run_id or "").strip()
    expected_tool = str(tool_name or "").strip()
    if not cid:
        raise ValueError("dispatched-evidens kraever call_id")
    if not op:
        raise ValueError("dispatched-evidens kraever operation_key")
    if not rid:
        raise ValueError("dispatched-evidens kraever run_id")

    # Fast exact substring prefilter when call_id needs no JSON escaping.
    use_instr = bool(cid) and all(32 <= ord(ch) < 127 and ch not in ('"', "\\") for ch in cid)
    try:
        with connect() as conn:
            if use_instr:
                rows = conn.execute(
                    "SELECT id, payload_json, created_at FROM events "
                    "WHERE kind = 'tool.completed' "
                    "AND instr(payload_json, ?) > 0 "
                    "AND CASE WHEN json_valid(payload_json) "
                    "         THEN COALESCE("
                    "             NULLIF(json_extract(payload_json, '$.call_id'), ''), "
                    "             json_extract(payload_json, '$.tool_use_id')"
                    "         ) "
                    "         ELSE NULL END = ? "
                    "AND CASE WHEN json_valid(payload_json) "
                    "         THEN json_extract(payload_json, '$.run_id') "
                    "         ELSE NULL END = ? "
                    "ORDER BY id",
                    (cid, cid, rid),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, payload_json, created_at FROM events "
                    "WHERE kind = 'tool.completed' "
                    "AND CASE WHEN json_valid(payload_json) "
                    "         THEN COALESCE("
                    "             NULLIF(json_extract(payload_json, '$.call_id'), ''), "
                    "             json_extract(payload_json, '$.tool_use_id')"
                    "         ) "
                    "         ELSE NULL END = ? "
                    "AND CASE WHEN json_valid(payload_json) "
                    "         THEN json_extract(payload_json, '$.run_id') "
                    "         ELSE NULL END = ? "
                    "ORDER BY id",
                    (cid, rid),
                ).fetchall()
    except sqlite3.OperationalError as exc:
        if "no such table" not in str(exc).lower():
            raise
        rows = []

    same_call: list[dict[str, Any]] = []
    for event_id, payload_json, created_at in rows:
        try:
            payload = json.loads(str(payload_json or "{}"))
        except (TypeError, ValueError):  # én ødelagt hændelses-post må ikke vælte opslaget
            continue
        if not isinstance(payload, dict):
            continue
        ev_cid = str(payload.get("call_id") or payload.get("tool_use_id") or "").strip()
        if ev_cid != cid:
            continue
        if str(payload.get("run_id") or "").strip() != rid:
            continue
        same_call.append({**payload, "event_id": int(event_id), "created_at": str(created_at)})

    if not same_call:
        raise ValueError(f"ingen tool.completed-evidens for dispatched call_id {cid!r}")

    exact: list[dict[str, Any]] = []
    for receipt in same_call:
        ev_op = str(receipt.get("operation_key") or "").strip()
        if ev_op:
            if ev_op != op:
                continue
        elif expected_tool:
            ev_tool = str(receipt.get("tool") or "").strip()
            if not ev_tool or ev_tool != expected_tool:
                continue
        exact.append(receipt)

    if not exact:
        raise ValueError(
            f"tool.completed for dispatched call_id {cid!r} er ikke bundet til "
            f"operation {op!r} / vaerktoej {expected_tool or '<ukendt>'!r}"
        )
    if len(exact) != 1:
        raise ValueError(
            f"tvetydig tool.completed-evidens for dispatched call_id {cid!r} "
            f"og operation {op!r}"
        )
    return exact[0]


def parse_scope(raw_scope: object) -> dict[str, str]:
    """Parse a ledger operation scope without inventing missing authority."""
    try:
        value = json.loads(str(raw_scope or "{}"))
    except (TypeError, ValueError):  # ugyldig scope giver TOM scope: fail-closed, aldrig opdigtede tilladelser
        return {}
    if not isinstance(value, dict):
        return {}
    return {str(k): str(v or "").strip() for k, v in value.items()}


def same_authority(left: dict[str, str], right: dict[str, str]) -> bool:
    """Owner/workspace/world/mandate must all be explicit and identical."""
    keys = ("owner", "workspace", "target", "mandate")
    return all(left.get(key) and left.get(key) == right.get(key) for key in keys)
