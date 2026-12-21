"""Atomic routine booking and definition creation, on the existing routine tables.

Home callbacks are trusted server code and must use the supplied connection;
opening a write connection or ensuring schemas inside them is not supported.
"""
from __future__ import annotations

import sqlite3
from typing import Any, Mapping, Callable
from core.runtime.db_core import connect
from core.runtime import db_routines as _facade
from core.services.routine_crypto import seal
from core.services.routine_types import AccessScope, RoutineStatus


def _id(prefix):
    return _facade._id(prefix)


def _now():
    return _facade._now()


def _json_bytes(value):
    return _facade._json_bytes(value)


def _definition_snapshot(values):
    return _facade._definition_snapshot(values)


def _routine_values(row, decrypt_for=None):
    return _facade._routine_values(row, decrypt_for=decrypt_for)


def _insert_routine(
    conn: sqlite3.Connection, *, owner_user_id: str, access_scope: str, name: str, instruction: bytes,
    capability_scope: str, trigger_kind: str, trigger_config: Mapping[str, object],
    permission_policy: Mapping[str, object], delivery_policy: Mapping[str, object],
    inbox_policy: Mapping[str, object], retention_policy: Mapping[str, object],
    failure_policy: Mapping[str, object], created_by: str = "user",
    status: str = "active", workspace_name: str = "", workspace_kind: str = "",
    workspace_root: str = "", jarvis_restart_allowed: bool = False,
    routine_id: str | None = None,
) -> dict[str, Any]:
    owner = str(owner_user_id or "").strip()
    if not owner:
        raise ValueError("owner_user_id is required")
    AccessScope(access_scope)
    RoutineStatus(status)
    rid = routine_id or _id("routine")
    now = _now()
    values = {
        "name": name,
        "instruction": instruction,
        "capability_scope": capability_scope,
        "workspace": {"name": workspace_name, "kind": workspace_kind, "root": workspace_root},
        "trigger_kind": trigger_kind,
        "trigger_config": trigger_config,
        "permission_policy": permission_policy,
        "delivery_policy": delivery_policy,
        "inbox_policy": inbox_policy,
        "retention_policy": retention_policy,
        "failure_policy": failure_policy,
        "jarvis_restart_allowed": jarvis_restart_allowed,
    }
    snapshot = seal(owner, _json_bytes(_definition_snapshot(values)))
    conn.execute(
        "INSERT INTO routines (routine_id,owner_user_id,access_scope,created_by,name_enc,"
        "instruction_enc,capability_scope,workspace_enc,trigger_kind,trigger_config_enc,"
        "permission_policy_enc,delivery_policy_enc,inbox_policy_enc,retention_policy_enc,"
        "failure_policy_enc,jarvis_restart_allowed,status,version,created_at,updated_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?)",
        (rid, owner, access_scope, created_by, seal(owner, name.encode("utf-8")),
         seal(owner, instruction), capability_scope, seal(owner, _json_bytes(values["workspace"])),
         trigger_kind, seal(owner, _json_bytes(trigger_config)),
         seal(owner, _json_bytes(permission_policy)), seal(owner, _json_bytes(delivery_policy)),
         seal(owner, _json_bytes(inbox_policy)), seal(owner, _json_bytes(retention_policy)),
         seal(owner, _json_bytes(failure_policy)), int(jarvis_restart_allowed), status, now, now),
    )
    conn.execute(
        "INSERT INTO routine_versions (routine_id,version,definition_snapshot_enc,created_at) "
        "VALUES (?,1,?,?)", (rid, snapshot, now),
    )
    conn.execute(
        "INSERT INTO routine_inbox_preferences "
        "(owner_user_id,routine_id,policy_enc,created_at,updated_at) VALUES (?,?,?,?,?)",
        (owner, rid, seal(owner, _json_bytes(inbox_policy)), now, now),
    )
    row = conn.execute("SELECT * FROM routines WHERE routine_id=?", (rid,)).fetchone()
    return _routine_values(row, decrypt_for=owner)


def create_routine(**values) -> dict[str, Any]:
    with connect() as conn:
        _facade._ensure_tables(conn)
        return _insert_routine(conn, **values)


class BookingConflict(ValueError):
    """The owner already used this booking identity for a different payload."""


def create_booked_routine(*, owner_user_id: str, booking_key: str,
                          booking_payload_hash: str, values: Mapping[str, Any],
                          prepare_home: Callable[[sqlite3.Connection, str], Mapping]) -> dict:
    owner, key, fingerprint = str(owner_user_id or '').strip(), str(booking_key or '').strip(), str(booking_payload_hash or '')
    if not owner or not key or len(key) > 256 or len(fingerprint) != 64 or any(c not in '0123456789abcdef' for c in fingerprint):
        raise ValueError('valid owner, booking_key and canonical SHA256 payload hash required')
    if not callable(prepare_home) or {'owner_user_id', 'routine_id'} & values.keys():
        raise ValueError('booking controls owner and routine identity')
    with connect() as conn:
        _facade._ensure_tables(conn)
        conn.commit()
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT * FROM routines WHERE owner_user_id=? AND booking_key=?', (owner, key)).fetchone()
        if row is not None:
            if row['booking_payload_hash'] != fingerprint:
                raise BookingConflict('booking_key payload conflict')
            return {**_routine_values(row, decrypt_for=owner), 'booking_replayed': True}
        rid = _id('routine')
        delivery_policy = prepare_home(conn, rid)
        if not isinstance(delivery_policy, Mapping):
            raise ValueError('prepare_home must return verified delivery policy')
        _insert_routine(conn, owner_user_id=owner, routine_id=rid,
                        **{**values, 'delivery_policy': dict(delivery_policy)})
        conn.execute('UPDATE routines SET booking_key=?, booking_payload_hash=?, booking_projection_pending=1 WHERE routine_id=?',
                     (key, fingerprint, rid))
        row = conn.execute('SELECT * FROM routines WHERE routine_id=?', (rid,)).fetchone()
        return {**_routine_values(row, decrypt_for=owner), 'booking_replayed': False}


def mark_booking_projected(routine_id: str, *, owner_user_id: str, booking_key: str,
                          booking_payload_hash: str) -> bool:
    """Clear only the acknowledged booking's repair marker, never another owner's."""
    if not booking_key or not booking_payload_hash:
        return False
    with connect() as conn:
        _facade._ensure_tables(conn)
        return conn.execute('UPDATE routines SET booking_projection_pending=0 WHERE routine_id=? AND owner_user_id=? AND booking_key=? AND booking_payload_hash=?',
            (routine_id, owner_user_id, booking_key, booking_payload_hash)).rowcount == 1
