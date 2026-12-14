"""The Nexus event catalogue: what a subscriber can ask to be woken for, and what the payload may contain.

Event ``data`` carries APPLICATION data only: identifiers and short facts, never instructions to a model and
never the internal deliverable. A subscriber fetches the full message through an authorised Nexus read
tool with the reference it was given (specification section 18: notifications hold a reference, not the
content). Every string field is length-bounded so the payload can never approach the 256 KiB limit.

The validator below is a deliberately small subset of JSON Schema (flat objects of strings/integers with
``required``, ``enum``, ``maxLength``, ``additionalProperties: false``): the catalogue is ours, and a full
schema engine would be a dependency for a surface this narrow.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

#: One capability gates all of them for now: knowing that a Nexus event exists reveals Nexus activity.
READ_CAPABILITY = "collaboration.read"
MAX_DATA_BYTES = 16 * 1024

_ID = {"type": "string", "maxLength": 80}
_TEXT = {"type": "string", "maxLength": 240}
_TIME = {"type": "string", "maxLength": 40}
_PRIORITY = {"type": "string", "enum": ["low", "normal", "high", "urgent"]}


@dataclass(frozen=True)
class EventDef:
    name: str
    description: str
    input_schema: dict[str, Any]
    payload_schema: dict[str, Any]
    capability: str = READ_CAPABILITY

    def as_listing(self) -> dict[str, Any]:
        return {"name": self.name, "description": self.description, "delivery": ["webhook"],
                "inputSchema": self.input_schema, "payloadSchema": self.payload_schema}


def _obj(props: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


_THREAD_FILTER = _obj({"thread_id": _ID}, [])
_TASK_FILTER = _obj({"task_id": _ID}, [])

CATALOG: dict[str, EventDef] = {d.name: d for d in (
    EventDef("nexus.message.created", "A message was addressed to your Nexus inbox.", _THREAD_FILTER,
             _obj({"message_id": _ID, "thread_id": _ID, "message_type": _ID, "priority": _PRIORITY,
                   "sender_principal": _ID, "task_id": _ID, "correlation_id": _ID, "summary": _TEXT, "created_at": _TIME},
                  ["message_id", "thread_id", "message_type", "priority", "sender_principal", "correlation_id", "created_at"])),
    EventDef("nexus.mention.created", "You were mentioned in a Nexus thread.", _THREAD_FILTER,
             _obj({"message_id": _ID, "thread_id": _ID, "mentioned_by": _ID, "correlation_id": _ID, "created_at": _TIME},
                  ["message_id", "thread_id", "mentioned_by", "correlation_id", "created_at"])),
    EventDef("nexus.review.requested", "An independent review was requested of a concrete revision.", _TASK_FILTER,
             _obj({"review_id": _ID, "task_id": _ID, "revision": _ID, "priority": _PRIORITY, "deadline": _TIME,
                   "correlation_id": _ID, "created_at": _TIME},
                  ["review_id", "task_id", "revision", "priority", "correlation_id", "created_at"])),
    EventDef("nexus.review.completed", "A review you requested or follow was completed.", _TASK_FILTER,
             _obj({"review_id": _ID, "task_id": _ID, "revision": _ID,
                   "verdict": {"type": "string", "enum": ["accepted", "changes_requested", "rejected",
                                                          "insufficient_evidence", "blocked"]},
                   "correlation_id": _ID, "created_at": _TIME},
                  ["review_id", "task_id", "revision", "verdict", "correlation_id", "created_at"])),
    EventDef("nexus.priority.ping", "A time-sensitive question that needs attention soon.", _obj({}, []),
             _obj({"ping_id": _ID, "reason_code": {"type": "string", "enum": ["blocking_review", "time_sensitive_question",
                                                                              "critical_finding"]},
                   "message_id": _ID, "task_id": _ID, "deadline": _TIME, "correlation_id": _ID, "created_at": _TIME},
                  ["ping_id", "reason_code", "correlation_id", "created_at"])),
    EventDef("nexus.task.updated", "A side task you own or follow changed status.", _TASK_FILTER,
             _obj({"task_id": _ID, "status": _ID, "previous_status": _ID, "updated_by": _ID, "correlation_id": _ID,
                   "created_at": _TIME},
                  ["task_id", "status", "updated_by", "correlation_id", "created_at"])),
)}


class SchemaError(ValueError):
    """A value does not fit the catalogue schema. ``path`` names where."""


def _check(schema: dict[str, Any], value: Any, path: str) -> None:
    kind = schema.get("type")
    if kind == "object":
        if not isinstance(value, dict):
            raise SchemaError(f"{path or 'value'}: expected object")
        props = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                raise SchemaError(f"{path + '.' if path else ''}{key}: required")
        for key, item in value.items():
            if key not in props:
                if schema.get("additionalProperties") is False:
                    raise SchemaError(f"{path + '.' if path else ''}{key}: not allowed")
                continue
            _check(props[key], item, f"{path + '.' if path else ''}{key}")
    elif kind == "string":
        if not isinstance(value, str):
            raise SchemaError(f"{path}: expected string")
        if len(value) > int(schema.get("maxLength", 1 << 20)):
            raise SchemaError(f"{path}: too long")
        if "enum" in schema and value not in schema["enum"]:
            raise SchemaError(f"{path}: not one of {schema['enum']}")
    else:  # a schema kind we never wrote must not silently pass everything
        raise SchemaError(f"{path}: unsupported schema type {kind!r}")


def canonical(arguments: dict[str, Any]) -> str:
    return json.dumps(arguments, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def definition(name: str) -> EventDef | None:
    return CATALOG.get(str(name or ""))


def list_events(mandate: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Only the events this principal may know about (the specification requires server-side filtering)."""
    caps = set((mandate or {}).get("capabilities") or ())
    return [d.as_listing() for d in CATALOG.values() if d.capability in caps]


def validate_arguments(defn: EventDef, arguments: Any) -> dict[str, Any]:
    args = {} if arguments is None else arguments
    _check(defn.input_schema, args, "arguments")
    return args


def validate_payload(defn: EventDef, data: Any) -> None:
    _check(defn.payload_schema, data, "data")
    if len(json.dumps(data, ensure_ascii=False).encode()) > MAX_DATA_BYTES:
        raise SchemaError("data: too large")
