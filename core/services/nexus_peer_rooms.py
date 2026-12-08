"""Shared discussion rooms with explicit membership for Nexus (Phase 1).

WHY THIS FILE EXISTS
Separated from ``nexus_peer_messaging.py`` so each module owns one primary responsibility:
- ``nexus_peer_messaging.py`` owns discovery, direct messaging, three-field status reconciliation,
  read receipts and reply-loop protection.
- ``nexus_peer_rooms.py`` owns the private room membership registry (``nexus_rooms``), explicit
  membership checks, anti-probing room reads, and mandate-bounded room posting.

All room messages still live in the EXISTING ``nexus_messages`` inbox store via
``nexus_peer_messaging._deliver_message`` — zero duplicate message infrastructure.
"""
from __future__ import annotations

import time
import uuid
from typing import Any

from core.runtime import state_store
from core.services import nexus_collaboration as nx
from core.services import nexus_inbox
from core.services.nexus_events import outbox as nexus_outbox

ROOMS_STORE = "nexus_rooms"

MAX_ROOM_TITLE = 120
MAX_ROOM_TOPIC = 400
MAX_ROOM_MEMBERS = 20
MAX_ROOMS_PER_PRINCIPAL = 50
MAX_LIST_LIMIT = 100


def _load_rooms() -> dict[str, dict[str, Any]]:
    data = state_store.load_json_private(ROOMS_STORE, {})
    return data if isinstance(data, dict) else {}


def _save_rooms(data: dict[str, dict[str, Any]]) -> None:
    state_store.save_json_private(ROOMS_STORE, data)


def _clean_text(name: str, value: Any, limit: int, *, required: bool = False) -> tuple[str | None, dict[str, Any] | None]:
    if value is None:
        text = ""
    elif not isinstance(value, str):
        return None, {"status": "error", "code": "invalid_field", "error": f"{name} must be a string"}
    else:
        text = value.strip()
    if required and not text:
        return None, {"status": "error", "code": "invalid_field", "error": f"{name} is required"}
    if len(text) > limit or "\x00" in text:
        return None, {"status": "error", "code": "invalid_field", "error": f"{name} is invalid or too long (max {limit})"}
    return text, None


def create_room(
    mandate: dict[str, Any] | None,
    *,
    title: str,
    members: list[str],
    topic: str = "",
    now: float | None = None,
) -> dict[str, Any]:
    """Create a shared discussion room with explicit membership bounded by the creator's mandate."""
    from core.services import nexus_peer_messaging as peer

    principal, err = peer._require_mandate(mandate, peer.CAP_ROOM_MANAGE)
    if err:
        return err
    assert mandate is not None and principal is not None

    clean_title, err = _clean_text("title", title, MAX_ROOM_TITLE, required=True)
    if err:
        return err
    clean_topic, err = _clean_text("topic", topic, MAX_ROOM_TOPIC, required=False)
    if err:
        return err
    if not isinstance(members, list) or not members:
        return {"status": "error", "code": "invalid_field", "error": "members must be a non-empty list"}

    cleaned: list[str] = []
    for m in members:
        if not isinstance(m, str) or not m.strip() or "\x00" in m:
            return {"status": "error", "code": "invalid_field", "error": "every member must be a non-empty principal id"}
        pid = m.strip()
        if pid == "*":
            return {"status": "error", "code": "invalid_field", "error": "wildcard room membership is forbidden"}
        if pid not in cleaned:
            cleaned.append(pid)

    caps = frozenset(str(c) for c in (mandate.get("capabilities") or ()))
    is_owner = "*" in caps and not nx.er_ekstern_principal(principal)
    if not is_owner and principal not in cleaned:
        cleaned.append(principal)

    if len(cleaned) < 2:
        return {"status": "error", "code": "invalid_field", "error": "a shared room requires at least 2 distinct members"}
    if len(cleaned) > MAX_ROOM_MEMBERS:
        return {"status": "error", "code": "invalid_field", "error": f"at most {MAX_ROOM_MEMBERS} members per room"}

    for member in cleaned:
        if member == principal:
            continue
        allowed, code, reason = nx.may_address(mandate, member)
        if not allowed:
            return {"status": "error", "code": code, "error": reason}

    ts = time.time() if now is None else float(now)
    room_id = "room_" + uuid.uuid4().hex[:16]
    record = {
        "room_id": room_id,
        "title": clean_title,
        "topic": clean_topic or "",
        "created_by": principal,
        "created_at": ts,
        "members": sorted(cleaned),
        "state": "active",
    }

    with state_store.med_laas(ROOMS_STORE):
        rooms = _load_rooms()
        own_count = sum(1 for r in rooms.values() if isinstance(r, dict) and r.get("created_by") == principal)
        if own_count >= MAX_ROOMS_PER_PRINCIPAL:
            return {"status": "error", "code": "limit_exceeded", "error": f"at most {MAX_ROOMS_PER_PRINCIPAL} rooms per principal"}
        rooms[room_id] = record
        _save_rooms(rooms)

    nexus_inbox._publish(
        "nexus.room_created",
        {"room_id": room_id, "created_by": principal, "member_count": len(record["members"])},
    )
    return {"status": "ok", "room": dict(record)}


def add_room_member(
    mandate: dict[str, Any] | None,
    *,
    room_id: str,
    member_principal: str,
) -> dict[str, Any]:
    """Explicitly add a member to a room (creator or owner only; bounded by caller's mandate)."""
    from core.services import nexus_peer_messaging as peer

    principal, err = peer._require_mandate(mandate, peer.CAP_ROOM_MANAGE)
    if err:
        return err
    assert mandate is not None and principal is not None
    rid = str(room_id or "").strip()
    target = str(member_principal or "").strip()
    if not target or target == "*":
        return {"status": "error", "code": "invalid_field", "error": "member_principal must be a concrete principal id"}

    caps = frozenset(str(c) for c in (mandate.get("capabilities") or ()))
    is_owner = "*" in caps and not nx.er_ekstern_principal(principal)

    with state_store.med_laas(ROOMS_STORE):
        rooms = _load_rooms()
        room = rooms.get(rid)
        if not isinstance(room, dict) or (not is_owner and principal not in (room.get("members") or ())):
            return {"status": "error", "code": "not_found", "error": "no such room"}
        if not is_owner and room.get("created_by") != principal:
            return {"status": "error", "code": "DENIED", "error": "only the room creator or owner may manage members"}
        if target != principal:
            allowed, code, reason = nx.may_address(mandate, target)
            if not allowed:
                return {"status": "error", "code": code, "error": reason}
        members = list(room.get("members") or [])
        if target not in members:
            if len(members) >= MAX_ROOM_MEMBERS:
                return {"status": "error", "code": "limit_exceeded", "error": f"at most {MAX_ROOM_MEMBERS} members per room"}
            members.append(target)
            room["members"] = sorted(members)
            rooms[rid] = room
            _save_rooms(rooms)
    return {"status": "ok", "room": dict(room)}


def remove_room_member(
    mandate: dict[str, Any] | None,
    *,
    room_id: str,
    member_principal: str,
) -> dict[str, Any]:
    """Explicitly remove a member from a room (creator, owner, or the member leaving voluntarily)."""
    from core.services import nexus_peer_messaging as peer

    principal, err = peer._require_mandate(mandate, peer.CAP_ROOM_MANAGE)
    if err:
        return err
    assert mandate is not None and principal is not None
    rid = str(room_id or "").strip()
    target = str(member_principal or "").strip()
    caps = frozenset(str(c) for c in (mandate.get("capabilities") or ()))
    is_owner = "*" in caps and not nx.er_ekstern_principal(principal)

    with state_store.med_laas(ROOMS_STORE):
        rooms = _load_rooms()
        room = rooms.get(rid)
        if not isinstance(room, dict) or (not is_owner and principal not in (room.get("members") or ())):
            return {"status": "error", "code": "not_found", "error": "no such room"}
        if not is_owner and room.get("created_by") != principal and target != principal:
            return {"status": "error", "code": "DENIED", "error": "only the room creator, owner, or the member itself may remove membership"}
        members = [m for m in (room.get("members") or []) if m != target]
        if len(members) < 1:
            return {"status": "error", "code": "invalid_field", "error": "cannot remove the last member of a room"}
        room["members"] = sorted(members)
        rooms[rid] = room
        _save_rooms(rooms)
    return {"status": "ok", "room": dict(room)}


def list_rooms(mandate: dict[str, Any] | None, *, limit: int = 20) -> dict[str, Any]:
    """List shared discussion rooms the calling principal is an explicit member of."""
    from core.services import nexus_peer_messaging as peer

    principal, err = peer._require_mandate(mandate, peer.CAP_PEER_READ)
    if err:
        return err
    assert principal is not None
    bounded_limit = max(1, min(int(limit), MAX_LIST_LIMIT))

    rooms = _load_rooms()
    messages = nexus_inbox._load()
    counts: dict[str, int] = {}
    latest: dict[str, float] = {}
    for rec in messages.values():
        if not isinstance(rec, dict):
            continue
        rid = str(rec.get("room_id") or "")
        if not rid:
            continue
        counts[rid] = counts.get(rid, 0) + 1
        created = float(rec.get("created_at") or 0.0)
        if created > latest.get(rid, 0.0):
            latest[rid] = created

    visible: list[dict[str, Any]] = []
    for room in rooms.values():
        if not isinstance(room, dict):
            continue
        if principal not in (room.get("members") or ()):
            continue
        rid = str(room.get("room_id") or "")
        visible.append({
            "room_id": rid,
            "title": str(room.get("title") or ""),
            "topic": str(room.get("topic") or ""),
            "created_by": str(room.get("created_by") or ""),
            "created_at": room.get("created_at"),
            "members": list(room.get("members") or []),
            "state": str(room.get("state") or "active"),
            "message_count": counts.get(rid, 0),
            "latest_activity_at": latest.get(rid, room.get("created_at")),
        })
    visible.sort(key=lambda r: (float(r.get("latest_activity_at") or 0.0), r["room_id"]), reverse=True)
    return {"status": "ok", "rooms": visible[:bounded_limit], "total": len(visible)}


def read_room(
    mandate: dict[str, Any] | None,
    *,
    room_id: str,
    limit: int = 50,
    include_bodies: bool = True,
    offset: int = 0,
    order: str = "asc",
) -> dict[str, Any]:
    """Read a shared discussion room and its ordered messages. Non-members get ``not_found``."""
    from core.services import nexus_peer_messaging as peer
    from core.services.nexus_ops_inbox import _message_summary_row, _read_message_body

    principal, err = peer._require_mandate(mandate, peer.CAP_PEER_READ)
    if err:
        return err
    assert principal is not None
    if not isinstance(include_bodies, bool):
        return {"status": "error", "code": "INVALID_PARAMS", "error": "include_bodies must be a boolean"}
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        return {"status": "error", "code": "INVALID_PARAMS", "error": "offset must be a nonnegative integer"}
    if order not in ("asc", "desc"):
        return {"status": "error", "code": "INVALID_PARAMS", "error": "order must be asc or desc"}
    bounded_limit = max(1, min(int(limit), MAX_LIST_LIMIT))

    rid = str(room_id or "").strip()
    room = _load_rooms().get(rid)
    if not isinstance(room, dict) or principal not in (room.get("members") or ()):
        return {"status": "error", "code": "not_found", "error": "no such room"}

    all_msgs = [
        rec for rec in nexus_inbox._load().values()
        if isinstance(rec, dict) and str(rec.get("room_id") or "") == rid
    ]
    all_msgs.sort(key=lambda r: (float(r.get("created_at") or 0.0), str(r.get("message_id") or "")), reverse=order == "desc")
    outbox_rows = nexus_outbox._load()
    projected: list[dict[str, Any]] = []
    for rec in all_msgs[offset:offset + bounded_limit]:
        row = _message_summary_row(rec)
        axes = peer._reconcile_status(rec, outbox_rows=outbox_rows)
        row["delivery_status"] = axes["delivery_status"]
        row["read_status"] = axes["read_status"]
        row["model_activation_status"] = axes["model_activation_status"]
        if include_bodies:
            body_text, available = _read_message_body(row["message_id"])
            row["body"] = body_text
            row["body_available"] = available
        projected.append(row)

    return {
        "status": "ok",
        "room": {
            "room_id": str(room.get("room_id") or rid),
            "title": str(room.get("title") or ""),
            "topic": str(room.get("topic") or ""),
            "created_by": str(room.get("created_by") or ""),
            "created_at": room.get("created_at"),
            "members": list(room.get("members") or []),
            "state": str(room.get("state") or "active"),
        },
        "message_count": len(all_msgs),
        "truncated": offset + bounded_limit < len(all_msgs),
        "offset": offset,
        "order": order,
        "next_offset": offset + len(projected) if offset + len(projected) < len(all_msgs) else None,
        "messages": projected,
    }


def post_to_room(
    mandate: dict[str, Any] | None,
    *,
    room_id: str,
    message_type: str,
    summary: str,
    body: str = "",
    priority: str = "normal",
    thread_id: str = "",
    reply_to: str = "",
    task_id: str = "",
    run_id: str = "",
    assignment_id: str = "",
    evidence_refs: list[str] | None = None,
    idempotency_key: str = "",
    correlation_id: str = "",
    auto_reply: bool = False,
    now: float | None = None,
) -> dict[str, Any]:
    """Post a message into a shared room. Caller must be a member and authorised to address all other members."""
    from core.services import nexus_peer_messaging as peer

    principal, err = peer._require_mandate(mandate, peer.CAP_PEER_SEND)
    if err:
        nexus_inbox._publish("nexus.message_refused", {"code": err["code"]})
        return err
    assert mandate is not None and principal is not None

    rid = str(room_id or "").strip()
    room = _load_rooms().get(rid)
    if not isinstance(room, dict) or principal not in (room.get("members") or ()):
        return {"status": "error", "code": "not_found", "error": "no such room"}
    if str(room.get("state") or "active") != "active":
        return {"status": "error", "code": "room_inactive", "error": "room is not active"}

    other_members = [m for m in (room.get("members") or []) if m != principal]
    if not other_members:
        return {"status": "error", "code": "invalid_field", "error": "room has no other members to address"}

    for other in other_members:
        allowed, code, reason = nx.may_address(mandate, other)
        if not allowed:
            nexus_inbox._publish(
                "nexus.message_refused",
                {"code": code, "principal_id": principal, "room_id": rid, "recipient_principal": other[:80]},
            )
            return {"status": "error", "code": code, "error": reason}

    return peer._deliver_message(
        mandate,
        recipient_label=f"room:{rid}",
        recipients=other_members,
        room_id=rid,
        default_thread_id=f"thr_{rid}",
        message_type=message_type,
        summary=summary,
        body=body,
        priority=priority,
        thread_id=thread_id,
        reply_to=reply_to,
        task_id=task_id,
        run_id=run_id,
        assignment_id=assignment_id,
        evidence_refs=evidence_refs,
        idempotency_key=idempotency_key,
        correlation_id=correlation_id,
        auto_reply=auto_reply,
        now=now,
    )
