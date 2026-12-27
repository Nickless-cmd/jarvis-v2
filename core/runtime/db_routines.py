"""SQLite repository for first-class, owner-scoped Routines.

All private definition, execution, event, delivery and migration payloads are
sealed before they cross the database boundary.  This module deliberately has
no dependency on chat sessions or their inboxes.
"""
from __future__ import annotations

import base64
import copy
import hashlib
import json
import pickle
import sqlite3
import threading
import time
from contextlib import closing
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Mapping

from core.runtime.db_core import connect
from core.services.routine_crypto import open_sealed, seal
from core.services.routine_types import AccessScope, RoutineStatus, RunStatus


_ROUTINE_STATUSES = tuple(item.value for item in RoutineStatus)
_RUN_STATUSES = tuple(item.value for item in RunStatus)
_DELIVERY_STATUSES = ("pending", "claimed", "retry", "delivered", "failed", "cancelled")


def _sql_values(values: tuple[str, ...]) -> str:
    return ",".join(f"'{value}'" for value in values)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def _json_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _open_json(owner_user_id: str, blob: bytes) -> Any:
    return json.loads(open_sealed(owner_user_id, bytes(blob)).decode("utf-8"))


from core.runtime.db_routine_schema import _ensure_tables


def _definition_snapshot(values: Mapping[str, Any]) -> dict[str, Any]:
    instruction = values["instruction"]
    if not isinstance(instruction, bytes):
        instruction = str(instruction).encode("utf-8")
    return {
        "name": str(values["name"]),
        "instruction_b64": base64.b64encode(instruction).decode("ascii"),
        "capability_scope": str(values["capability_scope"]),
        "workspace": dict(values.get("workspace") or {}),
        "trigger_kind": str(values["trigger_kind"]),
        "trigger_config": dict(values.get("trigger_config") or {}),
        "permission_policy": dict(values.get("permission_policy") or {}),
        "delivery_policy": dict(values.get("delivery_policy") or {}),
        "inbox_policy": dict(values.get("inbox_policy") or {}),
        "retention_policy": dict(values.get("retention_policy") or {}),
        "failure_policy": dict(values.get("failure_policy") or {}),
        "jarvis_restart_allowed": bool(values.get("jarvis_restart_allowed", False)),
    }


def _routine_values(row: sqlite3.Row, decrypt_for: str | None = None) -> dict[str, Any]:
    result = dict(row)
    if decrypt_for is not None:
        result.update(
            name=open_sealed(decrypt_for, bytes(row["name_enc"])).decode("utf-8"),
            instruction=open_sealed(decrypt_for, bytes(row["instruction_enc"])),
            workspace=_open_json(decrypt_for, row["workspace_enc"]),
            trigger_config=_open_json(decrypt_for, row["trigger_config_enc"]),
            permission_policy=_open_json(decrypt_for, row["permission_policy_enc"]),
            delivery_policy=_open_json(decrypt_for, row["delivery_policy_enc"]),
            inbox_policy=_open_json(decrypt_for, row["inbox_policy_enc"]),
            retention_policy=_open_json(decrypt_for, row["retention_policy_enc"]),
            failure_policy=_open_json(decrypt_for, row["failure_policy_enc"]),
        )
    for key in tuple(result):
        if key.endswith("_enc"):
            result.pop(key)
    result["jarvis_restart_allowed"] = bool(result["jarvis_restart_allowed"])
    return result


from core.runtime.db_routine_booking import (
    create_routine, create_booked_routine, mark_booking_projected, BookingConflict,
)


def get_routine(routine_id: str, *, decrypt_for: str | None = None) -> dict[str, Any] | None:
    with connect() as conn:
        _ensure_tables(conn)
        row = conn.execute("SELECT * FROM routines WHERE routine_id=?", (routine_id,)).fetchone()
    return None if row is None else _routine_values(row, decrypt_for=decrypt_for)


_LIST_CACHE_TTL_S = 30.0
_LIST_CACHE_MAX = 64
_LIST_CACHE: dict[tuple, tuple[float, list[dict[str, Any]]]] = {}
_LIST_CACHE_LOCK = threading.Lock()


def clear_list_cache() -> None:
    with _LIST_CACHE_LOCK:
        _LIST_CACHE.clear()


def list_routines(
    *, owner_user_id: str, include_deleted: bool = False,
    include_legacy_history: bool = False, decrypt_for: str | None = None,
) -> list[dict[str, Any]]:
    query = "SELECT * FROM routines WHERE owner_user_id=?"
    params: list[object] = [owner_user_id]
    if not include_deleted:
        query += " AND status != 'deleted'"
    if not include_legacy_history:
        # De tidlige migrationer lavede én Routine-definition pr. historisk
        # ``auto-<origin>-<dag>``-session. De rækker er proveniens/historik,
        # ikke noget brugeren kan eller skal genoptage som 197 særskilte
        # rutiner. Bevar dem og deres krypterede links i databasen, men vis kun
        # egentlige definitioner i biblioteket. Nye systemdefinitioner har
        # ``created_by='system'`` og rammes derfor ikke af filteret.
        query += (
            " AND NOT (created_by='migration' AND EXISTS ("
            "SELECT 1 FROM routine_legacy_links legacy "
            "WHERE legacy.routine_id=routines.routine_id "
            "AND legacy.source_kind='autonomous_session'))"
        )
    query += " ORDER BY updated_at DESC, routine_id"
    with connect() as conn:
        _ensure_tables(conn)
        rows = conn.execute(query, params).fetchall()
    if decrypt_for is None:
        return [_routine_values(row) for row in rows]
    # MAALT 22/12-2026 (py-spy, 60 s): routine-listen var 16 % af den travle API-tid — hver visning dekrypterede
    # ni felter pr. rutine. Raekkerne (inkl. de krypterede blobs) afgoer nøjagtigt hvad dekrypteringen giver, saa
    # samme raa raekker = samme svar: ingen tidsbaseret gaetteri om hvornaar en rutine er aendret. TTL'en er kun
    # et loft for hvor laenge klartekst maa blive i hukommelsen (samme 30 s som DEK-cachen i keyring_store).
    digest = hashlib.blake2b(pickle.dumps([tuple(r) for r in rows], protocol=4), digest_size=16).hexdigest()
    key = (owner_user_id, decrypt_for, include_deleted, include_legacy_history, digest)
    now = time.monotonic()
    with _LIST_CACHE_LOCK:
        hit = _LIST_CACHE.get(key)
        if hit is not None and now - hit[0] < _LIST_CACHE_TTL_S:
            return copy.deepcopy(hit[1])
    values = [_routine_values(row, decrypt_for=decrypt_for) for row in rows]
    with _LIST_CACHE_LOCK:
        if len(_LIST_CACHE) >= _LIST_CACHE_MAX:
            _LIST_CACHE.clear()
        _LIST_CACHE[key] = (now, copy.deepcopy(values))
    return values


def routine_has_legacy_link(routine_id: str) -> bool:
    """Har rutinen en oprindelig (legacy) kilde der selv styrer dens tidsplan?

    Sandt betyder: ``recurring_tasks``/``scheduled_tasks`` fyrer den allerede
    gennem ``RoutineTriggerAdapters``. Scheduleren skal derfor holde sig væk —
    ellers får brugeren to runs af samme opgave. Målt 25/10-2026 havde 198
    rutiner et sådant link, og cutover var slukket, så legacy-vejen var den
    aktive for dem alle.
    """
    with connect() as conn:
        _ensure_tables(conn)
        row = conn.execute(
            "SELECT 1 FROM routine_legacy_links WHERE routine_id=? LIMIT 1",
            (routine_id,),
        ).fetchone()
    return row is not None


def list_schedulable_routines() -> list[dict[str, Any]]:
    """Alle AKTIVE rutiner med en tids-trigger — på tværs af ALLE ejere.

    Returnerer kun de felter scheduleren må se: id, ejer og tidsanker. Selve
    ``trigger_config`` er krypteret og dekrypteres af kalderen med EJERENS
    nøgle (``get_routine(decrypt_for=...)``) — en scheduler må ikke kunne læse
    indhold den ikke ejer.

    Målt 25/10-2026: præcis to rækker kvalificerede (én ``interval`` for
    ejeren, én ``schedule`` for en partner), så en scheduler kan tændes uden
    at 201 migrerede rutiner pludselig fyrer.
    """
    with connect() as conn:
        _ensure_tables(conn)
        rows = conn.execute(
            "SELECT routine_id, owner_user_id, trigger_kind, created_at "
            "FROM routines WHERE status='active' "
            "AND trigger_kind IN ('schedule','interval') "
            "ORDER BY created_at"
        ).fetchall()
    return [dict(row) for row in rows]


def _dedicated_connect() -> sqlite3.Connection:
    from core.runtime import db_core
    return db_core._make_connection(db_core.ClosingConnection)


def transition_routine(
    routine_id: str, *, to_status: str, expected_version: int | None = None,
    expected_status: str | None = None,
    mutation_guard: Any = None,
) -> dict[str, Any]:
    RoutineStatus(to_status)
    guard = None
    if mutation_guard is not None:
        from core.services.routine_scoped_mutation import require_guard_token, verify_in_transaction
        guard = require_guard_token(mutation_guard)
    now = _now()
    conn_cm = closing(_dedicated_connect()) if guard is not None else connect()
    with conn_cm as conn:
        _ensure_tables(conn)
        conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute("SELECT * FROM routines WHERE routine_id=?", (routine_id,)).fetchone()
            if row is None:
                raise KeyError(routine_id)
            if guard is not None:
                verify_in_transaction(conn, row, guard)
            current_version = int(row["version"])
            if expected_version is not None and current_version != int(expected_version):
                raise ValueError("stale routine version")
            current_status = str(row["status"])
            if expected_status is not None and current_status != str(expected_status):
                raise ValueError("stale routine status")
            stopped_at = now if to_status == "stopped" else row["stopped_at"]
            archived_at = now if to_status == "archived" else row["archived_at"]
            deleted_at = now if to_status == "deleted" else row["deleted_at"]
            changed = conn.execute(
                "UPDATE routines SET status=?,updated_at=?,stopped_at=?,archived_at=?,"
                "deleted_at=? WHERE routine_id=? AND version=? AND status=?",
                (to_status, now, stopped_at, archived_at, deleted_at,
                 routine_id, current_version, current_status),
            )
            if changed.rowcount != 1:
                raise ValueError("stale routine version")
            updated = conn.execute("SELECT * FROM routines WHERE routine_id=?", (routine_id,)).fetchone()
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return _routine_values(updated)


def update_routine_definition(
    routine_id: str, *, expected_version: int, changes: Mapping[str, object],
    reactivate: bool = False,
    expected_status: str | None = None,
    mutation_guard: Any = None,
) -> dict[str, Any]:
    """Atomically write a new immutable definition version."""
    allowed = {
        "name", "instruction", "capability_scope", "trigger_kind", "trigger_config",
        "permission_policy", "delivery_policy", "inbox_policy", "retention_policy",
        "failure_policy", "workspace_name", "workspace_kind", "workspace_root",
        "jarvis_restart_allowed",
    }
    unknown = set(changes) - allowed
    if unknown:
        raise ValueError(f"unknown routine fields: {sorted(unknown)}")
    guard = None
    if mutation_guard is not None:
        from core.services.routine_scoped_mutation import (
            require_guard_token,
            verify_in_transaction,
            verify_update_changes,
        )
        guard = require_guard_token(mutation_guard)
        verify_update_changes(guard, changes)
    conn_cm = closing(_dedicated_connect()) if guard is not None else connect()
    with conn_cm as conn:
        _ensure_tables(conn)
        conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute("SELECT * FROM routines WHERE routine_id=?", (routine_id,)).fetchone()
            if row is None:
                raise KeyError(routine_id)
            if guard is not None:
                verify_in_transaction(conn, row, guard)
            if int(row["version"]) != int(expected_version):
                raise ValueError("stale routine version")
            current_status = str(row["status"])
            if expected_status is not None and current_status != str(expected_status):
                raise ValueError("stale routine status")
            owner = str(row["owner_user_id"])
            current = _routine_values(row, decrypt_for=owner)
            workspace = dict(current["workspace"])
            for field in ("name", "kind", "root"):
                change_key = f"workspace_{field}"
                if change_key in changes:
                    workspace[field] = str(changes[change_key])
            instruction = changes.get("instruction", current["instruction"])
            if isinstance(instruction, str):
                instruction = instruction.encode("utf-8")
            values = {
                "name": changes.get("name", current["name"]),
                "instruction": instruction,
                "capability_scope": changes.get("capability_scope", current["capability_scope"]),
                "workspace": workspace,
                "trigger_kind": changes.get("trigger_kind", current["trigger_kind"]),
                "trigger_config": changes.get("trigger_config", current["trigger_config"]),
                "permission_policy": changes.get("permission_policy", current["permission_policy"]),
                "delivery_policy": changes.get("delivery_policy", current["delivery_policy"]),
                "inbox_policy": changes.get("inbox_policy", current["inbox_policy"]),
                "retention_policy": changes.get("retention_policy", current["retention_policy"]),
                "failure_policy": changes.get("failure_policy", current["failure_policy"]),
                "jarvis_restart_allowed": changes.get(
                    "jarvis_restart_allowed", current["jarvis_restart_allowed"]
                ),
            }
            version = int(row["version"]) + 1
            status = "active" if reactivate else current_status
            now = _now()
            changed = conn.execute(
                "UPDATE routines SET name_enc=?,instruction_enc=?,capability_scope=?,workspace_enc=?,"
                "trigger_kind=?,trigger_config_enc=?,permission_policy_enc=?,delivery_policy_enc=?,"
                "inbox_policy_enc=?,retention_policy_enc=?,failure_policy_enc=?,"
                "jarvis_restart_allowed=?,status=?,version=?,updated_at=? "
                "WHERE routine_id=? AND version=? AND status=?",
                (seal(owner, str(values["name"]).encode("utf-8")), seal(owner, instruction),
                 values["capability_scope"], seal(owner, _json_bytes(workspace)),
                 values["trigger_kind"], seal(owner, _json_bytes(values["trigger_config"])),
                 seal(owner, _json_bytes(values["permission_policy"])),
                 seal(owner, _json_bytes(values["delivery_policy"])),
                 seal(owner, _json_bytes(values["inbox_policy"])),
                 seal(owner, _json_bytes(values["retention_policy"])),
                 seal(owner, _json_bytes(values["failure_policy"])),
                 int(bool(values["jarvis_restart_allowed"])), status, version, now,
                 routine_id, expected_version, current_status),
            )
            if changed.rowcount != 1:
                raise ValueError("stale routine version")
            conn.execute(
                "INSERT INTO routine_versions (routine_id,version,definition_snapshot_enc,created_at) "
                "VALUES (?,?,?,?)",
                (routine_id, version, seal(owner, _json_bytes(_definition_snapshot(values))), now),
            )
            if "inbox_policy" in changes:
                conn.execute(
                    "UPDATE routine_inbox_preferences SET policy_enc=?,updated_at=? "
                    "WHERE owner_user_id=? AND routine_id=?",
                    (seal(owner, _json_bytes(values["inbox_policy"])), now, owner, routine_id),
                )
            updated = conn.execute("SELECT * FROM routines WHERE routine_id=?", (routine_id,)).fetchone()
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return _routine_values(updated, decrypt_for=owner)


def transfer_ownership(
    routine_id: str, *, to_owner_user_id: str,
) -> dict[str, Any]:
    """Move a Routine and its entire history to another owner.

    Routine content is sealed per owner (``routine_crypto.seal`` binds every
    ``_enc`` column to the owner's keyring entry), so changing the
    ``owner_user_id`` column alone leaves rows the new owner cannot open — the
    next read raises ``DecryptionError``. Every sealed value must therefore be
    opened with the OLD key and re-sealed with the NEW one, in the same
    transaction.

    The history is not optional: ``get_run(decrypt_for=<the run's own owner>)``
    means the new owner's view of their own Routine includes its past runs. A
    transfer that only re-seals ``routines`` and ``routine_versions`` leaves
    those runs unreadable, and ``create_run`` copies the version snapshot
    verbatim, so a stale snapshot breaks the next scheduled fire.

    Measured 29/10-2026 on a real Routine: 7 tables, 244 sealed values.
    """
    new_owner = str(to_owner_user_id or "").strip()
    if not new_owner:
        raise ValueError("to_owner_user_id is required")

    with connect() as conn:
        _ensure_tables(conn)
        conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute("SELECT * FROM routines WHERE routine_id=?", (routine_id,)).fetchone()
            if row is None:
                raise KeyError(routine_id)
            old_owner = str(row["owner_user_id"])
            if old_owner == new_owner:
                conn.rollback()
                return _routine_values(row, decrypt_for=new_owner)

            def reseal(blob: object) -> object:
                if blob is None:
                    return None
                return seal(new_owner, open_sealed(old_owner, bytes(blob)))

            enc_columns = (
                "name_enc", "instruction_enc", "workspace_enc", "trigger_config_enc",
                "permission_policy_enc", "delivery_policy_enc", "inbox_policy_enc",
                "retention_policy_enc", "failure_policy_enc",
            )
            conn.execute(
                "UPDATE routines SET " + ",".join(f"{c}=?" for c in enc_columns)
                + ",owner_user_id=?,updated_at=? WHERE routine_id=?",
                (*[reseal(row[c]) for c in enc_columns], new_owner, _now(), routine_id),
            )

            # Version snapshots carry no owner column but are sealed per owner,
            # and create_run copies the current one into every new run.
            for version_row in conn.execute(
                "SELECT version, definition_snapshot_enc FROM routine_versions WHERE routine_id=?",
                (routine_id,),
            ).fetchall():
                conn.execute(
                    "UPDATE routine_versions SET definition_snapshot_enc=? "
                    "WHERE routine_id=? AND version=?",
                    (reseal(version_row["definition_snapshot_enc"]), routine_id, version_row["version"]),
                )

            run_columns = (
                "definition_snapshot_enc", "execution_context_enc", "usage_enc",
                "result_enc", "diagnostic_projection_enc",
            )
            run_ids: list[str] = []
            for run_row in conn.execute(
                "SELECT * FROM routine_runs WHERE routine_id=?", (routine_id,),
            ).fetchall():
                run_ids.append(str(run_row["run_id"]))
                conn.execute(
                    "UPDATE routine_runs SET " + ",".join(f"{c}=?" for c in run_columns)
                    + ",owner_user_id=?,updated_at=? WHERE run_id=?",
                    (*[reseal(run_row[c]) for c in run_columns], new_owner, _now(), run_row["run_id"]),
                )

            if run_ids:
                marks = ",".join("?" for _ in run_ids)
                for event_row in conn.execute(
                    f"SELECT event_id, payload_enc FROM routine_run_events WHERE run_id IN ({marks})",
                    run_ids,
                ).fetchall():
                    conn.execute(
                        "UPDATE routine_run_events SET payload_enc=? WHERE event_id=?",
                        (reseal(event_row["payload_enc"]), event_row["event_id"]),
                    )
                for effect_row in conn.execute(
                    f"SELECT effect_id, tool_name_enc FROM routine_tool_effects WHERE run_id IN ({marks})",
                    run_ids,
                ).fetchall():
                    conn.execute(
                        "UPDATE routine_tool_effects SET tool_name_enc=? WHERE effect_id=?",
                        (reseal(effect_row["tool_name_enc"]), effect_row["effect_id"]),
                    )
                for delivery_row in conn.execute(
                    f"SELECT delivery_id, payload_enc, receipt_enc FROM routine_deliveries "
                    f"WHERE run_id IN ({marks})",
                    run_ids,
                ).fetchall():
                    conn.execute(
                        "UPDATE routine_deliveries SET payload_enc=?,receipt_enc=?,owner_user_id=? "
                        "WHERE delivery_id=?",
                        (reseal(delivery_row["payload_enc"]), reseal(delivery_row["receipt_enc"]),
                         new_owner, delivery_row["delivery_id"]),
                    )

            conn.execute(
                "UPDATE routine_inbox_preferences SET policy_enc=?,owner_user_id=?,updated_at=? "
                "WHERE routine_id=?",
                (seal(new_owner, _json_bytes(_open_json(old_owner, row["inbox_policy_enc"]))),
                 new_owner, _now(), routine_id),
            )

            moved = conn.execute("SELECT * FROM routines WHERE routine_id=?", (routine_id,)).fetchone()
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return _routine_values(moved, decrypt_for=new_owner)


def stop_routine(routine_id: str, *, expected_version: int | None = None) -> dict[str, Any]:
    """Stop a definition and revoke/cancel all unfinished work atomically."""
    with connect() as conn:
        _ensure_tables(conn)
        conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute("SELECT * FROM routines WHERE routine_id=?", (routine_id,)).fetchone()
            if row is None:
                raise KeyError(routine_id)
            if expected_version is not None and int(row["version"]) != int(expected_version):
                raise ValueError("stale routine version")
            if row["status"] != "stopped":
                now = _now()
                conn.execute(
                    "UPDATE routines SET status='stopped',stopped_at=?,updated_at=? WHERE routine_id=?",
                    (now, now, routine_id),
                )
                conn.execute(
                    "UPDATE routine_runs SET status='cancelled',finished_at=?,updated_at=? "
                    "WHERE routine_id=? AND status='queued'", (now, now, routine_id),
                )
                conn.execute(
                    "UPDATE routine_runs SET status='cancelling',lease_holder=NULL,"
                    "lease_generation=lease_generation+1,updated_at=? "
                    "WHERE routine_id=? AND status='running'", (now, routine_id),
                )
            updated = conn.execute("SELECT * FROM routines WHERE routine_id=?", (routine_id,)).fetchone()
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return _routine_values(updated)


def create_run(
    *, routine_id: str, idempotency_key: str, trigger_source: str = "manual",
    execution_context: Mapping[str, object] | None = None,
) -> dict[str, Any]:
    key = str(idempotency_key or "").strip()
    if not key:
        raise ValueError("idempotency_key is required")
    with connect() as conn:
        _ensure_tables(conn)
        existing = conn.execute(
            "SELECT * FROM routine_runs WHERE routine_id=? AND idempotency_key=?",
            (routine_id, key),
        ).fetchone()
        if existing is not None:
            return dict(existing)
        routine = conn.execute("SELECT * FROM routines WHERE routine_id=?", (routine_id,)).fetchone()
        if routine is None:
            raise KeyError(routine_id)
        version = int(routine["version"])
        snapshot = conn.execute(
            "SELECT definition_snapshot_enc FROM routine_versions WHERE routine_id=? AND version=?",
            (routine_id, version),
        ).fetchone()[0]
        run_id = _id("run")
        now = _now()
        context_enc = seal(str(routine["owner_user_id"]), _json_bytes(dict(execution_context or {})))
        try:
            conn.execute(
                "INSERT INTO routine_runs (run_id,routine_id,owner_user_id,access_scope,"
                "idempotency_key,routine_version,definition_snapshot_enc,execution_context_enc,"
                "status,trigger_source,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (run_id, routine_id, routine["owner_user_id"], routine["access_scope"], key,
                 version, snapshot, context_enc, "queued", trigger_source, now, now),
            )
        except sqlite3.IntegrityError:
            replay = conn.execute(
                "SELECT * FROM routine_runs WHERE routine_id=? AND idempotency_key=?",
                (routine_id, key),
            ).fetchone()
            if replay is None:
                raise
            return dict(replay)
        return dict(conn.execute("SELECT * FROM routine_runs WHERE run_id=?", (run_id,)).fetchone())


def get_run(run_id: str, *, decrypt_for: str | None = None) -> dict[str, Any] | None:
    with connect() as conn:
        _ensure_tables(conn)
        row = conn.execute("SELECT * FROM routine_runs WHERE run_id=?", (run_id,)).fetchone()
    if row is None:
        return None
    result = dict(row)
    if decrypt_for is not None:
        result["execution_context"] = _open_json(decrypt_for, row["execution_context_enc"])
        snapshot = _open_json(decrypt_for, row["definition_snapshot_enc"])
        snapshot["instruction"] = base64.b64decode(snapshot.pop("instruction_b64"))
        result["definition_snapshot"] = snapshot
        if row["result_enc"] is not None:
            result["result"] = open_sealed(decrypt_for, bytes(row["result_enc"]))
    for key in tuple(result):
        if key.endswith("_enc"):
            result.pop(key)
    return result


def list_runs(
    routine_id: str, *, decrypt_for: str | None = None
) -> list[dict[str, Any]]:
    """Rutinens kørsler, ældste først.

    ``decrypt_for`` lukker ``result_enc`` og definitionens instruktion op.
    Uden den kommer rækkerne RÅ ud — og da både svaret og instruktionen bor i
    krypterede BLOB-kolonner, ser læseren dem slet ikke. Målt 15/11-2026:
    ``backfill`` skrev «(kørslen gav intet svar)» for kørsler der havde 5.662
    tegns svar, fordi den ledte efter et ``result``-felt der først findes
    efter dekryptering. Standard er None, så en kaldende part der kun skal
    have status og id ikke betaler for dekrypteringen.
    """
    with connect() as conn:
        _ensure_tables(conn)
        rows = conn.execute(
            "SELECT * FROM routine_runs WHERE routine_id=? ORDER BY created_at,run_id",
            (routine_id,),
        ).fetchall()
    items = [dict(row) for row in rows]
    if decrypt_for is None:
        return items
    for item in items:
        if item.get("result_enc") is not None:
            item["result"] = open_sealed(decrypt_for, bytes(item["result_enc"]))
        if item.get("execution_context_enc") is not None:
            item["execution_context"] = _open_json(
                decrypt_for, item["execution_context_enc"]
            )
        if item.get("definition_snapshot_enc") is not None:
            snapshot = _open_json(decrypt_for, item["definition_snapshot_enc"])
            raa = snapshot.pop("instruction_b64", None)
            if raa is not None:
                snapshot["instruction"] = base64.b64decode(raa)
            item["definition_snapshot"] = snapshot
    return items


def cancel_run(run_id: str) -> dict[str, Any]:
    with connect() as conn:
        _ensure_tables(conn)
        row = conn.execute("SELECT * FROM routine_runs WHERE run_id=?", (run_id,)).fetchone()
        if row is None:
            raise KeyError(run_id)
        now = _now()
        if row["status"] == "queued":
            conn.execute(
                "UPDATE routine_runs SET status='cancelled',finished_at=?,updated_at=? WHERE run_id=?",
                (now, now, run_id),
            )
        elif row["status"] == "running":
            conn.execute(
                "UPDATE routine_runs SET status='cancelling',lease_holder=NULL,"
                "lease_generation=lease_generation+1,updated_at=? WHERE run_id=?",
                (now, run_id),
            )
        return dict(conn.execute("SELECT * FROM routine_runs WHERE run_id=?", (run_id,)).fetchone())


def list_stopped_routines(*, before: str) -> list[dict[str, Any]]:
    with connect() as conn:
        _ensure_tables(conn)
        rows = conn.execute(
            "SELECT * FROM routines WHERE status='stopped' AND stopped_at IS NOT NULL "
            "AND stopped_at < ? ORDER BY stopped_at,routine_id", (before,),
        ).fetchall()
    return [_routine_values(row, decrypt_for=str(row["owner_user_id"])) for row in rows]


def delete_routine_content(routine_id: str, *, reason_code: str = "user_deleted") -> bool:
    """Erase all private material and retain only a content-free audit tombstone."""
    with connect() as conn:
        _ensure_tables(conn)
        conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT owner_user_id FROM routines WHERE routine_id=?", (routine_id,),
            ).fetchone()
            if row is None:
                conn.rollback()
                return False
            owner_hash = hashlib.sha256(str(row["owner_user_id"]).encode("utf-8")).hexdigest()
            run_ids = [item[0] for item in conn.execute(
                "SELECT run_id FROM routine_runs WHERE routine_id=?", (routine_id,),
            ).fetchall()]
            for run_id in run_ids:
                conn.execute("DELETE FROM routine_deliveries WHERE run_id=?", (run_id,))
                conn.execute("DELETE FROM routine_tool_effects WHERE run_id=?", (run_id,))
                conn.execute("DELETE FROM routine_run_events WHERE run_id=?", (run_id,))
                conn.execute("DELETE FROM routine_run_activations WHERE run_id=?", (run_id,))
            conn.execute("DELETE FROM routine_runs WHERE routine_id=?", (routine_id,))
            conn.execute("DELETE FROM routine_versions WHERE routine_id=?", (routine_id,))
            # Keep the content-free cutover marker when private Routine data is
            # erased, otherwise its legacy chat would reappear in navigation.
            conn.execute(
                "UPDATE routine_legacy_links SET routine_id=NULL WHERE routine_id=?",
                (routine_id,),
            )
            conn.execute("DELETE FROM routine_inbox_preferences WHERE routine_id=?", (routine_id,))
            conn.execute("DELETE FROM routines WHERE routine_id=?", (routine_id,))
            conn.execute(
                "INSERT OR IGNORE INTO routine_tombstones "
                "(routine_id,owner_user_id_hash,deleted_at,reason_code) VALUES (?,?,?,?)",
                (routine_id, owner_hash, _now(), reason_code),
            )
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise


def read_run_events(run_id: str, *, decrypt_for: str | None = None) -> list[dict[str, Any]]:
    with connect() as conn:
        _ensure_tables(conn)
        run = conn.execute("SELECT owner_user_id FROM routine_runs WHERE run_id=?", (run_id,)).fetchone()
        if run is None:
            raise KeyError(run_id)
        rows = conn.execute(
            "SELECT * FROM routine_run_events WHERE run_id=? ORDER BY seq", (run_id,),
        ).fetchall()
    events = [dict(row) for row in rows]
    if decrypt_for is not None:
        for event in events:
            event["payload"] = _open_json(decrypt_for, event.pop("payload_enc"))
    return events


def claim_run(
    run_id: str, *, holder: str, now: datetime | None = None, lease_seconds: int = 90,
) -> dict[str, Any] | None:
    holder = str(holder or "").strip()
    if not holder:
        raise ValueError("holder is required")
    with connect() as conn:
        _ensure_tables(conn)
        row = conn.execute("SELECT * FROM routine_runs WHERE run_id=?", (run_id,)).fetchone()
        if row is None:
            raise KeyError(run_id)
        if row["status"] == "running" and row["lease_holder"] == holder:
            return dict(row)
        if row["status"] != "queued" or row["lease_holder"]:
            return None
        claimed_at = now or datetime.now(UTC)
        now_text = claimed_at.isoformat()
        expires_at = (claimed_at + timedelta(seconds=lease_seconds)).isoformat()
        changed = conn.execute(
            "UPDATE routine_runs SET status='running',lease_holder=?,lease_generation=lease_generation+1,"
            "lease_expires_at=?,started_at=COALESCE(started_at,?),updated_at=? "
            "WHERE run_id=? AND status='queued' "
            "AND lease_holder IS NULL",
            (holder, expires_at, now_text, now_text, run_id),
        )
        if changed.rowcount != 1:
            return None
        return dict(conn.execute("SELECT * FROM routine_runs WHERE run_id=?", (run_id,)).fetchone())


def renew_run_lease(
    run_id: str, *, holder: str, expected_generation: int,
    now: datetime | None = None, lease_seconds: int = 90,
) -> dict[str, Any]:
    current = now or datetime.now(UTC)
    with connect() as conn:
        _ensure_tables(conn)
        changed = conn.execute(
            "UPDATE routine_runs SET lease_expires_at=?,updated_at=? WHERE run_id=? "
            "AND status='running' AND lease_holder=? AND lease_generation=?",
            ((current + timedelta(seconds=lease_seconds)).isoformat(), current.isoformat(),
             run_id, holder, expected_generation),
        )
        if changed.rowcount != 1:
            raise ValueError("stale routine lease")
        return dict(conn.execute("SELECT * FROM routine_runs WHERE run_id=?", (run_id,)).fetchone())


def release_run_claim(
    run_id: str, *, holder: str, expected_generation: int,
) -> dict[str, Any]:
    """Return an unstarted dispatch to the queue without changing occurrence identity."""
    with connect() as conn:
        _ensure_tables(conn)
        changed = conn.execute(
            "UPDATE routine_runs SET status='queued',lease_holder=NULL,"
            "lease_expires_at=NULL,updated_at=? WHERE run_id=? AND status='running' "
            "AND lease_holder=? AND lease_generation=?",
            (_now(), run_id, holder, expected_generation),
        )
        if changed.rowcount != 1:
            raise ValueError("stale routine lease")
        return dict(conn.execute(
            "SELECT * FROM routine_runs WHERE run_id=?", (run_id,),
        ).fetchone())


def reclaim_run(
    run_id: str, *, expected_generation: int, holder: str,
    now: datetime | None = None, lease_seconds: int = 90,
) -> dict[str, Any]:
    current = now or datetime.now(UTC)
    with connect() as conn:
        _ensure_tables(conn)
        changed = conn.execute(
            "UPDATE routine_runs SET lease_holder=?,lease_generation=lease_generation+1,"
            "lease_expires_at=?,updated_at=? WHERE run_id=? AND status='running' "
            "AND lease_generation=?",
            (holder, (current + timedelta(seconds=lease_seconds)).isoformat(), current.isoformat(),
             run_id, expected_generation),
        )
        if changed.rowcount != 1:
            raise ValueError("stale routine lease")
        return dict(conn.execute("SELECT * FROM routine_runs WHERE run_id=?", (run_id,)).fetchone())


def assert_current_run_lease(
    run_id: str, *, expected_generation: int, holder: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    with connect() as conn:
        _ensure_tables(conn)
        row = conn.execute("SELECT * FROM routine_runs WHERE run_id=?", (run_id,)).fetchone()
    current = now or datetime.now(UTC)
    if (
        row is None
        or row["status"] != "running"
        or int(row["lease_generation"]) != int(expected_generation)
        or (holder is not None and row["lease_holder"] != holder)
        or not row["lease_expires_at"]
        or str(row["lease_expires_at"]) <= current.isoformat()
    ):
        raise ValueError("stale routine lease")
    return dict(row)


def list_active_runs(*, owner_user_id: str, limit: int = 20) -> list[dict[str, Any]]:
    """Kørsler der er i gang LIGE NU for én ejer — på tværs af alle rutiner.

    ``list_runs`` er pr. rutine, så en sideblok der skal vise «hvad kører nu»
    ville kræve ét kald pr. rutine (målt 15/11-2026: 10 synlige rutiner = 10
    kald). Her er det ét opslag. Navnet dekrypteres for ejeren, fordi blokken
    skal vise menneskets eget ord for rutinen — ikke et id.
    """
    owner = str(owner_user_id or "").strip()
    if not owner:
        return []
    with connect() as conn:
        _ensure_tables(conn)
        rows = conn.execute(
            "SELECT rr.run_id, rr.routine_id, rr.status, rr.created_at, rr.updated_at, "
            "rr.lease_expires_at, r.name_enc, r.access_scope "
            "FROM routine_runs rr JOIN routines r ON r.routine_id=rr.routine_id "
            "WHERE r.owner_user_id=? AND rr.status IN ('queued','running') "
            "ORDER BY rr.created_at DESC LIMIT ?",
            (owner, int(limit)),
        ).fetchall()
    result: list[dict[str, Any]] = []
    for row in rows:
        try:
            name = open_sealed(owner, bytes(row["name_enc"])).decode("utf-8")
        except Exception:  # et ulæseligt navn må ikke skjule at kørslen findes
            name = ""
        result.append({
            "run_id": row["run_id"],
            "routine_id": row["routine_id"],
            "name": name,
            "status": row["status"],
            "started_at": row["created_at"],
            "updated_at": row["updated_at"],
            "lease_expires_at": row["lease_expires_at"],
            "access_scope": row["access_scope"],
        })
    return result


def list_origin_sessions(origin: str, *, limit: int = 20) -> list[dict[str, Any]]:
    """De autonome sessioner for én oprindelse, nyeste først.

    En system-rutine som «System · heartbeat» har ingen ``routine_runs`` — dens
    arbejde ligger i ``auto-heartbeat-YYYYMMDD``. Uden dette opslag står dens
    Kørsler-fane tom, og så kan man ikke se hvad der faktisk skete.
    """
    o = str(origin or "").strip().lower()
    if not o:
        return []
    with connect() as conn:
        rows = conn.execute(
            "SELECT session_id, title, updated_at FROM chat_sessions "
            "WHERE session_id LIKE ? ORDER BY updated_at DESC LIMIT ?",
            (f"auto-{o}-%", int(limit)),
        ).fetchall()
    return [
        {
            "session_id": row["session_id"],
            "title": row["title"],
            "updated_at": row["updated_at"],
        }
        for row in rows
    ]


def next_queued_run(exclude: set[str] | None = None) -> dict[str, Any] | None:
    """Den aeldste koersel der ikke er sat til side i denne tick.

    Rettet 7/12-2026: ``route_next`` returnerer ``pending`` naar en koersel
    ikke kan routes endnu (ingen gyldig session, ukendt ejer, optaget
    samtale), men den roerer ikke raekkens status. Uden et filter gav
    ``ORDER BY created_at LIMIT 1`` den SAMME raekke ved hvert forsoeg, og
    alle andre koe-koersler ventede bag den — head-of-line blocking for alle
    brugere.

    ``exclude`` er bevidst IKKE en varig udsaettelse: raekken bliver staaende
    som ``queued`` og forsoeges igen ved naeste tick. En midlertidig
    blokering maa ikke fryse en rutine.
    """
    skip = sorted({str(x) for x in (exclude or set()) if x})
    with connect() as conn:
        _ensure_tables(conn)
        sql = "SELECT * FROM routine_runs WHERE status='queued'"
        params: list[Any] = []
        if skip:
            sql += f" AND run_id NOT IN ({','.join('?' * len(skip))})"
            params.extend(skip)
        # En konfigurationsventen løser ikke sig selv: bagest, ellers fylder
        # den hele tickets kandidatvindue og udsulter alle andre.
        # MÅLT 27/12-2026: ti evigt-pending kørsler (Michelle/Mikkel) fyldte
        # hele kandidatvinduet (_ROUTE_CANDIDATES_PER_TICK=10) ved hvert tick,
        # så de fem nyeste — bl.a. Bjørns tre — aldrig blev forsøgt. Rækkefølgen
        # er derfor «mindst nyligt forsøgt først», så vinduet roterer i stedet
        # for at stå fast på de samme ti.
        sql += (
            " ORDER BY EXISTS(SELECT 1 FROM routine_run_activations a"
            " WHERE a.run_id=routine_runs.run_id AND a.state='waiting_configuration'),"
            " COALESCE((SELECT a.last_checked_at FROM routine_run_activations a"
            " WHERE a.run_id=routine_runs.run_id), ''),"
            " created_at,run_id LIMIT 1"
        )
        row = conn.execute(sql, params).fetchone()
    return None if row is None else dict(row)


def record_tool_effect_started(
    *, run_id: str, call_id: str, tool_name: str, expected_generation: int,
    holder: str | None = None, now: datetime | None = None,
) -> dict[str, Any]:
    effect_id = _id("effect")
    current = now or datetime.now(UTC)
    with connect() as conn:
        _ensure_tables(conn)
        conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        try:
            run = conn.execute(
                "SELECT * FROM routine_runs WHERE run_id=?", (run_id,),
            ).fetchone()
            if (
                run is None
                or run["status"] != "running"
                or int(run["lease_generation"]) != int(expected_generation)
                or (holder is not None and run["lease_holder"] != holder)
                or not run["lease_expires_at"]
                or str(run["lease_expires_at"]) <= current.isoformat()
            ):
                raise ValueError("stale routine lease")
            conn.execute(
                "INSERT INTO routine_tool_effects "
                "(effect_id,run_id,call_id,tool_name_enc,lease_generation,status,started_at) "
                "VALUES (?,?,?,?,?,'dispatching',?)",
                (effect_id, run_id, call_id,
                 seal(str(run["owner_user_id"]), tool_name.encode("utf-8")),
                 expected_generation, current.isoformat()),
            )
            effect = conn.execute(
                "SELECT * FROM routine_tool_effects WHERE effect_id=?", (effect_id,),
            ).fetchone()
            conn.commit()
            return dict(effect)
        except Exception:
            conn.rollback()
            raise


def settle_tool_effect(
    *, run_id: str, call_id: str, expected_generation: int, succeeded: bool,
    holder: str | None = None, now: datetime | None = None,
) -> dict[str, Any]:
    current = now or datetime.now(UTC)
    with connect() as conn:
        _ensure_tables(conn)
        conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        try:
            run = conn.execute(
                "SELECT * FROM routine_runs WHERE run_id=?", (run_id,),
            ).fetchone()
            if (
                run is None
                or run["status"] != "running"
                or int(run["lease_generation"]) != int(expected_generation)
                or (holder is not None and run["lease_holder"] != holder)
                or not run["lease_expires_at"]
                or str(run["lease_expires_at"]) <= current.isoformat()
            ):
                raise ValueError("stale routine lease")
            changed = conn.execute(
                "UPDATE routine_tool_effects SET status=?,finished_at=? "
                "WHERE run_id=? AND call_id=? AND status='dispatching' "
                "AND lease_generation=?",
                ("succeeded" if succeeded else "failed", current.isoformat(),
                 run_id, call_id, expected_generation),
            )
            if changed.rowcount != 1:
                raise ValueError("stale routine lease")
            effect = conn.execute(
                "SELECT * FROM routine_tool_effects WHERE run_id=? AND call_id=?",
                (run_id, call_id),
            ).fetchone()
            conn.commit()
            return dict(effect)
        except Exception:
            conn.rollback()
            raise


def list_open_tool_effects(run_id: str) -> list[dict[str, Any]]:
    with connect() as conn:
        _ensure_tables(conn)
        rows = conn.execute(
            "SELECT effect_id,run_id,call_id,lease_generation,status,started_at,finished_at "
            "FROM routine_tool_effects WHERE run_id=? AND status='dispatching' ORDER BY started_at",
            (run_id,),
        ).fetchall()
    return [dict(row) for row in rows]


#: Visible-run statusser der betyder «den anden traad er faerdig». `interrupted`
#: og `cancelled` er lige saa terminale som `failed` — runnet fortsaetter ikke.
_VISIBLE_TERMINAL = ("completed", "failed", "cancelled", "interrupted")

#: Samme leasetid som `routine_dispatch` bruger. Den staar her fordi reconcileren
#: fornyer leasen, og en fornyelse med en ANDEN varighed ville goere leasens
#: levetid afhaengig af hvilken kode der sidst roerte raekken.
_SESSION_LEASE_SECONDS = 900


from core.runtime.db_routine_reconciliation import (
    _visible_run_status, _settle_from_visible, bind_session, bind_visible_run, reconcile_expired_runs,
)
from core.runtime.db_routine_inbox import (
    accept_inbox_run,
    bind_notify_inbox_item,
    find_inbox_post_by_visible_run_id_readonly,
    find_inbox_post_readonly,
    has_failed_delivery_readonly,
    has_run_event_readonly,
    read_routine_and_run_readonly,
    read_routine_readonly,
    read_run_by_visible_run_id_readonly,
    read_run_for_routine_readonly,
    read_run_readonly,
    record_fenced_tool_effect_started,
    run_exists_for_routine_readonly,
    settle_fenced_tool_effect,
    settle_inbox_run,
)


from core.runtime.db_routine_health import (
    update_execution_failure_count, get_execution_failure_count,
)


def append_run_event(
    *, run_id: str, kind: str, payload: Mapping[str, object], terminal: bool = False,
    event_id: str | None = None, expected_generation: int | None = None,
) -> dict[str, Any]:
    with connect() as conn:
        _ensure_tables(conn)
        run = conn.execute("SELECT * FROM routine_runs WHERE run_id=?", (run_id,)).fetchone()
        if run is None:
            raise KeyError(run_id)
        if expected_generation is not None and int(run["lease_generation"]) != int(expected_generation):
            raise ValueError("stale routine lease")
        if terminal:
            prior = conn.execute(
                "SELECT * FROM routine_run_events WHERE run_id=? AND terminal=1", (run_id,),
            ).fetchone()
            if prior is not None:
                return dict(prior)
        eid = event_id or _id("event")
        replay = conn.execute("SELECT * FROM routine_run_events WHERE event_id=?", (eid,)).fetchone()
        if replay is not None:
            return dict(replay)
        seq = int(conn.execute(
            "SELECT COALESCE(MAX(seq),0)+1 FROM routine_run_events WHERE run_id=?", (run_id,),
        ).fetchone()[0])
        conn.execute(
            "INSERT INTO routine_run_events (event_id,run_id,seq,kind,payload_enc,terminal,created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (eid, run_id, seq, kind, seal(str(run["owner_user_id"]), _json_bytes(payload)),
             int(terminal), _now()),
        )
        return dict(conn.execute("SELECT * FROM routine_run_events WHERE event_id=?", (eid,)).fetchone())


def transition_run(
    run_id: str, *, to_status: str, expected_generation: int | None = None,
    result: bytes | None = None, diagnostic_code: str = "",
) -> dict[str, Any]:
    RunStatus(to_status)
    terminal = to_status in {"succeeded", "failed", "cancelled", "skipped"}
    with connect() as conn:
        _ensure_tables(conn)
        row = conn.execute("SELECT * FROM routine_runs WHERE run_id=?", (run_id,)).fetchone()
        if row is None:
            raise KeyError(run_id)
        if expected_generation is not None and int(row["lease_generation"]) != int(expected_generation):
            raise ValueError("stale routine lease")
        result_enc = seal(str(row["owner_user_id"]), result) if result is not None else row["result_enc"]
        now = _now()
        conn.execute(
            "UPDATE routine_runs SET status=?,result_enc=?,diagnostic_code=?,updated_at=?,"
            "finished_at=? WHERE run_id=?",
            (to_status, result_enc, diagnostic_code, now, now if terminal else row["finished_at"], run_id),
        )
        updated = conn.execute("SELECT * FROM routine_runs WHERE run_id=?", (run_id,)).fetchone()
    if terminal:
        append_run_event(
            run_id=run_id, kind=to_status, payload={"diagnostic_code": diagnostic_code}, terminal=True,
            expected_generation=expected_generation,
        )
    return dict(updated)


def complete_run_success(
    run_id: str, *, expected_generation: int, result: bytes,
    delivery_channel: str | None, transcript=None,
) -> dict[str, Any]:
    """Atomically persist success, its terminal event, and private outbox row."""
    # Keyring's headless backend may itself use the pooled DB connection. Seal
    # before opening the transaction; validate the owner again under the lock.
    with connect() as conn:
        _ensure_tables(conn)
        initial = conn.execute(
            "SELECT owner_user_id, status, lease_generation, lease_expires_at FROM routine_runs WHERE run_id=?", (run_id,)
        ).fetchone()
    if (initial is None or initial["status"] != "running"
            or int(initial["lease_generation"]) != int(expected_generation)
            or not initial["lease_expires_at"] or str(initial["lease_expires_at"]) <= _now()):
        raise ValueError("stale routine lease")
    sealed_owner = str(initial["owner_user_id"])
    sealed_result = seal(sealed_owner, result)
    channel = str(delivery_channel or "").strip().lower()
    sealed_delivery = seal(sealed_owner, result) if channel and channel != "none" else None
    sealed_event = seal(sealed_owner, _json_bytes({"diagnostic_code": ""}))
    with connect() as conn:
        _ensure_tables(conn)
        conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT * FROM routine_runs WHERE run_id=?", (run_id,),
            ).fetchone()
            if (
                row is None
                or row["status"] != "running"
                or int(row["lease_generation"]) != int(expected_generation)
                or str(row["owner_user_id"]) != sealed_owner
                or not row["lease_expires_at"] or str(row["lease_expires_at"]) <= _now()
            ):
                raise ValueError("stale routine lease")
            owner = sealed_owner
            now = _now()
            if transcript is not None:
                conn.execute("SAVEPOINT routine_transcript")
                try:
                    transcript.write(conn)
                    conn.execute("RELEASE routine_transcript")
                except Exception as exc:
                    conn.execute("ROLLBACK TO routine_transcript")
                    conn.execute("RELEASE routine_transcript")
                    transcript.written = False
                    import logging
                    logging.getLogger(__name__).warning("routine transcript rejected: %s", type(exc).__name__)
            conn.execute(
                "UPDATE routine_runs SET status='succeeded',result_enc=?,diagnostic_code='',"
                "updated_at=?,finished_at=? WHERE run_id=?",
                (sealed_result, now, now, run_id),
            )
            if channel and channel != "none":
                conn.execute(
                    "INSERT INTO routine_deliveries "
                    "(delivery_id,run_id,owner_user_id,channel,status,payload_enc,created_at,updated_at) "
                    "VALUES (?,?,?,?,?,?,?,?)",
                    (_id("delivery"), run_id, owner, channel, "pending",
                     sealed_delivery, now, now),
                )
            seq = int(conn.execute(
                "SELECT COALESCE(MAX(seq),0)+1 FROM routine_run_events WHERE run_id=?",
                (run_id,),
            ).fetchone()[0])
            conn.execute(
                "INSERT INTO routine_run_events "
                "(event_id,run_id,seq,kind,payload_enc,terminal,created_at) "
                "VALUES (?,?,?,?,?,1,?)",
                (_id("event"), run_id, seq, "succeeded",
                 sealed_event, now),
            )
            updated = conn.execute(
                "SELECT * FROM routine_runs WHERE run_id=?", (run_id,),
            ).fetchone()
            conn.commit()
            return dict(updated)
        except Exception:
            conn.rollback()
            raise


from core.runtime.db_routine_delivery import (
    create_delivery, claim_delivery_for_run, claim_next_delivery, settle_delivery,
)


def count_runs(routine_id: str) -> int:
    with connect() as conn:
        _ensure_tables(conn)
        return int(conn.execute(
            "SELECT COUNT(*) FROM routine_runs WHERE routine_id=?", (routine_id,),
        ).fetchone()[0])


from core.runtime.db_routine_preferences import (
    set_inbox_preference, get_inbox_preference,
)
from core.runtime.db_routine_migration import (
    put_quarantine, get_legacy_routine_id, hidden_migrated_source_ids,
)


def run_exists_for_trigger(*, routine_id: str, idempotency_key: str) -> bool:
    with connect() as conn:
        _ensure_tables(conn)
        return conn.execute(
            "SELECT 1 FROM routine_runs WHERE routine_id=? AND idempotency_key=?",
            (routine_id, idempotency_key),
        ).fetchone() is not None
