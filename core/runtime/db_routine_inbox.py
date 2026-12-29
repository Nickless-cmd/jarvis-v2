"""Atomic inbox admission & settlement repository helpers for Routines.

All authority-bearing writer transactions run on a dedicated closing connection
(``db_core._make_connection(ClosingConnection)``) so nested pooled readers on
the same thread never roll back an open ``BEGIN IMMEDIATE`` reservation.
"""
from __future__ import annotations

import base64
import json
import logging
import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any, Callable, Mapping

logger = logging.getLogger(__name__)

# db_routines re-exports these functions. Import it only inside the functions
# that need it so either module can be the first import of a fresh process.
_TERMINAL_STATUSES = frozenset({"succeeded", "failed", "cancelled", "skipped"})
_SESSION_POLICY = "persisted_exact_home"


def _writer_connection():
    """Dedicated writer connection separate from the thread-local reader pool."""
    from core.runtime.db_core import ClosingConnection, _make_connection

    return _make_connection(ClosingConnection)


def _run_values(row: Mapping[str, Any], *, decrypt_for: str | None = None) -> dict[str, Any]:
    from core.runtime import db_routines as _facade

    result = dict(row)
    if decrypt_for is not None:
        result["execution_context"] = _facade._open_json(decrypt_for, row["execution_context_enc"])
        snapshot = _facade._open_json(decrypt_for, row["definition_snapshot_enc"])
        snapshot["instruction"] = base64.b64decode(snapshot.pop("instruction_b64"))
        result["definition_snapshot"] = snapshot
        if row.get("result_enc") is not None:
            result["result"] = _facade.open_sealed(decrypt_for, bytes(row["result_enc"]))
    for key in tuple(result):
        if key.endswith("_enc"):
            result.pop(key)
    return result


def _open_json_readonly(owner_user_id: str, blob: Any, *, key: bytes) -> Any:
    from core.services.routine_crypto import open_sealed_readonly

    return json.loads(open_sealed_readonly(owner_user_id, bytes(blob), key=key).decode("utf-8"))


def _routine_values_readonly(
    row: Mapping[str, Any],
    *,
    decrypt_for: str | None = None,
    conn: sqlite3.Connection | None = None,
    key: bytes | None = None,
) -> dict[str, Any]:
    result = dict(row)
    if decrypt_for is not None:
        from core.services.routine_crypto import _read_existing_owner_key, open_sealed_readonly

        active_key = key if key is not None else _read_existing_owner_key(decrypt_for, conn=conn)
        result.update(
            name=open_sealed_readonly(decrypt_for, bytes(row["name_enc"]), key=active_key).decode("utf-8"),
            instruction=open_sealed_readonly(decrypt_for, bytes(row["instruction_enc"]), key=active_key),
            workspace=_open_json_readonly(decrypt_for, row["workspace_enc"], key=active_key),
            trigger_config=_open_json_readonly(decrypt_for, row["trigger_config_enc"], key=active_key),
            permission_policy=_open_json_readonly(decrypt_for, row["permission_policy_enc"], key=active_key),
            delivery_policy=_open_json_readonly(decrypt_for, row["delivery_policy_enc"], key=active_key),
            inbox_policy=_open_json_readonly(decrypt_for, row["inbox_policy_enc"], key=active_key),
            retention_policy=_open_json_readonly(decrypt_for, row["retention_policy_enc"], key=active_key),
            failure_policy=_open_json_readonly(decrypt_for, row["failure_policy_enc"], key=active_key),
        )
    for col in tuple(result):
        if col.endswith("_enc"):
            result.pop(col)
    result["jarvis_restart_allowed"] = bool(result["jarvis_restart_allowed"])
    return result


def _run_values_readonly(
    row: Mapping[str, Any],
    *,
    decrypt_for: str | None = None,
    conn: sqlite3.Connection | None = None,
    key: bytes | None = None,
) -> dict[str, Any]:
    result = dict(row)
    if decrypt_for is not None:
        from core.services.routine_crypto import _read_existing_owner_key, open_sealed_readonly

        active_key = key if key is not None else _read_existing_owner_key(decrypt_for, conn=conn)
        result["execution_context"] = _open_json_readonly(decrypt_for, row["execution_context_enc"], key=active_key)
        snapshot = _open_json_readonly(decrypt_for, row["definition_snapshot_enc"], key=active_key)
        snapshot["instruction"] = base64.b64decode(snapshot.pop("instruction_b64"))
        result["definition_snapshot"] = snapshot
        if row.get("result_enc") is not None:
            result["result"] = open_sealed_readonly(decrypt_for, bytes(row["result_enc"]), key=active_key)
    for col in tuple(result):
        if col.endswith("_enc"):
            result.pop(col)
    return result


def _routine_fp(row: Mapping[str, Any]) -> tuple[Any, ...]:
    return (
        str(row["routine_id"]),
        str(row["owner_user_id"]),
        str(row["access_scope"]),
        str(row["status"]),
        int(row["version"]),
        str(row["capability_scope"]),
        bytes(row["workspace_enc"]),
        bytes(row["permission_policy_enc"]),
        bytes(row["delivery_policy_enc"]),
    )


def _run_fp(row: Mapping[str, Any]) -> tuple[Any, ...]:
    return (
        str(row["run_id"]),
        str(row["routine_id"]),
        str(row["owner_user_id"]),
        str(row["access_scope"]),
        int(row["routine_version"]),
        bytes(row["definition_snapshot_enc"]),
        bytes(row["execution_context_enc"]),
    )


def _read_raw_pair(routine_id: str, run_id: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    from core.runtime import db_routines as _facade

    try:
        with _facade.connect() as conn:
            r_row = conn.execute(
                "SELECT * FROM routines WHERE routine_id=?", (str(routine_id),),
            ).fetchone()
            run_row = conn.execute(
                "SELECT * FROM routine_runs WHERE run_id=?", (str(run_id),),
            ).fetchone()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return None, None
        raise
    return (
        None if r_row is None else dict(r_row),
        None if run_row is None else dict(run_row),
    )


def read_routine_readonly(
    routine_id: str, *, decrypt_for: str | None = None,
) -> dict[str, Any] | None:
    """Pure SELECT read of one routine; never runs DDL, creates keys, or writes."""
    from core.runtime import db_routines as _facade

    try:
        with _facade.connect() as conn:
            r_row = conn.execute(
                "SELECT * FROM routines WHERE routine_id=?", (str(routine_id),),
            ).fetchone()
            if r_row is None:
                return None
            return _routine_values_readonly(dict(r_row), decrypt_for=decrypt_for, conn=conn)
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return None
        raise


def read_run_readonly(run_id: str) -> dict[str, Any] | None:
    """Pure SELECT read of one routine_runs row; never runs DDL or writes."""
    from core.runtime import db_routines as _facade

    try:
        with _facade.connect() as conn:
            row = conn.execute(
                "SELECT * FROM routine_runs WHERE run_id=?", (str(run_id),),
            ).fetchone()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return None
        raise
    return None if row is None else _run_values(dict(row))


def read_run_for_routine_readonly(
    routine_id: str, run_id: str, owner_user_id: str,
) -> dict[str, Any] | None:
    """Pure SELECT read of one routine_runs row verified to belong to (routine_id, owner)."""
    from core.runtime import db_routines as _facade

    try:
        with _facade.connect() as conn:
            row = conn.execute(
                "SELECT * FROM routine_runs WHERE run_id=? AND routine_id=? AND owner_user_id=?",
                (str(run_id), str(routine_id), str(owner_user_id)),
            ).fetchone()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return None
        raise
    return None if row is None else _run_values(dict(row))


def run_exists_for_routine_readonly(routine_id: str, run_id: str, owner_user_id: str) -> bool:
    """Pure SELECT check that a durable run belongs to (routine_id, owner)."""
    return read_run_for_routine_readonly(routine_id, run_id, owner_user_id) is not None


def read_run_by_visible_run_id_readonly(visible_run_id: str) -> dict[str, Any] | None:
    """Pure SELECT lookup of a routine_runs row strictly by exact visible_run_id."""
    from core.runtime import db_routines as _facade

    vrun = str(visible_run_id or "").strip()
    if not vrun:
        return None
    try:
        with _facade.connect() as conn:
            row = conn.execute(
                "SELECT * FROM routine_runs WHERE visible_run_id=? LIMIT 1", (vrun,),
            ).fetchone()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return None
        raise
    return None if row is None else _run_values(dict(row))


def find_inbox_post_by_visible_run_id_readonly(visible_run_id: str) -> dict[str, Any] | None:
    """Pure SELECT lookup of an inbox_items row strictly by exact admitted_run_id."""
    from core.runtime import db_routines as _facade

    from core.runtime import db_inbox

    vrun = str(visible_run_id or "").strip()
    if not vrun:
        return None
    try:
        with _facade.connect() as conn:
            row = conn.execute(
                "SELECT * FROM inbox_items WHERE admitted_run_id=? LIMIT 1", (vrun,),
            ).fetchone()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return None
        raise
    return None if row is None else db_inbox._post_fra_raekke(row)


def has_failed_delivery_readonly(run_id: str) -> bool:
    """Pure SELECT check for a durable failed delivery on routine_deliveries."""
    from core.runtime import db_routines as _facade

    try:
        with _facade.connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM routine_deliveries WHERE run_id=? AND status='failed' LIMIT 1",
                (str(run_id),),
            ).fetchone()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return False
        raise
    return row is not None


def bind_notify_inbox_item(
    *,
    owner_user_id: str,
    kilde_id: str,
    authority: Any,
    payload_text: str,
) -> bool:
    """Atomically attach verified notify-only SourceAuthority to one routine_event row."""
    import hashlib
    from core.runtime import db_inbox
    from core.services.inbox_binding import authority_dict

    if authority is None or authority.wake_allowed is not False:
        return False
    binding_obj = authority_dict(authority)
    binding_json = json.dumps(binding_obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload_hash = hashlib.sha256(
        json.dumps([{"tekst": str(payload_text), "kind": "routine_event"}, binding_obj],
                   sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    with _writer_connection() as conn:
        db_inbox._ensure_skema(conn)
        conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        try:
            row = conn.execute(
                "SELECT id, binding_version, binding_json, session_id "
                "FROM inbox_items WHERE bruger_id=? AND kilde_id=?",
                (str(owner_user_id), str(kilde_id)),
            ).fetchone()
            if row is None:
                conn.rollback()
                return False
            if int(row["binding_version"] or 0) > 0:
                ok = (
                    str(row["binding_json"] or "") == binding_json
                    and str(row["session_id"] or "") == authority.scope.session_id
                )
                conn.rollback()
                return ok
            changed = conn.execute(
                "UPDATE inbox_items SET session_id=?,permission_session=?,tool_scope=?,"
                "binding_json=?,binding_version=1,payload_hash=?,admission_state='bound',"
                "admission_reason='notify_only' WHERE id=? AND binding_version=0",
                (authority.scope.session_id, authority.scope.session_id, authority.scope.domain,
                 binding_json, payload_hash, row["id"]),
            )
            if changed.rowcount != 1:
                conn.rollback()
                return False
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise


def record_fenced_tool_effect_started(
    *,
    run_id: str,
    routine_id: str,
    owner_user_id: str,
    session_id: str,
    visible_run_id: str,
    routine_version: int,
    call_id: str,
    tool_name: str,
    expected_generation: int,
    holder: str,
    claim_token: str,
    claim_epoch: int,
    binding_version: int,
    expected_binding: Mapping[str, Any],
    validate_live: Callable[[dict[str, Any], dict[str, Any]], bool],
    now: datetime | None = None,
) -> dict[str, Any]:
    """Atomically validate live routine/version/mandate/claim and insert 'dispatching' effect."""
    from core.runtime import db_routines as _facade

    if not all((run_id, routine_id, owner_user_id, session_id, visible_run_id, call_id, tool_name, holder, claim_token)):
        raise ValueError("invalid routine effect parameters")
    effect_id = _facade._id("effect")
    sealed_tool = _facade.seal(owner_user_id, tool_name.encode("utf-8"))
    now_str = (now or datetime.now(UTC)).isoformat()
    with _writer_connection() as conn:
        _facade._ensure_tables(conn)
        conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        try:
            r_row = conn.execute(
                "SELECT * FROM routines WHERE routine_id=?", (routine_id,),
            ).fetchone()
            run_row = conn.execute(
                "SELECT * FROM routine_runs WHERE run_id=?", (run_id,),
            ).fetchone()
            if r_row is None or run_row is None:
                raise ValueError("routine_missing")
            r_cur, run_cur = dict(r_row), dict(run_row)
            if (
                str(r_cur.get("status") or "") != "active"
                or str(r_cur.get("owner_user_id") or "") != owner_user_id
                or int(r_cur.get("version") or 0) != int(routine_version)
            ):
                raise ValueError("routine_inactive_or_changed")
            if (
                str(run_cur.get("status") or "") != "running"
                or str(run_cur.get("routine_id") or "") != routine_id
                or str(run_cur.get("owner_user_id") or "") != owner_user_id
                or int(run_cur.get("routine_version") or 0) != int(routine_version)
                or str(run_cur.get("lease_holder") or "") != holder
                or int(run_cur.get("lease_generation") or 0) != int(expected_generation)
                or str(run_cur.get("visible_run_id") or "") != visible_run_id
                or str(run_cur.get("session_id") or "") != session_id
                or not run_cur.get("lease_expires_at")
                or str(run_cur["lease_expires_at"]) <= now_str
            ):
                raise ValueError("stale routine lease")
            if _verify_canonical_inbox_row(
                conn, owner_user_id=owner_user_id, routine_id=routine_id, run_id=run_id,
                session_id=session_id, visible_run_id=visible_run_id, claim_token=claim_token,
                claim_epoch=claim_epoch, binding_version=binding_version,
                expected_binding=expected_binding, allowed_states=frozenset({"accepted"}),
                require_open=True, require_accepted_ack=True,
            ) is None:
                raise ValueError("inbox_claim_invalid")
            if not validate_live(r_cur, run_cur):
                raise ValueError("routine_authority_revoked")
            try:
                conn.execute(
                    "INSERT INTO routine_tool_effects "
                    "(effect_id,run_id,call_id,tool_name_enc,lease_generation,status,started_at) "
                    "VALUES (?,?,?,?,?,'dispatching',?)",
                    (effect_id, run_id, call_id, sealed_tool, int(expected_generation), now_str),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("duplicate routine tool effect") from exc
            effect = conn.execute(
                "SELECT * FROM routine_tool_effects WHERE effect_id=?", (effect_id,),
            ).fetchone()
            conn.commit()
            return dict(effect)
        except Exception:
            conn.rollback()
            raise


def read_fenced_camera_times(
    *, run_id: str, owner: str, generation: int, visible_run_id: str,
) -> list[tuple[str, str]]:
    """Read only successful camera receipts belonging to this live routine lease."""
    from core.runtime import db_routines as _facade

    from core.services.routine_crypto import _read_existing_owner_key

    with _facade.connect() as conn:
        rows = conn.execute(
            "SELECT e.event_id,e.payload_enc FROM routine_tool_effects t "
            "JOIN routine_runs r ON r.run_id=t.run_id "
            "JOIN routine_run_events e ON e.run_id=t.run_id AND e.event_id='receipt_'||t.effect_id "
            "WHERE r.run_id=? AND r.owner_user_id=? AND r.visible_run_id=? AND r.status='running' "
            "AND t.lease_generation=r.lease_generation AND t.lease_generation=? "
            "AND t.status='succeeded' AND e.kind='effect_receipt'",
            (run_id, owner, visible_run_id, generation),
        ).fetchall()
        if not rows:
            return []
        key = _read_existing_owner_key(owner, conn=conn)
    times = []
    for row in rows:
        payload = _open_json_readonly(owner, row["payload_enc"], key=key)
        if payload.get("tool") == "look_around":
            times.append((row["event_id"], payload["captured_at"]))
    return times


def settle_fenced_tool_effect(
    *,
    run_id: str,
    call_id: str,
    expected_generation: int,
    holder: str,
    visible_run_id: str,
    succeeded: bool,
    capture: tuple[str, str] | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Atomically settle a dispatching tool effect on a dedicated writer connection."""
    from core.runtime import db_routines as _facade

    now_str = (now or datetime.now(UTC)).isoformat()
    # Seal before acquiring the writer. Never store the frame, prompt or description.
    receipt = None
    if capture and succeeded:
        owner, captured_at = capture
        receipt = _facade.seal(owner, _facade._json_bytes({
            "tool": "look_around", "captured_at": captured_at,
        }))
    with _writer_connection() as conn:
        _facade._ensure_tables(conn)
        conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        try:
            run_row = conn.execute(
                "SELECT * FROM routine_runs WHERE run_id=?", (run_id,),
            ).fetchone()
            if (
                run_row is None
                or str(run_row["status"]) != "running"
                or int(run_row["lease_generation"]) != int(expected_generation)
                or str(run_row["lease_holder"] or "") != holder
                or str(run_row["visible_run_id"] or "") != visible_run_id
                or not run_row["lease_expires_at"]
                or str(run_row["lease_expires_at"]) <= now_str
            ):
                raise ValueError("stale routine lease")
            changed = conn.execute(
                "UPDATE routine_tool_effects SET status=?,finished_at=? "
                "WHERE run_id=? AND call_id=? AND status='dispatching' AND lease_generation=?",
                ("succeeded" if succeeded else "failed", now_str, run_id, call_id, int(expected_generation)),
            )
            if changed.rowcount != 1:
                raise ValueError("stale routine lease")
            effect = conn.execute(
                "SELECT * FROM routine_tool_effects WHERE run_id=? AND call_id=?",
                (run_id, call_id),
            ).fetchone()
            if receipt is not None:
                if run_row["owner_user_id"] != owner or not effect["started_at"] <= captured_at <= now_str:
                    raise ValueError("invalid routine capture")
                conn.execute(
                    "INSERT INTO routine_run_events "
                    "(event_id,run_id,seq,kind,payload_enc,terminal,created_at) "
                    "SELECT ?,?,COALESCE(MAX(seq),0)+1,'effect_receipt',?,0,? "
                    "FROM routine_run_events WHERE run_id=?",
                    ("receipt_" + effect["effect_id"], run_id, receipt, now_str, run_id),
                )
            conn.commit()
            return dict(effect)
        except Exception:
            conn.rollback()
            raise


def read_routine_and_run_readonly(
    routine_id: str, run_id: str, *, decrypt_for: str | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Pure SELECT read for resolvers; never runs DDL, creates keys, or writes."""
    from core.runtime import db_routines as _facade

    with _facade.connect() as conn:
        try:
            r_row = conn.execute(
                "SELECT * FROM routines WHERE routine_id=?", (str(routine_id),),
            ).fetchone()
        except sqlite3.OperationalError as exc:
            if "no such table" in str(exc).lower():
                r_row = None
            else:
                raise
        try:
            run_row = conn.execute(
                "SELECT * FROM routine_runs WHERE run_id=?", (str(run_id),),
            ).fetchone()
        except sqlite3.OperationalError as exc:
            if "no such table" in str(exc).lower():
                run_row = None
            else:
                raise
        r_raw = None if r_row is None else dict(r_row)
        run_raw = None if run_row is None else dict(run_row)
        if decrypt_for is None or (r_raw is None and run_raw is None):
            return (
                None if r_raw is None else _routine_values_readonly(r_raw),
                None if run_raw is None else _run_values_readonly(run_raw),
            )
        from core.services.routine_crypto import _read_existing_owner_key

        active_key = _read_existing_owner_key(decrypt_for, conn=conn)
        return (
            None if r_raw is None else _routine_values_readonly(r_raw, decrypt_for=decrypt_for, key=active_key),
            None if run_raw is None else _run_values_readonly(run_raw, decrypt_for=decrypt_for, key=active_key),
        )


def has_run_event_readonly(run_id: str, event_id: str) -> bool:
    """Pure SELECT existence check on routine_run_events."""
    from core.runtime import db_routines as _facade

    try:
        with _facade.connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM routine_run_events WHERE run_id=? AND event_id=?",
                (str(run_id), str(event_id)),
            ).fetchone()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return False
        raise
    return row is not None


def find_inbox_post_readonly(owner_user_id: str, kilde_id: str) -> dict[str, Any] | None:
    """Pure SELECT lookup on inbox_items without schema DDL or writer locks."""
    from core.runtime import db_routines as _facade

    from core.runtime import db_inbox

    try:
        with _facade.connect() as conn:
            row = conn.execute(
                "SELECT * FROM inbox_items WHERE bruger_id=? AND kilde_id=?",
                (str(owner_user_id), str(kilde_id)),
            ).fetchone()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return None
        raise
    return None if row is None else db_inbox._post_fra_raekke(row)


def _verify_canonical_inbox_row(
    conn: sqlite3.Connection,
    *,
    owner_user_id: str,
    routine_id: str,
    run_id: str,
    session_id: str,
    visible_run_id: str,
    claim_token: str,
    claim_epoch: int,
    binding_version: int,
    expected_binding: Mapping[str, Any],
    allowed_states: frozenset[str],
    require_open: bool = False,
    require_accepted_ack: bool = False,
    expected_grund: str | None = None,
) -> dict[str, Any] | None:
    """Verify the current canonical inbox_items row under the active writer TX."""
    from core.runtime.db_inbox_admission import occurrence_key

    kid = occurrence_key(owner_user_id, "routine", routine_id, run_id)
    try:
        row = conn.execute(
            "SELECT * FROM inbox_items WHERE bruger_id=? AND kilde_id=?",
            (owner_user_id, kid),
        ).fetchone()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return None
        raise
    if row is None:
        return None
    item = dict(row)
    if (
        str(item.get("admission_state") or "") not in allowed_states
        or str(item.get("claim_token") or "") != claim_token
        or int(item.get("claim_epoch") or 0) != int(claim_epoch)
        or int(item.get("binding_version") or 0) != int(binding_version)
        or str(item.get("admitted_run_id") or "") != visible_run_id
        or str(item.get("session_id") or "") != session_id
    ):
        return None
    if require_open and str(item.get("status") or "") != "aaben":
        return None
    if require_accepted_ack and int(item.get("source_accepted_ack") or 0) != 1:
        return None
    if expected_grund is not None:
        if str(item.get("afgjort_grund") or "").strip().lower() != expected_grund:
            return None
    try:
        stored_binding = json.loads(str(item.get("binding_json") or "{}"))
    except ValueError:  # self-safe: ulæselig lagret binding → None, aldrig et gæt
        return None
    if stored_binding != dict(expected_binding):
        return None
    return item


def _write_accept_activation(conn: sqlite3.Connection, run_id: str, now_str: str) -> None:
    conn.execute(
        "INSERT INTO routine_run_activations (run_id,state,reason_code,"
        "execution_context,session_policy,since,last_checked_at,next_check_at) "
        "VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(run_id) DO UPDATE SET "
        "since=CASE WHEN state=excluded.state AND reason_code=excluded.reason_code "
        "THEN since ELSE excluded.since END,"
        "state=excluded.state,reason_code=excluded.reason_code,"
        "execution_context=excluded.execution_context,"
        "session_policy=excluded.session_policy,"
        "last_checked_at=excluded.last_checked_at,"
        "next_check_at=excluded.next_check_at",
        (run_id, "activation_claimed", "", "in_session", _SESSION_POLICY, now_str, now_str, ""),
    )


def accept_inbox_run(
    run_id: str,
    *,
    routine_id: str,
    owner_user_id: str,
    session_id: str,
    visible_run_id: str,
    holder: str,
    claim_token: str,
    claim_epoch: int,
    binding_version: int,
    expected_binding: Mapping[str, Any],
    receipt_event_id: str,
    receipt_payload: Mapping[str, object],
    validate_snapshot: Callable[[dict[str, Any], dict[str, Any]], bool],
    validate_live: Callable[[dict[str, Any], dict[str, Any]], bool],
    lease_seconds: int = 900,
    now: datetime | None = None,
) -> bool:
    """Atomically verify canonical inbox accepting state + bind lease/session/visible/event/activation."""
    from core.runtime import db_routines as _facade

    if not all((run_id, routine_id, owner_user_id, session_id, visible_run_id, holder, claim_token, receipt_event_id)):
        return False
    r_raw, run_raw = _read_raw_pair(routine_id, run_id)
    if r_raw is None or run_raw is None:
        return False
    if str(r_raw["owner_user_id"]) != owner_user_id or str(run_raw["owner_user_id"]) != owner_user_id:
        return False
    try:
        r_dec = _facade._routine_values(r_raw, decrypt_for=owner_user_id)
        run_dec = _run_values(run_raw, decrypt_for=owner_user_id)
    except Exception:  # self-safe: snapshot kan ikke dekrypteres/læses → ugyldigt (False), fail-closed
        return False
    if not validate_snapshot(r_dec, run_dec):
        return False
    r_fp, run_fp = _routine_fp(r_raw), _run_fp(run_raw)
    is_queued = str(run_raw["status"]) == "queued"
    next_gen = int(run_raw["lease_generation"]) + (1 if is_queued else 0)
    sealed_event = _facade.seal(
        owner_user_id,
        _facade._json_bytes({**dict(receipt_payload), "lease_generation": next_gen}),
    )
    moment = now or datetime.now(UTC)
    now_str = moment.isoformat()
    expires_str = (moment + timedelta(seconds=max(1, int(lease_seconds)))).isoformat()
    with _writer_connection() as conn:
        _facade._ensure_tables(conn)
        conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        try:
            r_row = conn.execute(
                "SELECT * FROM routines WHERE routine_id=?", (routine_id,),
            ).fetchone()
            run_row = conn.execute(
                "SELECT * FROM routine_runs WHERE run_id=?", (run_id,),
            ).fetchone()
            if r_row is None or run_row is None:
                conn.rollback()
                return False
            r_cur, run_cur = dict(r_row), dict(run_row)
            if _routine_fp(r_cur) != r_fp or _run_fp(run_cur) != run_fp:
                conn.rollback()
                return False
            if not validate_live(r_cur, run_cur):
                conn.rollback()
                return False
            status = str(run_cur["status"] or "")
            if status == "running":
                if _verify_canonical_inbox_row(
                    conn, owner_user_id=owner_user_id, routine_id=routine_id, run_id=run_id,
                    session_id=session_id, visible_run_id=visible_run_id, claim_token=claim_token,
                    claim_epoch=claim_epoch, binding_version=binding_version,
                    expected_binding=expected_binding,
                    allowed_states=frozenset({"accepting", "accepted", "terminal"}),
                ) is None:
                    conn.rollback()
                    return False
                has_ev = conn.execute(
                    "SELECT 1 FROM routine_run_events WHERE run_id=? AND event_id=?",
                    (run_id, receipt_event_id),
                ).fetchone() is not None
                act = conn.execute(
                    "SELECT state, execution_context, session_policy "
                    "FROM routine_run_activations WHERE run_id=?",
                    (run_id,),
                ).fetchone()
                complete = (
                    str(run_cur.get("lease_holder") or "") == holder
                    and str(run_cur.get("session_id") or "") == session_id
                    and str(run_cur.get("visible_run_id") or "") == visible_run_id
                    and has_ev
                    and act is not None
                    and str(act["state"] or "") == "activation_claimed"
                    and str(act["execution_context"] or "") == "in_session"
                    and str(act["session_policy"] or "") == _SESSION_POLICY
                )
                conn.rollback()
                return bool(complete)
            if _verify_canonical_inbox_row(
                conn, owner_user_id=owner_user_id, routine_id=routine_id, run_id=run_id,
                session_id=session_id, visible_run_id=visible_run_id, claim_token=claim_token,
                claim_epoch=claim_epoch, binding_version=binding_version,
                expected_binding=expected_binding,
                allowed_states=frozenset({"accepting"}), require_open=True,
            ) is None:
                conn.rollback()
                return False
            if (
                status != "queued"
                or not is_queued
                or run_cur.get("lease_holder")
                or str(run_cur.get("visible_run_id") or "").strip()
                or (str(run_cur.get("session_id") or "").strip() not in {"", session_id})
                or int(run_cur["lease_generation"]) + 1 != next_gen
            ):
                conn.rollback()
                return False
            changed = conn.execute(
                "UPDATE routine_runs SET status='running',lease_holder=?,lease_generation=?,"
                "lease_expires_at=?,session_id=?,visible_run_id=?,"
                "started_at=COALESCE(started_at,?),updated_at=? "
                "WHERE run_id=? AND status='queued' AND lease_holder IS NULL AND lease_generation=?",
                (holder, next_gen, expires_str, session_id, visible_run_id,
                 now_str, now_str, run_id, next_gen - 1),
            )
            if changed.rowcount != 1:
                conn.rollback()
                return False
            seq = int(conn.execute(
                "SELECT COALESCE(MAX(seq),0)+1 FROM routine_run_events WHERE run_id=?",
                (run_id,),
            ).fetchone()[0])
            conn.execute(
                "INSERT INTO routine_run_events "
                "(event_id,run_id,seq,kind,payload_enc,terminal,created_at) "
                "VALUES (?,?,?,?,?,0,?)",
                (receipt_event_id, run_id, seq, "inbox_accepted", sealed_event, now_str),
            )
            _write_accept_activation(conn, run_id, now_str)
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise


def settle_inbox_run(
    run_id: str,
    *,
    routine_id: str,
    owner_user_id: str,
    session_id: str,
    visible_run_id: str,
    holder: str,
    claim_token: str,
    claim_epoch: int,
    binding_version: int,
    expected_binding: Mapping[str, Any],
    expected_grund: str,
    outcome: str,
    diagnostic_code: str,
    booking_revision: int,
    receipt_event_id: str,
    delivery_id: str,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Atomically settle an inbox-admitted routine run fenced by canonical inbox_items.

    Rejects expiry-blind late worker acks unless exact durable visible_runs
    terminal evidence matches. Updates consecutive_failures/auto-pause only on
    the initial running -> terminal transition so replays never clobber newer counts.
    """
    from core.runtime import db_routines as _facade

    denied = {"ok": False, "status": "", "auto_paused": False, "replayed": False}
    if outcome not in {"succeeded", "failed", "cancelled"} or expected_grund not in {"completed", "failed", "cancelled"}:
        return denied
    r_raw, run_raw = _read_raw_pair(routine_id, run_id)
    if r_raw is None or run_raw is None:
        return denied
    if (
        str(run_raw["routine_id"]) != routine_id
        or str(run_raw["owner_user_id"]) != owner_user_id
        or str(run_raw.get("lease_holder") or "") != holder
        or str(run_raw.get("visible_run_id") or "") != visible_run_id
        or str(run_raw.get("session_id") or "") != session_id
    ):
        return denied
    try:
        r_dec = _facade._routine_values(r_raw, decrypt_for=owner_user_id)
        run_dec = _run_values(run_raw, decrypt_for=owner_user_id)
    except Exception:  # self-safe: snapshot kan ikke dekrypteres/læses → afvist (denied), fail-closed
        return denied
    generation = int(run_raw["lease_generation"])
    delivery_policy = dict((run_dec.get("definition_snapshot") or {}).get("delivery_policy") or {})
    channel = str(delivery_policy.get("channel") or "desk").strip().lower()
    threshold = max(1, int(dict(r_dec.get("failure_policy") or {}).get("consecutive_failures", 3)))
    evidence = _facade._json_bytes({
        "session_id": session_id,
        "visible_run_id": visible_run_id,
        "outcome": expected_grund,
        "booking_revision": int(booking_revision),
        "lease_generation": generation,
    })
    sealed_result = _facade.seal(owner_user_id, evidence)
    sealed_delivery = (
        _facade.seal(owner_user_id, evidence)
        if outcome == "succeeded" and channel and channel != "none"
        else None
    )
    sealed_event_normal = _facade.seal(
        owner_user_id,
        _facade._json_bytes({
            "diagnostic_code": "" if outcome == "succeeded" else diagnostic_code,
            "visible_run_id": visible_run_id,
            "auto_paused": False,
        }),
    )
    sealed_event_paused = (
        _facade.seal(
            owner_user_id,
            _facade._json_bytes({
                "diagnostic_code": diagnostic_code,
                "visible_run_id": visible_run_id,
                "auto_paused": True,
            }),
        )
        if outcome == "failed"
        else sealed_event_normal
    )
    now_str = (now or datetime.now(UTC)).isoformat()
    replay_payload_enc: bytes | None = None
    result = denied
    with _writer_connection() as conn:
        _facade._ensure_tables(conn)
        conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        try:
            if _verify_canonical_inbox_row(
                conn, owner_user_id=owner_user_id, routine_id=routine_id, run_id=run_id,
                session_id=session_id, visible_run_id=visible_run_id, claim_token=claim_token,
                claim_epoch=claim_epoch, binding_version=binding_version,
                expected_binding=expected_binding, allowed_states=frozenset({"terminal"}),
                require_accepted_ack=True, expected_grund=expected_grund,
            ) is None:
                conn.rollback()
                return denied
            r_row = conn.execute(
                "SELECT * FROM routines WHERE routine_id=?", (routine_id,),
            ).fetchone()
            run_row = conn.execute(
                "SELECT * FROM routine_runs WHERE run_id=?", (run_id,),
            ).fetchone()
            if r_row is None or run_row is None:
                conn.rollback()
                return denied
            if (
                str(run_row["routine_id"]) != routine_id
                or str(run_row["owner_user_id"]) != owner_user_id
                or str(run_row["lease_holder"] or "") != holder
                or str(run_row["visible_run_id"] or "") != visible_run_id
                or str(run_row["session_id"] or "") != session_id
            ):
                conn.rollback()
                return denied
            cur_status = str(run_row["status"] or "")
            if cur_status in _TERMINAL_STATUSES:
                if cur_status != outcome and cur_status != "cancelled":
                    conn.rollback()
                    return denied
                ev = conn.execute(
                    "SELECT event_id, payload_enc FROM routine_run_events "
                    "WHERE run_id=? AND terminal=1",
                    (run_id,),
                ).fetchone()
                if ev is None or (cur_status == outcome and str(ev["event_id"]) != receipt_event_id):
                    conn.rollback()
                    return denied
                conn.execute("DELETE FROM routine_run_activations WHERE run_id=?", (run_id,))
                conn.commit()
                replay_payload_enc = bytes(ev["payload_enc"])
                result = {"ok": True, "status": cur_status, "auto_paused": False, "replayed": True}
            elif cur_status != "running" or int(run_row["lease_generation"]) != generation:
                conn.rollback()
                return denied
            else:
                from core.runtime.db_routine_park import park_uncertain_effects
                if park_uncertain_effects(conn, run_id, now=now_str):
                    conn.commit()
                    return {**denied, "parked": True, "reason": "tool_outcome_unknown"}
                lease_expired = (
                    not run_row["lease_expires_at"]
                    or str(run_row["lease_expires_at"]) <= now_str
                )
                if lease_expired:
                    durable_visible = str(_facade._visible_run_status(visible_run_id) or "").strip().lower()
                    if durable_visible != expected_grund:
                        conn.rollback()
                        return denied
                auto_paused = False
                event_blob = sealed_event_normal
                diag = "" if outcome == "succeeded" else ("cancelled" if outcome == "cancelled" else diagnostic_code)
                changed = conn.execute(
                    "UPDATE routine_runs SET status=?,result_enc=?,diagnostic_code=?,"
                    "updated_at=?,finished_at=? WHERE run_id=? AND status='running' "
                    "AND lease_holder=? AND lease_generation=?",
                    (outcome, sealed_result, diag, now_str, now_str, run_id, holder, generation),
                )
                if changed.rowcount != 1:
                    conn.rollback()
                    return denied
                if outcome == "succeeded":
                    if sealed_delivery is not None:
                        conn.execute(
                            "INSERT OR IGNORE INTO routine_deliveries "
                            "(delivery_id,run_id,owner_user_id,channel,status,payload_enc,created_at,updated_at) "
                            "VALUES (?,?,?,?,?,?,?,?)",
                            (delivery_id, run_id, owner_user_id, channel, "pending",
                             sealed_delivery, now_str, now_str),
                        )
                    conn.execute(
                        "UPDATE routines SET consecutive_failures=0,updated_at=? WHERE routine_id=?",
                        (now_str, routine_id),
                    )
                elif outcome == "failed":
                    new_count = int(r_row["consecutive_failures"]) + 1
                    auto_paused = new_count >= threshold and str(r_row["status"] or "") == "active"
                    if auto_paused:
                        conn.execute(
                            "UPDATE routines SET consecutive_failures=?,status='paused',updated_at=? "
                            "WHERE routine_id=?",
                            (new_count, now_str, routine_id),
                        )
                        event_blob = sealed_event_paused
                    else:
                        conn.execute(
                            "UPDATE routines SET consecutive_failures=?,updated_at=? WHERE routine_id=?",
                            (new_count, now_str, routine_id),
                        )
                seq = int(conn.execute(
                    "SELECT COALESCE(MAX(seq),0)+1 FROM routine_run_events WHERE run_id=?",
                    (run_id,),
                ).fetchone()[0])
                conn.execute(
                    "INSERT INTO routine_run_events "
                    "(event_id,run_id,seq,kind,payload_enc,terminal,created_at) "
                    "VALUES (?,?,?,?,?,1,?)",
                    (receipt_event_id, run_id, seq, outcome, event_blob, now_str),
                )
                conn.execute("DELETE FROM routine_run_activations WHERE run_id=?", (run_id,))
                conn.commit()
                result = {"ok": True, "status": outcome, "auto_paused": auto_paused, "replayed": False}
        except Exception:
            conn.rollback()
            raise
    if replay_payload_enc is not None:
        try:
            payload = _facade._open_json(owner_user_id, replay_payload_enc)
            result["auto_paused"] = bool(payload.get("auto_paused"))
        except Exception:
            result["auto_paused"] = False
    return result


def parked_before_schedule(conn: sqlite3.Connection, old: sqlite3.Row, new: sqlite3.Row,
                           *, authority: Any, now: str) -> bool:
    """Check under the claim writer lock whether only the old occurrence stays fenced.

    No acceptance or delivery is inferred. Keep the old lease, effect ledger and
    receipt intact. A new, independently due scheduled turn can use the session
    only after the previous visible execution demonstrably ended.
    """
    from core.runtime.db_inbox_admission import occurrence_key
    from core.services import inbox_binding, routine_inbox_adapter as source

    if (old["origin"] != "routine" or old["admission_state"] != "needs_reconcile"
            or old["source_accepted_ack"] != 1 or old["source_terminal_ack"] != 0
            or not authority or authority.source_kind != "routine" or new["origin"] != "routine"
            or new["task_id"] != authority.occurrence_id or new["task_id"] == old["task_id"]
            or new["admitted_run_id"] or old["permission_session"] != old["session_id"]):
        return False
    interrupted = old["admission_reason"] == "visible_interrupted"
    if interrupted:
        if old["source_callback_error"] != "terminal:interrupted":
            return False
    elif (old["admission_reason"] != "routine_effect_outcome_unknown"
          or old["source_callback_error"] != "terminal:routine_effect_outcome_unknown"):
        return False
    owner, sid = old["bruger_id"], old["session_id"]
    fields = source._claim_fields(dict(old))
    if not fields or not sid or authority.scope.owner_id != owner or authority.scope.session_id != sid:
        return False
    try:
        prior = inbox_binding.authority_from_dict(json.loads(old["binding_json"]))
    except (ValueError, KeyError, TypeError):  # En ulæselig binding kan ikke bevise samme ejer og session. Bevar spærren.
        return False
    if (prior.source_kind != "routine" or prior.occurrence_id != old["task_id"]
            or prior.scope.owner_id != owner or prior.scope.session_id != sid
            or occurrence_key(owner, "routine", prior.source_id, prior.occurrence_id) != old["kilde_id"]
            or occurrence_key(owner, "routine", authority.source_id, authority.occurrence_id) != new["kilde_id"]):
        return False
    receipt = f"{prior.occurrence_id}:inbox-accepted:{source._receipt_digest(*fields, 'accepted')}"
    row = conn.execute(
        "SELECT v.status, v.started_at, v.finished_at, r.lease_expires_at, r.diagnostic_code, n.idempotency_key, "
        "e.created_at AS accepted_at, n.created_at AS queued_at, "
        "EXISTS (SELECT 1 FROM routine_tool_effects WHERE run_id=r.run_id "
        "        AND lease_generation=r.lease_generation AND status='outcome_unknown') AS has_unknown "
        "FROM routine_runs r JOIN visible_runs v ON v.run_id=r.visible_run_id "
        "AND v.user_id=r.owner_user_id AND v.session_id=r.session_id "
        "JOIN routine_run_events e ON e.run_id=r.run_id AND e.kind='inbox_accepted' AND e.event_id=? AND e.terminal=0 "
        "JOIN routine_runs n ON n.run_id=? AND n.routine_id=? AND n.owner_user_id=r.owner_user_id "
        "AND n.status='queued' AND n.trigger_source='system' "
        "AND n.started_at IS NULL AND n.finished_at IS NULL AND n.lease_generation=0 AND n.lease_expires_at IS NULL "
        "AND n.lease_holder IS NULL AND n.visible_run_id='' AND n.session_id IN ('',r.session_id) "
        "AND NOT EXISTS (SELECT 1 FROM routine_run_events x WHERE x.run_id=n.run_id "
        "                AND (x.terminal=1 OR x.kind='inbox_accepted')) "
        "AND NOT EXISTS (SELECT 1 FROM routine_tool_effects WHERE run_id=n.run_id) "
        "WHERE r.run_id=? AND r.routine_id=? AND r.owner_user_id=? AND r.session_id=? "
        "AND r.visible_run_id=? AND r.lease_holder=? AND r.status='running' "
        "AND r.lease_generation>0 AND r.finished_at IS NULL AND r.started_at=e.created_at "
        "AND NOT EXISTS (SELECT 1 FROM routine_run_events x WHERE x.run_id=r.run_id AND x.terminal=1) "
        "AND NOT EXISTS (SELECT 1 FROM routine_tool_effects WHERE run_id=r.run_id AND status='dispatching')",
        (receipt, authority.occurrence_id, authority.source_id, prior.occurrence_id, prior.source_id,
         owner, sid, old["admitted_run_id"], source._lease_holder(*fields)),
    ).fetchone()
    if not row:
        return False
    if interrupted:
        if row["status"] != "interrupted":
            return False
    elif (row["status"] not in ("completed", "failed", "cancelled") or not row["has_unknown"]
          or row["diagnostic_code"] != "tool_outcome_unknown"):
        return False
    try:
        current = datetime.fromisoformat(now)
        kind, _, stamp = row["idempotency_key"].partition(":")
        due = datetime.fromisoformat(stamp)
        if stamp != due.isoformat() or kind not in {"schedule", "recurring"}:
            return False
        queued = datetime.fromisoformat(row["queued_at"])
        ended = datetime.fromisoformat(row["finished_at"])
        if not (datetime.fromisoformat(old["claim_expires_at"]) <= current
                and datetime.fromisoformat(row["lease_expires_at"]) <= current
                and datetime.fromisoformat(row["accepted_at"]) <= ended
                and datetime.fromisoformat(row["started_at"]) <= ended < due <= queued <= current):
            return False
        return kind == "schedule" or _confirmed_recurring_fire(
            conn, authority.source_id, owner, due, queued, current,
        )
    except (TypeError, ValueError):  # Ugyldig eller ufuldstændig tidslinje kan ikke bevise at turene er adskilt.
        return False


def _confirmed_recurring_fire(conn: sqlite3.Connection, routine_id: str, owner: str,
                              due: datetime, queued: datetime, current: datetime) -> bool:
    """A migrated key contains the due time but no task ID. Reject ambiguous links."""
    from core.services.routine_trigger_adapters import cutover_allows

    links = conn.execute(
        "SELECT source_id FROM routine_legacy_links WHERE routine_id=? AND source_kind='recurring' LIMIT 2",
        (routine_id,),
    ).fetchall()
    if len(links) != 1 or not cutover_allows("recurring", links[0]["source_id"]):
        return False
    try:
        fire = conn.execute(
            "SELECT last_fired_at,next_fire_at FROM recurring_tasks WHERE task_id=? "
            "AND verified_owner_user_id=? AND user_id=? AND status='active' AND fire_count>0",
            (links[0]["source_id"], owner, owner),
        ).fetchone()
    except sqlite3.OperationalError as exc:
        # Legacy tables can be absent on a fresh instance. No evidence, no exception to the fence.
        if str(exc).startswith(("no such table:", "no such column:")):
            return False
        raise
    return bool(fire and due <= datetime.fromisoformat(fire["last_fired_at"]) <= queued <= current
                < datetime.fromisoformat(fire["next_fire_at"]))


def settle_terminal_needs_reconcile(*, now: str | None = None) -> list[dict[str, Any]]:
    """Settle routine occurrences parked in needs_reconcile once their run is terminal.

    A parked occurrence fences its whole session until someone reconciles it by
    hand. Once the admitted routine run has reached a terminal status the
    outcome is durable, so the occurrence is closed with that same outcome
    instead of blocking every later occurrence in the session.
    """
    from core.runtime import db_inbox as db
    from core.runtime import db_routines as _facade

    stamp = now or datetime.now(UTC).isoformat()
    settled: list[dict[str, Any]] = []
    wake_claims: list[tuple[dict[str, Any], str]] = []
    with _writer_connection() as conn:
        _facade._ensure_tables(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            rows = conn.execute(
                "SELECT i.id, i.session_id, i.admitted_run_id, r.run_id AS run_id, "
                "r.status AS run_status FROM inbox_items i JOIN routine_runs r "
                "ON r.visible_run_id = i.admitted_run_id AND r.owner_user_id = i.bruger_id "
                "AND r.session_id = i.session_id "
                "WHERE i.origin = 'routine' AND i.admission_state = 'needs_reconcile' "
                "AND i.admitted_run_id != '' AND i.source_accepted_ack = 1 "
                "AND r.status IN ('succeeded', 'failed', 'cancelled')"
            ).fetchall()
            for row in rows:
                grund = {"succeeded": "completed", "failed": "failed",
                         "cancelled": "cancelled"}[row["run_status"]]
                status = {"completed": db.STATUS_DONE, "failed": db.STATUS_FEJLET,
                          "cancelled": db.STATUS_DROP}[grund]
                cur = conn.execute(
                    "UPDATE inbox_items SET admission_state='terminal', status=?, "
                    "afgjort_at=?, afgjort_grund=?, source_terminal_ack=1, "
                    "source_callback_error='', admission_reason='reconciled_terminal_run' "
                    "WHERE id=? AND admission_state='needs_reconcile'",
                    (status, stamp, grund, row["id"]),
                )
                if cur.rowcount == 1:
                    settled.append({"inbox_id": row["id"], "run_id": row["run_id"],
                                    "grund": grund})
            wake_rows = conn.execute(
                "SELECT i.id, i.bruger_id, i.kilde_id, i.claim_token, i.claim_epoch, "
                "i.binding_version, i.admitted_run_id, v.status AS run_status "
                "FROM inbox_items i JOIN visible_runs v ON v.run_id = i.admitted_run_id "
                "AND v.user_id = i.bruger_id AND v.session_id = i.session_id "
                "WHERE i.origin = 'self_wakeup' AND i.admission_state = 'needs_reconcile' "
                "AND i.admitted_run_id != '' AND i.source_accepted_ack = 1 "
                "AND i.source_terminal_ack = 0 AND i.permission_session = i.session_id "
                "AND v.status IN ('interrupted', 'completed', 'failed', 'cancelled') "
                "AND v.finished_at != ''"
            ).fetchall()
            for row in wake_rows:
                grund = {"completed": "completed", "failed": "failed",
                         "cancelled": "cancelled", "interrupted": "interrupted"}[row["run_status"]]
                status = {"completed": db.STATUS_DONE, "failed": db.STATUS_FEJLET,
                          "cancelled": db.STATUS_DROP, "interrupted": db.STATUS_DROP}[grund]
                cur = conn.execute(
                    "UPDATE inbox_items SET admission_state='terminal', status=?, "
                    "afgjort_at=?, afgjort_grund=?, admission_reason='reconciled_terminal_run' "
                    "WHERE id=? AND admission_state='needs_reconcile'",
                    (status, stamp, grund, row["id"]),
                )
                if cur.rowcount == 1:
                    wake_claims.append((
                        {name: row[name] for name in
                         ("bruger_id", "kilde_id", "claim_token", "claim_epoch", "binding_version")},
                        str(row["admitted_run_id"]),
                    ))
                    settled.append({"inbox_id": row["id"], "run_id": row["admitted_run_id"],
                                    "grund": grund})
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    for claim, run_id in wake_claims:
        try:
            from core.runtime.db_inbox_source_lifecycle import deliver

            deliver(claim, run_id=run_id, event="terminal")
        except Exception:  # noqa: BLE001 — kvitteringen er replaybar; posten er allerede lukket
            logger.warning("settle_terminal_needs_reconcile: wakeup-kvittering fejlede for %s",
                           run_id, exc_info=True)
    return settled
