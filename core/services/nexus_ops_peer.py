"""Nexus gateway operations for direct principal-to-principal messaging and shared rooms (Phase 1).

Declares the closed operation table lifted into ``core/services/nexus_operations.py`` and bound
1-to-1 against ``core/services/mcp_capabilities.py`` (``OPERATION_CAPABILITIES``). No new top-level
MCP tools are added; external principals reach every operation through the existing ``nexus_discover``,
``nexus_read`` and ``nexus_act`` gateway tools.
"""
from __future__ import annotations

from typing import Any

from core.services import nexus_inbox
from core.services import nexus_peer_messaging as peer
from core.services.nexus_operation_contract import Operation
from core.services.nexus_ops_inbox import _ensure_params, _parse_id, _parse_limit

MAX_BODY_READ_BYTES = nexus_inbox.MAX_BODY + 4096


def _op_peer_discover(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    _, err = _ensure_params(params)
    if err:
        return err
    return peer.discover_peers(mandate)


def _op_peer_send(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p, err = _ensure_params(params)
    if err:
        return err
    assert p is not None
    recipient = p.get("recipient_principal")
    if not isinstance(recipient, str) or not recipient.strip():
        return {"status": "error", "code": "INVALID_PARAMS", "error": "recipient_principal is required"}
    return peer.send_message(
        mandate,
        recipient_principal=recipient,
        message_type=p.get("message_type", ""),
        summary=p.get("summary", ""),
        body=p.get("body", ""),
        priority=p.get("priority", "normal"),
        thread_id=p.get("thread_id", ""),
        reply_to=p.get("reply_to", ""),
        task_id=p.get("task_id", ""),
        run_id=p.get("run_id", ""),
        assignment_id=p.get("assignment_id", ""),
        evidence_refs=p.get("evidence_refs"),
        idempotency_key=p.get("idempotency_key", ""),
        correlation_id=p.get("correlation_id", ""),
        auto_reply=p.get("auto_reply", False),
    )


def _op_peer_status(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p, err = _ensure_params(params)
    if err:
        return err
    assert p is not None
    message_id, err = _parse_id(p, "message_id")
    if err:
        return err
    assert message_id is not None
    return peer.message_status(mandate, message_id)


def _op_peer_mark_read(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p, err = _ensure_params(params)
    if err:
        return err
    assert p is not None
    message_id, err = _parse_id(p, "message_id")
    if err:
        return err
    assert message_id is not None
    return peer.mark_read(mandate, message_id)


def _op_room_create(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p, err = _ensure_params(params)
    if err:
        return err
    assert p is not None
    return peer.create_room(
        mandate,
        title=p.get("title", ""),
        members=p.get("members"),
        topic=p.get("topic", ""),
    )


def _op_room_list(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p, err = _ensure_params(params)
    if err:
        return err
    assert p is not None
    limit, err = _parse_limit(p)
    if err:
        return err
    assert limit is not None
    return peer.list_rooms(mandate, limit=limit)


def _op_room_read(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p, err = _ensure_params(params)
    if err:
        return err
    assert p is not None
    room_id, err = _parse_id(p, "room_id")
    if err:
        return err
    assert room_id is not None
    limit, err = _parse_limit(p, default=50)
    if err:
        return err
    assert limit is not None
    include_bodies = p.get("include_bodies", True)
    if not isinstance(include_bodies, bool):
        return {"status": "error", "code": "INVALID_PARAMS", "error": "include_bodies must be a boolean"}
    return peer.read_room(
        mandate, room_id=room_id, limit=limit, include_bodies=include_bodies,
        offset=p.get("offset", 0), order=p.get("order", "asc"),
    )


def _op_room_post(mandate: dict[str, Any] | None, params: dict[str, Any]) -> dict[str, Any]:
    p, err = _ensure_params(params)
    if err:
        return err
    assert p is not None
    room_id, err = _parse_id(p, "room_id")
    if err:
        return err
    assert room_id is not None
    return peer.post_to_room(
        mandate,
        room_id=room_id,
        message_type=p.get("message_type", ""),
        summary=p.get("summary", ""),
        body=p.get("body", ""),
        priority=p.get("priority", "normal"),
        thread_id=p.get("thread_id", ""),
        reply_to=p.get("reply_to", ""),
        task_id=p.get("task_id", ""),
        run_id=p.get("run_id", ""),
        assignment_id=p.get("assignment_id", ""),
        evidence_refs=p.get("evidence_refs"),
        idempotency_key=p.get("idempotency_key", ""),
        correlation_id=p.get("correlation_id", ""),
        auto_reply=p.get("auto_reply", False),
    )


_MSG_PROPS: dict[str, Any] = {
    "message_type": {"type": "string", "enum": list(nexus_inbox.MESSAGE_TYPES)},
    "summary": {"type": "string", "maxLength": nexus_inbox.MAX_SUMMARY},
    "body": {"type": "string", "maxLength": nexus_inbox.MAX_BODY},
    "priority": {"type": "string", "enum": list(nexus_inbox.PRIORITIES)},
    "thread_id": {"type": "string", "maxLength": nexus_inbox.MAX_ID},
    "reply_to": {"type": "string", "maxLength": nexus_inbox.MAX_ID},
    "task_id": {"type": "string", "maxLength": nexus_inbox.MAX_ID},
    "run_id": {"type": "string", "maxLength": nexus_inbox.MAX_ID},
    "assignment_id": {"type": "string", "maxLength": nexus_inbox.MAX_ID},
    "evidence_refs": {"type": "array", "maxItems": nexus_inbox.MAX_EVIDENCE_REFS},
    "idempotency_key": {"type": "string", "maxLength": nexus_inbox.MAX_ID},
    "correlation_id": {"type": "string", "maxLength": nexus_inbox.MAX_ID},
    "auto_reply": {"type": "boolean"},
}

OPERATIONS: dict[str, Operation] = {
    "peer.discover": Operation(
        id="peer.discover",
        version="1",
        domain="peer",
        summary="Discover which other active principals your mandate allows you to address",
        capability=peer.CAP_PEER_READ,
        mutation=False,
        approval="none",
        object_boundary="only active targets in the caller's own allowed_recipients; no capabilities or credentials",
        service="nexus_peer_messaging.discover_peers",
        evidence="filtered principal list derived from individual mandate",
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
        output_schema={
            "type": "object",
            "properties": {
                "status": {"type": "string"},
                "caller_principal": {"type": "string"},
                "peers": {"type": "array"},
                "total": {"type": "integer"},
            },
        },
        limits={},
        status="tested",
        load=_op_peer_discover,
    ),
    "peer.send": Operation(
        id="peer.send",
        version="1",
        domain="peer",
        summary="Send a direct threaded message to an allowed principal with reply_to and loop protection",
        capability=peer.CAP_PEER_SEND,
        mutation=True,
        approval="none",
        object_boundary="only recipients listed in caller's allowed_recipients; stored as external data in nexus_messages",
        service="nexus_peer_messaging.send_message",
        evidence="durable nexus_messages row + 0600 body file + separate delivery/read/activation fields",
        input_schema={
            "type": "object",
            "required": ["recipient_principal", "message_type", "summary", "idempotency_key"],
            "properties": {
                "recipient_principal": {"type": "string", "maxLength": nexus_inbox.MAX_ID},
                **_MSG_PROPS,
            },
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "status": {"type": "string"},
                "message_id": {"type": "string"},
                "thread_id": {"type": "string"},
                "delivery_status": {"type": "string"},
                "read_status": {"type": "string"},
                "model_activation_status": {"type": "string"},
            },
        },
        limits={
            "max_body_bytes": nexus_inbox.MAX_BODY,
            "rate_limit": nexus_inbox.RATE_LIMIT,
            "max_auto_reply_hops": peer.MAX_AUTO_REPLY_HOPS,
            "max_ping_pong_turns": peer.MAX_PING_PONG_TURNS,
        },
        status="tested",
        load=_op_peer_send,
    ),
    "peer.status": Operation(
        id="peer.status",
        version="1",
        domain="peer",
        summary="Inspect separate delivery_status, read_status and model_activation_status for one message",
        capability=peer.CAP_PEER_READ,
        mutation=False,
        approval="none",
        object_boundary="messages the calling principal participates in (sender, recipient or room member)",
        service="nexus_peer_messaging.message_status",
        evidence="three separate status fields reconciled with durable outbox; HTTP 2xx never implies model activation",
        input_schema={
            "type": "object",
            "required": ["message_id"],
            "properties": {"message_id": {"type": "string"}},
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "status": {"type": "string"},
                "message_id": {"type": "string"},
                "delivery_status": {"type": "string"},
                "read_status": {"type": "string"},
                "model_activation_status": {"type": "string"},
            },
        },
        limits={},
        status="tested",
        load=_op_peer_status,
    ),
    "peer.mark_read": Operation(
        id="peer.mark_read",
        version="1",
        domain="peer",
        summary="Record an explicit read receipt on a message addressed to you (updates read_status only)",
        capability=peer.CAP_PEER_ACK,
        mutation=True,
        approval="none",
        object_boundary="only recipients of the message may mark it read; never mutates delivery or model activation",
        service="nexus_peer_messaging.mark_read",
        evidence="persisted read_by + read_status + nexus.message_read event",
        input_schema={
            "type": "object",
            "required": ["message_id"],
            "properties": {"message_id": {"type": "string"}},
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "status": {"type": "string"},
                "message_id": {"type": "string"},
                "delivery_status": {"type": "string"},
                "read_status": {"type": "string"},
                "model_activation_status": {"type": "string"},
            },
        },
        limits={},
        status="tested",
        load=_op_peer_mark_read,
    ),
    "room.create": Operation(
        id="room.create",
        version="1",
        domain="room",
        summary="Create a shared discussion room with explicit membership bounded by your mandate",
        capability=peer.CAP_ROOM_MANAGE,
        mutation=True,
        approval="none",
        object_boundary="explicit members only; every other member must be in caller's allowed_recipients",
        service="nexus_peer_messaging.create_room",
        evidence="durable nexus_rooms record + nexus.room_created event",
        input_schema={
            "type": "object",
            "required": ["title", "members"],
            "properties": {
                "title": {"type": "string", "maxLength": peer.MAX_ROOM_TITLE},
                "topic": {"type": "string", "maxLength": peer.MAX_ROOM_TOPIC},
                "members": {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": peer.MAX_ROOM_MEMBERS},
            },
            "additionalProperties": False,
        },
        output_schema={"type": "object", "properties": {"status": {"type": "string"}, "room": {"type": "object"}}},
        limits={"max_members": peer.MAX_ROOM_MEMBERS, "max_rooms_per_principal": peer.MAX_ROOMS_PER_PRINCIPAL},
        status="tested",
        load=_op_room_create,
    ),
    "room.list": Operation(
        id="room.list",
        version="1",
        domain="room",
        summary="List shared discussion rooms you are an explicit member of",
        capability=peer.CAP_PEER_READ,
        mutation=False,
        approval="none",
        object_boundary="rooms with explicit membership of the calling principal only",
        service="nexus_peer_messaging.list_rooms",
        evidence="room metadata + message counts",
        input_schema={
            "type": "object",
            "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": peer.MAX_LIST_LIMIT}},
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {"status": {"type": "string"}, "rooms": {"type": "array"}, "total": {"type": "integer"}},
        },
        limits={"max_rows": peer.MAX_LIST_LIMIT},
        status="tested",
        load=_op_room_list,
    ),
    "room.read": Operation(
        id="room.read",
        version="1",
        domain="room",
        summary="Read a shared discussion room and its ordered messages",
        capability=peer.CAP_PEER_READ,
        mutation=False,
        approval="none",
        object_boundary="explicit room members only; non-members receive not_found",
        service="nexus_peer_messaging.read_room",
        evidence="ordered room messages from nexus_messages with three separate status fields",
        input_schema={
            "type": "object",
            "required": ["room_id"],
            "properties": {
                "room_id": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": peer.MAX_LIST_LIMIT},
                "include_bodies": {"type": "boolean"},
                "offset": {"type": "integer", "minimum": 0},
                "order": {"type": "string", "enum": ["asc", "desc"]},
            },
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "status": {"type": "string"},
                "room": {"type": "object"},
                "message_count": {"type": "integer"},
                "truncated": {"type": "boolean"},
                "offset": {"type": "integer"},
                "order": {"type": "string"},
                "next_offset": {"type": ["integer", "null"]},
                "messages": {"type": "array"},
            },
        },
        limits={"max_rows": peer.MAX_LIST_LIMIT, "max_body_bytes": MAX_BODY_READ_BYTES},
        status="tested",
        load=_op_room_read,
    ),
    "room.post": Operation(
        id="room.post",
        version="1",
        domain="room",
        summary="Post a message into a shared discussion room you belong to",
        capability=peer.CAP_PEER_SEND,
        mutation=True,
        approval="none",
        object_boundary="explicit room members only; every other member must be in caller's allowed_recipients",
        service="nexus_peer_messaging.post_to_room",
        evidence="durable nexus_messages row + 0600 body file + separate delivery/read/activation fields",
        input_schema={
            "type": "object",
            "required": ["room_id", "message_type", "summary", "idempotency_key"],
            "properties": {
                "room_id": {"type": "string", "maxLength": nexus_inbox.MAX_ID},
                **_MSG_PROPS,
            },
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "status": {"type": "string"},
                "message_id": {"type": "string"},
                "thread_id": {"type": "string"},
                "room_id": {"type": "string"},
                "delivery_status": {"type": "string"},
                "read_status": {"type": "string"},
                "model_activation_status": {"type": "string"},
            },
        },
        limits={
            "max_body_bytes": nexus_inbox.MAX_BODY,
            "rate_limit": nexus_inbox.RATE_LIMIT,
            "max_auto_reply_hops": peer.MAX_AUTO_REPLY_HOPS,
            "max_ping_pong_turns": peer.MAX_PING_PONG_TURNS,
        },
        status="tested",
        load=_op_room_post,
    ),
}
