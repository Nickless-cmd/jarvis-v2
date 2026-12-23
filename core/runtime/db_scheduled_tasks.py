"""Scheduled tasks — durable one-shot reminder store with Unified Inbox M2/M3 binding.

Reuses the existing ``scheduled_tasks`` table (re-exported by ``core.runtime.db``).
All transactional SQLite writers open dedicated non-pooled connections
(``ClosingConnection``) so nested readers never reuse ``db_core.connect()`` across
writer locks. Pure-SELECT readers perform zero DDL and zero writes.

Existing legacy unbound rows (``revision < 1`` or missing scope/delivery fields)
are never inferred or backfilled; they park cleanly for explicit repair.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from core.runtime.db_core import connect

ALLOWED_DELIVERY_MODES = frozenset({"notify_only", "wake_current_session"})
ALLOWED_ROLES = frozenset({"owner", "member", "admin"})
ALLOWED_DOMAINS = frozenset({"chat", "code"})
_INFLIGHT_INBOX_STATES = frozenset({"starting", "accepting", "accepted", "needs_reconcile"})

_EXTRA_COLUMNS: tuple[tuple[str, str], ...] = (
    ("session_id", "TEXT NOT NULL DEFAULT ''"),
    ("owner_id", "TEXT NOT NULL DEFAULT ''"),
    ("domain", "TEXT NOT NULL DEFAULT ''"),
    ("workspace", "TEXT NOT NULL DEFAULT ''"),
    ("workspace_kind", "TEXT NOT NULL DEFAULT ''"),
    ("workspace_root", "TEXT NOT NULL DEFAULT ''"),
    ("role", "TEXT NOT NULL DEFAULT ''"),
    ("delivery_mode", "TEXT NOT NULL DEFAULT ''"),
    ("occurrence_id", "TEXT NOT NULL DEFAULT ''"),
    ("authority_ref", "TEXT NOT NULL DEFAULT ''"),
    ("revision", "INTEGER NOT NULL DEFAULT 0"),
    ("expires_at", "TEXT NOT NULL DEFAULT ''"),
    ("lineage", "TEXT NOT NULL DEFAULT ''"),
    ("due_timezone", "TEXT NOT NULL DEFAULT ''"),
    ("dispatch_state", "TEXT NOT NULL DEFAULT ''"),
    ("inbox_kilde_id", "TEXT NOT NULL DEFAULT ''"),
    ("registered_at", "TEXT NOT NULL DEFAULT ''"),
    ("notified_at", "TEXT NOT NULL DEFAULT ''"),
    ("accepted_run_id", "TEXT NOT NULL DEFAULT ''"),
    ("accepted_claim_token", "TEXT NOT NULL DEFAULT ''"),
    ("accepted_claim_epoch", "INTEGER NOT NULL DEFAULT 0"),
    ("accepted_binding_version", "INTEGER NOT NULL DEFAULT 0"),
    ("accepted_at", "TEXT NOT NULL DEFAULT ''"),
    ("terminal_outcome", "TEXT NOT NULL DEFAULT ''"),
    ("terminal_at", "TEXT NOT NULL DEFAULT ''"),
    ("last_error", "TEXT NOT NULL DEFAULT ''"),
    ("inbox_receipts", "TEXT NOT NULL DEFAULT '[]'"),
    ("mirror_opt_in", "INTEGER NOT NULL DEFAULT 0"),
    ("mirror_status", "TEXT NOT NULL DEFAULT 'disabled'"),
)



def _ejere(owner_id) -> tuple:
    """(ejer, *verificerede aliaser) når flaget ``inbox_alias_laesning`` er tændt; ellers kun ejeren (uændret adfærd)."""
    from core.runtime import db_inbox_alias
    return db_inbox_alias.kandidater(str(owner_id or "")) or (owner_id,)

def _dedicated_connection() -> sqlite3.Connection:
    """Dedicated non-pooled connection for writer fences and isolated reads."""
    from core.runtime.db_core import ClosingConnection, _make_connection

    conn = _make_connection(ClosingConnection)
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_scheduled_tasks_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS scheduled_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id TEXT NOT NULL UNIQUE,
            focus TEXT NOT NULL,
            source TEXT NOT NULL DEFAULT 'jarvis-tool',
            status TEXT NOT NULL DEFAULT 'pending',
            run_at TEXT NOT NULL,
            created_at TEXT NOT NULL,
            fired_at TEXT NOT NULL DEFAULT '',
            cancelled_at TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL,
            scheduled_for_user_id TEXT,
            initiated_by TEXT,
            session_id TEXT NOT NULL DEFAULT '',
            owner_id TEXT NOT NULL DEFAULT '',
            domain TEXT NOT NULL DEFAULT '',
            workspace TEXT NOT NULL DEFAULT '',
            workspace_kind TEXT NOT NULL DEFAULT '',
            workspace_root TEXT NOT NULL DEFAULT '',
            role TEXT NOT NULL DEFAULT '',
            delivery_mode TEXT NOT NULL DEFAULT '',
            occurrence_id TEXT NOT NULL DEFAULT '',
            authority_ref TEXT NOT NULL DEFAULT '',
            revision INTEGER NOT NULL DEFAULT 0,
            expires_at TEXT NOT NULL DEFAULT '',
            lineage TEXT NOT NULL DEFAULT '',
            due_timezone TEXT NOT NULL DEFAULT '',
            dispatch_state TEXT NOT NULL DEFAULT '',
            inbox_kilde_id TEXT NOT NULL DEFAULT '',
            registered_at TEXT NOT NULL DEFAULT '',
            notified_at TEXT NOT NULL DEFAULT '',
            accepted_run_id TEXT NOT NULL DEFAULT '',
            accepted_claim_token TEXT NOT NULL DEFAULT '',
            accepted_claim_epoch INTEGER NOT NULL DEFAULT 0,
            accepted_binding_version INTEGER NOT NULL DEFAULT 0,
            accepted_at TEXT NOT NULL DEFAULT '',
            terminal_outcome TEXT NOT NULL DEFAULT '',
            terminal_at TEXT NOT NULL DEFAULT '',
            last_error TEXT NOT NULL DEFAULT '',
            inbox_receipts TEXT NOT NULL DEFAULT '[]',
            mirror_opt_in INTEGER NOT NULL DEFAULT 0,
            mirror_status TEXT NOT NULL DEFAULT 'disabled'
        )
        """
    )
    cols = {r[1] for r in conn.execute("PRAGMA table_info(scheduled_tasks)").fetchall()}
    for col_name, col_ddl in _EXTRA_COLUMNS:
        if col_name not in cols:
            conn.execute(f"ALTER TABLE scheduled_tasks ADD COLUMN {col_name} {col_ddl}")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_scheduled_tasks_status_run_at "
        "ON scheduled_tasks(status, run_at, id DESC)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_scheduled_tasks_scope_status_run_at "
        "ON scheduled_tasks(owner_id, domain, session_id, workspace, status, run_at)"
    )


def _row_get(row: sqlite3.Row, key: str, default: Any = None) -> Any:
    """Safe column access — returns default if column missing from row."""
    try:
        return row[key]
    except (IndexError, KeyError):  # self-safe: kolonnen findes ikke i rækken → default
        return default


def _parse_receipts(raw: Any) -> list[str]:
    if isinstance(raw, list):
        return [str(x) for x in raw if x]
    if not raw:
        return []
    try:
        parsed = json.loads(str(raw))
        if isinstance(parsed, list):
            return [str(x) for x in parsed if x]
    except (TypeError, ValueError):  # self-safe: ugyldig JSON → tom liste, aldrig et gæt
        pass
    return []


def _scheduled_task_from_row(row: sqlite3.Row) -> dict[str, Any]:
    delivery_mode = str(_row_get(row, "delivery_mode", "") or "")
    revision = int(_row_get(row, "revision", 0) or 0)
    return {
        "task_id": row["task_id"],
        "focus": row["focus"],
        "source": row["source"],
        "status": row["status"],
        "run_at": row["run_at"],
        "created_at": row["created_at"],
        "fired_at": row["fired_at"],
        "cancelled_at": row["cancelled_at"],
        "updated_at": row["updated_at"],
        "scheduled_for_user_id": _row_get(row, "scheduled_for_user_id"),
        "initiated_by": _row_get(row, "initiated_by"),
        "session_id": str(_row_get(row, "session_id", "") or ""),
        "owner_id": str(_row_get(row, "owner_id", "") or ""),
        "domain": str(_row_get(row, "domain", "") or ""),
        "workspace": str(_row_get(row, "workspace", "") or ""),
        "workspace_kind": str(_row_get(row, "workspace_kind", "") or ""),
        "workspace_root": str(_row_get(row, "workspace_root", "") or ""),
        "role": str(_row_get(row, "role", "") or ""),
        "delivery_mode": delivery_mode,
        "wake_allowed": bool(revision >= 1 and delivery_mode == "wake_current_session"),
        "occurrence_id": str(_row_get(row, "occurrence_id", "") or ""),
        "authority_ref": str(_row_get(row, "authority_ref", "") or ""),
        "revision": revision,
        "expires_at": str(_row_get(row, "expires_at", "") or ""),
        "lineage": str(_row_get(row, "lineage", "") or ""),
        "due_timezone": str(_row_get(row, "due_timezone", "") or ""),
        "dispatch_state": str(_row_get(row, "dispatch_state", "") or ""),
        "inbox_kilde_id": str(_row_get(row, "inbox_kilde_id", "") or ""),
        "registered_at": str(_row_get(row, "registered_at", "") or ""),
        "notified_at": str(_row_get(row, "notified_at", "") or ""),
        "accepted_run_id": str(_row_get(row, "accepted_run_id", "") or ""),
        "accepted_claim_token": str(_row_get(row, "accepted_claim_token", "") or ""),
        "accepted_claim_epoch": int(_row_get(row, "accepted_claim_epoch", 0) or 0),
        "accepted_binding_version": int(_row_get(row, "accepted_binding_version", 0) or 0),
        "accepted_at": str(_row_get(row, "accepted_at", "") or ""),
        "terminal_outcome": str(_row_get(row, "terminal_outcome", "") or ""),
        "terminal_at": str(_row_get(row, "terminal_at", "") or ""),
        "last_error": str(_row_get(row, "last_error", "") or ""),
        "inbox_receipts": _parse_receipts(_row_get(row, "inbox_receipts", "[]")),
        "mirror_opt_in": bool(int(_row_get(row, "mirror_opt_in", 0) or 0)),
        "mirror_status": str(_row_get(row, "mirror_status", "disabled") or "disabled"),
    }


def _is_valid_aware_iso(value: str) -> bool:
    if not value:
        return False
    try:
        dt = datetime.fromisoformat(value)
        return dt.tzinfo is not None
    except (TypeError, ValueError):  # self-safe: ugyldigt tidsstempel → ikke tz-aware (False)
        return False


def is_bound_reminder_row(task: dict[str, Any] | None) -> bool:
    """Return True iff row carries complete durable M2/M3 home + authority fields."""
    if not isinstance(task, dict):
        return False
    if int(task.get("revision") or 0) < 1:
        return False
    domain = str(task.get("domain") or "")
    if domain not in ALLOWED_DOMAINS:
        return False
    if domain == "code" and (not str(task.get("workspace_kind") or "") or not str(task.get("workspace_root") or "")):
        return False
    role = str(task.get("role") or "").strip().lower()
    if role not in ALLOWED_ROLES:
        return False
    if str(task.get("delivery_mode") or "") not in ALLOWED_DELIVERY_MODES:
        return False
    for field in ("task_id", "owner_id", "session_id", "workspace", "occurrence_id", "authority_ref", "lineage"):
        if not str(task.get(field) or "").strip():
            return False
    if not _is_valid_aware_iso(str(task.get("run_at") or "")):
        return False
    expires_at = str(task.get("expires_at") or "")
    if expires_at and not _is_valid_aware_iso(expires_at):
        return False
    return True


def read_scheduled_task_readonly(
    task_id: str,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any] | None:
    """Pure-SELECT task lookup. Zero DDL and zero writes."""
    tid = str(task_id or "").strip()
    if not tid:
        return None
    try:
        if conn is not None:
            row = conn.execute(
                "SELECT * FROM scheduled_tasks WHERE task_id = ?",
                (tid,),
            ).fetchone()
            return _scheduled_task_from_row(row) if row else None
        with _dedicated_connection() as read_conn:
            row = read_conn.execute(
                "SELECT * FROM scheduled_tasks WHERE task_id = ?",
                (tid,),
            ).fetchone()
            return _scheduled_task_from_row(row) if row else None
    except sqlite3.OperationalError:  # self-safe: tabel/DB ikke tilgængelig → None (opgaven findes ikke)
        return None


def _verify_durable_scope_on_conn(conn: sqlite3.Connection, scope: Any, durable_role: str) -> bool:
    """Re-verify durable user, role, workspace, and session on the active connection."""
    role = str(durable_role or "").strip().lower()
    if role not in ALLOWED_ROLES or scope is None:
        return False
    if str(getattr(scope, "domain", "") or "") not in ALLOWED_DOMAINS:
        return False
    user_row = conn.execute(
        "SELECT role, workspace, deleted_at FROM users WHERE user_id = ?",
        (scope.owner_id,),
    ).fetchone()
    if not user_row or user_row["deleted_at"]:
        return False
    if str(user_row["role"] or "").strip().lower() != role:
        return False
    if str(user_row["workspace"] or "") != scope.workspace:
        return False
    sess_row = conn.execute(
        "SELECT owner_user_id, kind, archived, workspace_kind, workspace_root "
        "FROM chat_sessions WHERE session_id = ?",
        (scope.session_id,),
    ).fetchone()
    if not sess_row or sess_row["archived"]:
        return False
    raw_owner = str(sess_row["owner_user_id"] or "")
    if raw_owner != scope.owner_id:
        from core.services.inbox_binding import canonical_owner
        if canonical_owner(raw_owner) != scope.owner_id:
            return False
    if str(sess_row["kind"] or "") != scope.domain:
        return False
    wk = str(sess_row["workspace_kind"] or "")
    wr = str(sess_row["workspace_root"] or "")
    if wk != scope.workspace_kind or wr != scope.workspace_root:
        return False
    if scope.domain == "code" and (not wk or not wr):
        return False
    return True


def _task_matches_exact_scope(task: dict[str, Any], scope: Any, durable_role: str) -> bool:
    return (
        task.get("owner_id") == scope.owner_id
        and task.get("domain") == scope.domain
        and task.get("session_id") == scope.session_id
        and task.get("workspace") == scope.workspace
        and task.get("workspace_kind") == scope.workspace_kind
        and task.get("workspace_root") == scope.workspace_root
        and str(task.get("role") or "").strip().lower() == str(durable_role or "").strip().lower()
    )


_KNOWN_NON_INFLIGHT_INBOX_STATES = frozenset({"bound", "claimed", "terminal", "parked"})
_BLOCKING_DISPATCH_STATES = frozenset({"accepted", "needs_reconcile", "uncertain", "notify_inflight"})
_MAX_NOTIFY_NO_EFFECT_RETRIES = 3


def _scope_from_task(task: dict[str, Any]):
    from core.services.inbox_binding import InboxScope

    return InboxScope(
        owner_id=str(task.get("owner_id") or ""),
        domain=str(task.get("domain") or ""),
        session_id=str(task.get("session_id") or ""),
        workspace=str(task.get("workspace") or ""),
        workspace_kind=str(task.get("workspace_kind") or ""),
        workspace_root=str(task.get("workspace_root") or ""),
    )


def _inspect_inbox_claim_fence(
    conn: sqlite3.Connection,
    *,
    owner_id: str,
    task_id: str,
    occurrence_id: str = "",
    inbox_kilde_id: str = "",
) -> tuple[list[sqlite3.Row], str]:
    """Pure-SELECT inbox fence lookup scoped strictly to this reminder's keys/task_id.

    Never scans unrelated rows in the same session_id. Read errors or malformed
    rows matching this reminder's canonical key(s) or task_id fail closed.
    """
    from core.runtime.db_inbox_admission import occurrence_key

    kilde_ids: list[str] = []
    if inbox_kilde_id:
        kilde_ids.append(inbox_kilde_id)
    if owner_id and task_id and occurrence_id:
        canonical_kid = occurrence_key(owner_id, "reminder", task_id, occurrence_id)
        if canonical_kid not in kilde_ids:
            kilde_ids.append(canonical_kid)
    try:
        _ej = _ejere(owner_id)                      # ÉN friskt opløst mængde pr. kald (placeholders og parametre skal stemme)
        _ph = ",".join("?" for _ in _ej)
        if kilde_ids:
            placeholders = ", ".join("?" for _ in kilde_ids)
            rows = conn.execute(
                f"SELECT * FROM inbox_items WHERE bruger_id IN ({_ph}) "
                f"AND (kilde_id IN ({placeholders}) OR task_id = ?)",
                (*_ej, *kilde_ids, task_id),
            ).fetchall()
        else:
            rows = conn.execute(
                f"SELECT * FROM inbox_items WHERE bruger_id IN ({_ph}) AND task_id = ?",
                (*_ej, task_id),
            ).fetchall()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return [], ""
        return [], "inbox_claim_read_error"
    except Exception:  # self-safe: uventet læsefejl på inbox-claims → tom liste + fejlkode, ikke et gæt
        return [], "inbox_claim_read_error"

    matched: list[sqlite3.Row] = []
    for row in rows:
        row_kilde = str(_row_get(row, "kilde_id", "") or "")
        row_status = str(_row_get(row, "status", "") or "").strip()
        raw_binding = _row_get(row, "binding_json", "{}")
        try:
            parsed = json.loads(str(raw_binding or "{}"))
        except (TypeError, ValueError):
            if row_status == "aaben" or row_kilde in kilde_ids:
                return [], "malformed_inbox_claim"
            continue
        if not isinstance(parsed, dict):
            if row_status == "aaben" or row_kilde in kilde_ids:
                return [], "malformed_inbox_claim"
            continue
        if row_kilde in kilde_ids:
            matched.append(row)
            continue
        if parsed.get("source_kind") == "reminder" and str(parsed.get("source_id") or "") == task_id:
            matched.append(row)
            continue
        if not parsed and str(_row_get(row, "task_id", "") or "") == task_id:
            matched.append(row)
    return matched, ""


def _has_blocking_inbox_claim(rows: list[sqlite3.Row], now_iso: str) -> tuple[bool, str]:
    for row in rows:
        adm_state = str(_row_get(row, "admission_state", "") or "").strip()
        admitted_run_id = str(_row_get(row, "admitted_run_id", "") or "").strip()
        claim_token = str(_row_get(row, "claim_token", "") or "").strip()
        claim_expires_at = str(_row_get(row, "claim_expires_at", "") or "").strip()
        cb_error = str(_row_get(row, "source_callback_error", "") or "").strip()
        row_status = str(_row_get(row, "status", "") or "").strip()
        if adm_state in _INFLIGHT_INBOX_STATES:
            return True, "active_run_claim"
        if row_status == "aaben" and adm_state not in _KNOWN_NON_INFLIGHT_INBOX_STATES:
            return True, "uncertain_inbox_claim"
        if adm_state and adm_state not in _KNOWN_NON_INFLIGHT_INBOX_STATES:
            return True, "uncertain_inbox_claim"
        if admitted_run_id and adm_state != "terminal":
            return True, "active_run_claim"
        if row_status == "aaben" and cb_error:
            return True, "uncertain_callback_state"
        if adm_state == "claimed" and claim_token:
            if not _is_valid_aware_iso(claim_expires_at) or claim_expires_at > now_iso:
                return True, "active_claim"
    return False, ""


def create_scheduled_task(
    *,
    task_id: str,
    focus: str,
    source: str = "jarvis-tool",
    run_at: str,
    created_at: str,
    updated_at: str,
    session_id: str = "",
) -> dict[str, Any]:
    """Legacy compatibility insert (leaves M2/M3 binding fields unset/unbound)."""
    with _dedicated_connection() as conn:
        _ensure_scheduled_tasks_table(conn)
        conn.execute(
            """
            INSERT INTO scheduled_tasks (task_id, focus, source, status, run_at, created_at, updated_at, session_id)
            VALUES (?, ?, ?, 'pending', ?, ?, ?, ?)
            """,
            (task_id, focus, source, run_at, created_at, updated_at, str(session_id or "")),
        )
        conn.commit()
    return get_scheduled_task(task_id)


def create_bound_scheduled_task(
    *,
    task_id: str,
    focus: str,
    source: str,
    run_at: str,
    expires_at: str,
    due_timezone: str,
    created_at: str,
    updated_at: str,
    scope: Any,
    durable_role: str,
    delivery_mode: str,
    occurrence_id: str,
    authority_ref: str,
    lineage: str,
    mirror_opt_in: bool = False,
    max_pending: int = 20,
) -> dict[str, Any]:
    """Atomically validate scope/dedup/cap and persist an immutable bound reminder."""
    with _dedicated_connection() as conn:
        _ensure_scheduled_tasks_table(conn)
        conn.execute("BEGIN IMMEDIATE")
        if not _verify_durable_scope_on_conn(conn, scope, durable_role):
            conn.rollback()
            return {
                "status": "denied",
                "reason": "unauthenticated_or_invalid_home",
                "error": "Authenticated Chat/Code home or durable role is invalid",
            }

        existing_rows = conn.execute(
            """
            SELECT * FROM scheduled_tasks
            WHERE status = 'pending'
              AND owner_id = ? AND domain = ? AND session_id = ?
              AND workspace = ? AND workspace_kind = ? AND workspace_root = ?
              AND delivery_mode = ? AND revision >= 1
            ORDER BY run_at ASC
            """,
            (
                scope.owner_id,
                scope.domain,
                scope.session_id,
                scope.workspace,
                scope.workspace_kind,
                scope.workspace_root,
                delivery_mode,
            ),
        ).fetchall()
        existing = [_scheduled_task_from_row(r) for r in existing_rows]

        dublet = None
        try:
            from core.services.booking_dedup import find_dublet

            dublet = find_dublet(
                tekst=focus,
                tid=run_at,
                eksisterende=existing,
                tekst_felt="focus",
                tid_felt="run_at",
                session=scope.session_id,
            )
        except Exception:
            for candidate in existing:
                if candidate.get("focus") == focus and candidate.get("run_at") == run_at:
                    dublet = candidate
                    break

        if dublet is not None:
            conn.rollback()
            return {"status": "ok", "task": dublet, "deduplicated": True}

        pending_row = conn.execute(
            "SELECT COUNT(*) FROM scheduled_tasks WHERE status = 'pending' AND owner_id = ? AND revision >= 1",
            (scope.owner_id,),
        ).fetchone()
        pending_count = int(pending_row[0]) if pending_row else 0
        if pending_count >= max_pending:
            conn.rollback()
            return {
                "status": "error",
                "reason": "pending_limit_reached",
                "pending": pending_count,
                "error": (
                    f"{pending_count} pending reminders — limit is {max_pending}, "
                    "and pending bookings are never dropped automatically. "
                    "Cancel one with cancel_task or wait for completion."
                ),
            }

        conn.execute(
            """
            INSERT INTO scheduled_tasks (
                task_id, focus, source, status, run_at, created_at, updated_at,
                scheduled_for_user_id, initiated_by, session_id,
                owner_id, domain, workspace, workspace_kind, workspace_root, role,
                delivery_mode, occurrence_id, authority_ref, revision,
                expires_at, lineage, due_timezone, dispatch_state,
                mirror_opt_in, mirror_status
            )
            VALUES (
                ?, ?, ?, 'pending', ?, ?, ?,
                ?, ?, ?,
                ?, ?, ?, ?, ?, ?,
                ?, ?, ?, 1,
                ?, ?, ?, 'pending',
                ?, 'disabled'
            )
            """,
            (
                task_id,
                focus,
                source,
                run_at,
                created_at,
                updated_at,
                scope.owner_id,
                durable_role,
                scope.session_id,
                scope.owner_id,
                scope.domain,
                scope.workspace,
                scope.workspace_kind,
                scope.workspace_root,
                durable_role,
                delivery_mode,
                occurrence_id,
                authority_ref,
                expires_at,
                lineage,
                due_timezone,
                1 if mirror_opt_in else 0,
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM scheduled_tasks WHERE task_id = ?",
            (task_id,),
        ).fetchone()
    return {"status": "ok", "task": _scheduled_task_from_row(row), "deduplicated": False}


def get_scheduled_task(task_id: str) -> dict[str, Any] | None:
    """Pure-SELECT task lookup. Zero DDL and zero writes."""
    return read_scheduled_task_readonly(task_id)


def get_due_scheduled_tasks(now_iso: str) -> list[dict[str, Any]]:
    """DDL-free pure-SELECT poller read of due pending reminders."""
    try:
        with _dedicated_connection() as conn:
            rows = conn.execute(
                """
                SELECT * FROM scheduled_tasks
                WHERE status = 'pending' AND run_at <= ?
                ORDER BY run_at ASC
                """,
                (now_iso,),
            ).fetchall()
        return [_scheduled_task_from_row(r) for r in rows]
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return []
        raise


def mark_scheduled_task_registered(
    task_id: str,
    *,
    occurrence_id: str,
    revision: int,
    inbox_kilde_id: str,
    registered_at: str,
    updated_at: str,
) -> bool:
    """Fence registration under BEGIN IMMEDIATE with fresh live scope + inbox row proof."""
    kilde_id = str(inbox_kilde_id or "").strip()
    if not kilde_id:
        return False
    with _dedicated_connection() as conn:
        _ensure_scheduled_tasks_table(conn)
        conn.execute("BEGIN IMMEDIATE")
        task = read_scheduled_task_readonly(task_id, conn=conn)
        if (
            task is None
            or not is_bound_reminder_row(task)
            or task["status"] != "pending"
            or task["delivery_mode"] != "wake_current_session"
            or task["occurrence_id"] != occurrence_id
            or int(task["revision"]) != revision
            or task["cancelled_at"]
        ):
            conn.rollback()
            return False
        if task["expires_at"] and task["expires_at"] <= updated_at:
            conn.rollback()
            return False
        if not _verify_durable_scope_on_conn(conn, _scope_from_task(task), task["role"]):
            conn.rollback()
            return False
        try:
            _ej = _ejere(task["owner_id"])
            irows = conn.execute(
                f"SELECT admission_state, binding_json FROM inbox_items WHERE bruger_id IN ({','.join('?' for _ in _ej)}) AND kilde_id = ?",
                (*_ej, kilde_id),
            ).fetchall()
        except sqlite3.Error:
            conn.rollback()
            return False
        if len(irows) > 1:                       # tvetydigt på tværs af aliaser: aldrig et valg — fail-closed
            conn.rollback()
            return False
        irow = irows[0] if irows else None
        if irow is None:
            conn.rollback()
            return False
        adm_state = str(_row_get(irow, "admission_state", "") or "").strip()
        if adm_state in {"", "unassigned", "parked"}:
            conn.rollback()
            return False
        try:
            ib = json.loads(str(_row_get(irow, "binding_json", "{}") or "{}"))
        except (TypeError, ValueError):
            conn.rollback()
            return False
        if (
            not isinstance(ib, dict)
            or ib.get("source_kind") != "reminder"
            or str(ib.get("source_id") or "") != task_id
            or str(ib.get("occurrence_id") or "") != occurrence_id
            or int(ib.get("revision") or 0) != revision
        ):
            conn.rollback()
            return False
        cur = conn.execute(
            """
            UPDATE scheduled_tasks
            SET status = 'registered', dispatch_state = 'registered',
                inbox_kilde_id = ?, registered_at = ?, last_error = '', updated_at = ?
            WHERE task_id = ? AND status = 'pending' AND occurrence_id = ?
              AND revision = ? AND cancelled_at = ''
            """,
            (kilde_id, registered_at, updated_at, task_id, occurrence_id, revision),
        )
        if cur.rowcount != 1:
            conn.rollback()
            return False
        conn.commit()
        return True


def reserve_notify_inflight(
    task_id: str,
    *,
    occurrence_id: str,
    revision: int,
    now_iso: str,
) -> dict[str, Any]:
    """Atomically reserve occurrence-specific notify_inflight before external send."""
    attempt_key = f"notify_inflight:{occurrence_id}:r{revision}:{uuid4().hex[:8]}"
    with _dedicated_connection() as conn:
        _ensure_scheduled_tasks_table(conn)
        conn.execute("BEGIN IMMEDIATE")
        task = read_scheduled_task_readonly(task_id, conn=conn)
        if task is None:
            conn.rollback()
            return {"status": "ignored", "reserved": False, "reason": "not_found"}
        if not is_bound_reminder_row(task):
            conn.rollback()
            return {"status": "parked", "reserved": False, "reason": "unbound_legacy_row"}
        if task["status"] != "pending" or task["delivery_mode"] != "notify_only":
            conn.rollback()
            return {"status": "skipped", "reserved": False, "reason": f"status:{task['status']}"}
        if task["occurrence_id"] != occurrence_id or int(task["revision"]) != revision:
            conn.rollback()
            return {"status": "skipped", "reserved": False, "reason": "authority_changed"}
        if task["cancelled_at"]:
            conn.rollback()
            return {"status": "skipped", "reserved": False, "reason": "cancelled"}
        if task["dispatch_state"] in _BLOCKING_DISPATCH_STATES:
            conn.rollback()
            return {"status": "skipped", "reserved": False, "reason": f"dispatch:{task['dispatch_state']}"}
        if task["expires_at"] and task["expires_at"] <= now_iso:
            conn.execute(
                "UPDATE scheduled_tasks SET status = 'expired', dispatch_state = 'expired', "
                "terminal_outcome = 'expired', terminal_at = ?, last_error = 'expired', updated_at = ? "
                "WHERE task_id = ? AND status = 'pending' AND occurrence_id = ? AND revision = ?",
                (now_iso, now_iso, task_id, occurrence_id, revision),
            )
            conn.commit()
            return {"status": "expired", "reserved": False, "reason": "expired"}
        if task["run_at"] > now_iso:
            conn.rollback()
            return {"status": "not_due", "reserved": False, "reason": "not_due"}
        if not _verify_durable_scope_on_conn(conn, _scope_from_task(task), task["role"]):
            conn.rollback()
            return {"status": "parked", "reserved": False, "reason": "invalid_scope"}
        cur = conn.execute(
            """
            UPDATE scheduled_tasks
            SET status = 'notify_inflight', dispatch_state = 'notify_inflight',
                last_error = ?, updated_at = ?
            WHERE task_id = ? AND status = 'pending' AND delivery_mode = 'notify_only'
              AND occurrence_id = ? AND revision = ? AND cancelled_at = ''
            """,
            (attempt_key, now_iso, task_id, occurrence_id, revision),
        )
        if cur.rowcount != 1:
            conn.rollback()
            return {"status": "skipped", "reserved": False, "reason": "concurrent_reservation"}
        conn.commit()
        reserved = read_scheduled_task_readonly(task_id, conn=conn)
    return {"status": "reserved", "reserved": True, "attempt_key": attempt_key, "task": reserved}


def finalize_notify_inflight(
    task_id: str,
    *,
    occurrence_id: str,
    revision: int,
    attempt_key: str,
    outcome: str,
    reason: str = "",
    now_iso: str,
    max_no_effect_retries: int = _MAX_NOTIFY_NO_EFFECT_RETRIES,
) -> dict[str, Any]:
    """Finalize notify_inflight under fresh live authority; unknown outcomes park needs_reconcile."""
    with _dedicated_connection() as conn:
        _ensure_scheduled_tasks_table(conn)
        conn.execute("BEGIN IMMEDIATE")
        task = read_scheduled_task_readonly(task_id, conn=conn)
        if (
            task is None
            or task["status"] != "notify_inflight"
            or task["occurrence_id"] != occurrence_id
            or int(task["revision"]) != revision
            or task["last_error"] != attempt_key
        ):
            conn.rollback()
            return {"status": "skipped", "delivered": False, "reason": "inflight_fence_lost"}

        scope_ok = (
            is_bound_reminder_row(task)
            and not task["cancelled_at"]
            and (not task["expires_at"] or task["expires_at"] > now_iso)
            and _verify_durable_scope_on_conn(conn, _scope_from_task(task), task["role"])
        )
        receipts = list(task.get("inbox_receipts") or [])

        if outcome == "delivered":
            if not scope_ok:
                reason = ("notify_delivered_after_expiry" if task["expires_at"]
                          and task["expires_at"] <= now_iso else "notify_delivered_after_revoke")
                conn.execute(
                    "UPDATE scheduled_tasks SET status = 'needs_reconcile', "
                    "dispatch_state = 'needs_reconcile', terminal_outcome = '', "
                    "last_error = ?, updated_at = ? "
                    "WHERE task_id = ? AND status = 'notify_inflight' AND last_error = ?",
                    (reason, now_iso, task_id, attempt_key),
                )
                conn.commit()
                return {
                    "status": "needs_reconcile",
                    "delivered": False,
                    "reason": reason,
                }
            receipt_key = f"notified:{occurrence_id}:r{revision}"
            if receipt_key not in receipts:
                receipts.append(receipt_key)
            cur = conn.execute(
                "UPDATE scheduled_tasks SET status = 'notified', dispatch_state = 'notified', "
                "notified_at = ?, terminal_outcome = 'notified', terminal_at = ?, "
                "last_error = '', inbox_receipts = ?, updated_at = ? "
                "WHERE task_id = ? AND status = 'notify_inflight' AND last_error = ? "
                "AND occurrence_id = ? AND revision = ? AND delivery_mode = 'notify_only'",
                (
                    now_iso, now_iso, json.dumps(receipts), now_iso,
                    task_id, attempt_key, occurrence_id, revision,
                ),
            )
            if cur.rowcount != 1:
                conn.rollback()
                return {"status": "skipped", "delivered": False, "reason": "concurrent_state_change"}
            conn.commit()
            return {"status": "notified", "delivered": True}

        if outcome == "definite_no_effect":
            retry_prefix = f"notify_retry:{occurrence_id}:r{revision}:"
            prior_retries = sum(1 for r in receipts if r.startswith(retry_prefix))
            next_attempt = prior_retries + 1
            if scope_ok and next_attempt < max(1, int(max_no_effect_retries)):
                receipts.append(f"{retry_prefix}{next_attempt}")
                conn.execute(
                    "UPDATE scheduled_tasks SET status = 'pending', dispatch_state = 'notify_failed', "
                    "last_error = ?, inbox_receipts = ?, updated_at = ? "
                    "WHERE task_id = ? AND status = 'notify_inflight' AND last_error = ?",
                    (str(reason or "transport_no_effect")[:240], json.dumps(receipts), now_iso, task_id, attempt_key),
                )
                conn.commit()
                return {
                    "status": "notify_failed",
                    "delivered": False,
                    "retryable": True,
                    "attempts": next_attempt,
                    "reason": reason or "transport_no_effect",
                }
            park_reason = f"notify_exhausted:{reason}" if scope_ok else "notify_revoked"
            conn.execute(
                "UPDATE scheduled_tasks SET status = 'parked', dispatch_state = 'parked', "
                "terminal_outcome = 'parked', terminal_at = ?, last_error = ?, updated_at = ? "
                "WHERE task_id = ? AND status = 'notify_inflight' AND last_error = ?",
                (now_iso, park_reason[:240], now_iso, task_id, attempt_key),
            )
            conn.commit()
            return {"status": "parked", "delivered": False, "reason": park_reason}

        uncertain_reason = f"notify_uncertain:{reason or 'unknown'}"[:240]
        conn.execute(
            "UPDATE scheduled_tasks SET status = 'needs_reconcile', dispatch_state = 'needs_reconcile', "
            "terminal_outcome = '', last_error = ?, updated_at = ? "
            "WHERE task_id = ? AND status = 'notify_inflight' AND last_error = ?",
            (uncertain_reason, now_iso, task_id, attempt_key),
        )
        conn.commit()
        return {"status": "needs_reconcile", "delivered": False, "reason": uncertain_reason}


def mark_scheduled_task_needs_reconcile(
    task_id: str,
    *,
    occurrence_id: str,
    revision: int,
    reason: str,
    updated_at: str,
    expected_statuses: tuple[str, ...] = ("pending", "registered", "notify_inflight"),
) -> bool:
    if not expected_statuses:
        return False
    placeholders = ", ".join("?" for _ in expected_statuses)
    with _dedicated_connection() as conn:
        _ensure_scheduled_tasks_table(conn)
        conn.execute("BEGIN IMMEDIATE")
        current = read_scheduled_task_readonly(task_id, conn=conn)
        if (current is None or current["occurrence_id"] != occurrence_id
                or int(current["revision"]) != revision):
            conn.rollback()
            return False
        cur = conn.execute(
            f"UPDATE scheduled_tasks SET status = 'needs_reconcile', dispatch_state = 'needs_reconcile', "
            f"last_error = ?, updated_at = ? WHERE task_id = ? AND status IN ({placeholders})",
            (str(reason or "needs_reconcile")[:240], updated_at, task_id, *expected_statuses),
        )
        if cur.rowcount != 1:
            conn.rollback()
            return False
        conn.commit()
        return True


def record_scheduled_task_dispatch_error(
    task_id: str,
    *,
    occurrence_id: str,
    revision: int,
    dispatch_state: str,
    error: str,
    updated_at: str,
) -> bool:
    with _dedicated_connection() as conn:
        _ensure_scheduled_tasks_table(conn)
        conn.execute("BEGIN IMMEDIATE")
        current = read_scheduled_task_readonly(task_id, conn=conn)
        if (current is None or current["occurrence_id"] != occurrence_id
                or int(current["revision"]) != revision):
            conn.rollback()
            return False
        cur = conn.execute(
            """
            UPDATE scheduled_tasks
            SET dispatch_state = ?, last_error = ?, updated_at = ?
            WHERE task_id = ? AND status = 'pending'
            """,
            (dispatch_state[:64], str(error or "")[:240], updated_at, task_id),
        )
        if cur.rowcount != 1:
            conn.rollback()
            return False
        conn.commit()
        return True


def mark_scheduled_task_parked(
    task_id: str,
    *,
    occurrence_id: str,
    revision: int,
    reason: str,
    updated_at: str,
    expected_statuses: tuple[str, ...] = ("pending",),
) -> bool:
    if not expected_statuses:
        return False
    placeholders = ", ".join("?" for _ in expected_statuses)
    with _dedicated_connection() as conn:
        _ensure_scheduled_tasks_table(conn)
        conn.execute("BEGIN IMMEDIATE")
        current = read_scheduled_task_readonly(task_id, conn=conn)
        if (current is None or current["occurrence_id"] != occurrence_id
                or int(current["revision"]) != revision):
            conn.rollback()
            return False
        cur = conn.execute(
            f"""
            UPDATE scheduled_tasks
            SET status = 'parked', dispatch_state = 'parked',
                terminal_outcome = 'parked', terminal_at = ?,
                last_error = ?, updated_at = ?
            WHERE task_id = ? AND status IN ({placeholders})
            """,
            (updated_at, str(reason or "parked")[:240], updated_at, task_id, *expected_statuses),
        )
        if cur.rowcount != 1:
            conn.rollback()
            return False
        conn.commit()
        return True


def mark_scheduled_task_expired(
    task_id: str,
    *,
    occurrence_id: str,
    revision: int,
    expired_at: str,
    updated_at: str,
) -> bool:
    with _dedicated_connection() as conn:
        _ensure_scheduled_tasks_table(conn)
        conn.execute("BEGIN IMMEDIATE")
        current = read_scheduled_task_readonly(task_id, conn=conn)
        if (current is None or current["occurrence_id"] != occurrence_id
                or int(current["revision"]) != revision):
            conn.rollback()
            return False
        task = read_scheduled_task_readonly(task_id, conn=conn)
        if (
            task is None
            or task["status"] not in {"pending", "registered"}
            or not task["expires_at"]
            or task["expires_at"] > expired_at
        ):
            conn.rollback()
            return False
        cur = conn.execute(
            """
            UPDATE scheduled_tasks
            SET status = 'expired', dispatch_state = 'expired',
                terminal_outcome = 'expired', terminal_at = ?,
                last_error = 'expired', updated_at = ?
            WHERE task_id = ? AND status IN ('pending', 'registered')
            """,
            (expired_at, updated_at, task_id),
        )
        if cur.rowcount != 1:
            conn.rollback()
            return False
        conn.commit()
        return True


def update_scheduled_task_mirror_status(
    task_id: str,
    *,
    mirror_status: str,
    updated_at: str,
) -> bool:
    with _dedicated_connection() as conn:
        _ensure_scheduled_tasks_table(conn)
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            "UPDATE scheduled_tasks SET mirror_status = ?, updated_at = ? "
            "WHERE task_id = ? AND mirror_opt_in = 1",
            (str(mirror_status or "disabled")[:64], updated_at, task_id),
        )
        if cur.rowcount != 1:
            conn.rollback()
            return False
        conn.commit()
        return True


def mark_scheduled_task_fired(task_id: str, fired_at: str, updated_at: str) -> bool:
    """Fenced legacy writer: can only affect unbound legacy pending rows (revision=0)."""
    with _dedicated_connection() as conn:
        _ensure_scheduled_tasks_table(conn)
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            """
            UPDATE scheduled_tasks
            SET status = 'fired', fired_at = ?, updated_at = ?
            WHERE task_id = ? AND status = 'pending' AND revision = 0
            """,
            (fired_at, updated_at, task_id),
        )
        if cur.rowcount != 1:
            conn.rollback()
            return False
        conn.commit()
        return True


def mark_scheduled_task_cancelled(task_id: str, cancelled_at: str, updated_at: str) -> bool:
    """Fenced legacy writer: can only affect unbound legacy pending rows (revision=0)."""
    with _dedicated_connection() as conn:
        _ensure_scheduled_tasks_table(conn)
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            """
            UPDATE scheduled_tasks
            SET status = 'cancelled', dispatch_state = 'cancelled',
                terminal_outcome = 'cancelled', cancelled_at = ?, terminal_at = ?, updated_at = ?
            WHERE task_id = ? AND status = 'pending' AND revision = 0
            """,
            (cancelled_at, cancelled_at, updated_at, task_id),
        )
        if cur.rowcount != 1:
            conn.rollback()
            return False
        conn.commit()
        return True


def cancel_bound_scheduled_task(
    task_id: str,
    *,
    scope: Any,
    durable_role: str,
    cancelled_at: str,
) -> dict[str, Any]:
    """Atomically cancel a reminder within exact home/role while enforcing claim fences."""
    tid = str(task_id or "").strip()
    if not tid:
        return {"status": "error", "cancelled": False, "reason": "task_id_required", "error": "task_id is required"}

    with _dedicated_connection() as conn:
        _ensure_scheduled_tasks_table(conn)
        conn.execute("BEGIN IMMEDIATE")
        if not _verify_durable_scope_on_conn(conn, scope, durable_role):
            conn.rollback()
            return {
                "status": "denied",
                "cancelled": False,
                "reason": "unauthenticated_or_invalid_home",
                "error": "Authenticated Chat/Code home or durable role is invalid",
            }

        row = conn.execute("SELECT * FROM scheduled_tasks WHERE task_id = ?", (tid,)).fetchone()
        if row is None:
            conn.rollback()
            return {"status": "error", "cancelled": False, "reason": "not_found", "error": f"Task {tid!r} not found"}

        task = _scheduled_task_from_row(row)
        if not is_bound_reminder_row(task):
            conn.rollback()
            return {
                "status": "denied",
                "cancelled": False,
                "reason": "unbound_requires_explicit_repair",
                "error": f"Task {tid!r} is unbound and requires explicit repair",
            }

        if not _task_matches_exact_scope(task, scope, durable_role):
            conn.rollback()
            return {
                "status": "denied",
                "cancelled": False,
                "reason": "scope_mismatch",
                "error": "Cannot cancel reminder outside current authenticated home and role",
            }

        if (
            task["status"] == "accepted"
            or task["dispatch_state"] in _BLOCKING_DISPATCH_STATES
            or task["accepted_run_id"]
            or task["accepted_claim_token"]
            or int(task["accepted_claim_epoch"] or 0) > 0
            or int(task["accepted_binding_version"] or 0) > 0
        ):
            conn.rollback()
            return {
                "status": "denied",
                "cancelled": False,
                "reason": "active_run_claim",
                "error": "Cannot cancel reminder with an active or uncertain run claim",
            }

        inbox_rows, fence_err = _inspect_inbox_claim_fence(
            conn,
            owner_id=scope.owner_id,
            task_id=tid,
            occurrence_id=task["occurrence_id"],
            inbox_kilde_id=task["inbox_kilde_id"],
        )
        if fence_err:
            conn.rollback()
            return {
                "status": "denied",
                "cancelled": False,
                "reason": fence_err,
                "error": "Cannot cancel reminder while inbox claim state is unreadable or malformed",
            }
        blocked, block_reason = _has_blocking_inbox_claim(inbox_rows, cancelled_at)
        if blocked:
            conn.rollback()
            return {
                "status": "denied",
                "cancelled": False,
                "reason": block_reason,
                "error": "Cannot cancel reminder while inbox claim or execution is active or uncertain",
            }

        if task["status"] not in {"pending", "registered"}:
            conn.rollback()
            return {
                "status": "error",
                "cancelled": False,
                "reason": f"not_cancellable:{task['status']}",
                "error": f"Task {tid!r} is {task['status']}, cannot cancel",
            }

        cur = conn.execute(
            """
            UPDATE scheduled_tasks
            SET status = 'cancelled', dispatch_state = 'cancelled',
                terminal_outcome = 'cancelled', cancelled_at = ?, terminal_at = ?, updated_at = ?
            WHERE task_id = ? AND status = ? AND revision = ?
            """,
            (cancelled_at, cancelled_at, cancelled_at, tid, task["status"], task["revision"]),
        )
        if cur.rowcount != 1:
            conn.rollback()
            return {
                "status": "error",
                "cancelled": False,
                "reason": "concurrent_modification",
                "error": "Task changed concurrently",
            }

        for irow in inbox_rows:
            if (
                str(_row_get(irow, "status", "") or "") == "aaben"
                and not str(_row_get(irow, "admitted_run_id", "") or "").strip()
                and str(_row_get(irow, "admission_state", "") or "") in {"bound", "claimed", "parked"}
            ):
                conn.execute(
                    """
                    UPDATE inbox_items
                    SET status = 'drop', kraever_handling = 0, afgjort_at = ?,
                        afgjort_grund = 'reminder_cancelled',
                        admission_state = 'terminal', admission_reason = 'source_cancelled',
                        source_terminal_ack = 1, source_callback_error = '',
                        claim_token = '', claim_expires_at = '',
                        claim_epoch = claim_epoch + 1, binding_version = binding_version + 1
                    WHERE id = ? AND status = 'aaben' AND admitted_run_id = ''
                      AND claim_epoch = ? AND binding_version = ?
                    """,
                    (
                        cancelled_at,
                        irow["id"],
                        irow["claim_epoch"],
                        irow["binding_version"],
                    ),
                )

        conn.commit()
        updated = conn.execute("SELECT * FROM scheduled_tasks WHERE task_id = ?", (tid,)).fetchone()
    return {"status": "ok", "cancelled": True, "task": _scheduled_task_from_row(updated)}


def edit_bound_scheduled_task(
    task_id: str,
    *,
    scope: Any,
    durable_role: str,
    focus: str | None = None,
    run_at: str | None = None,
    expires_at: str | None = None,
    delivery_mode: str | None = None,
    due_timezone: str | None = None,
    updated_at: str,
) -> dict[str, Any]:
    """Edit a pending un-registered reminder with explicit revision/authority update."""
    tid = str(task_id or "").strip()
    if not tid:
        return {"status": "error", "reason": "task_id_required", "error": "task_id is required"}
    if delivery_mode is not None and delivery_mode not in ALLOWED_DELIVERY_MODES:
        return {
            "status": "error",
            "reason": "invalid_delivery_mode",
            "error": "delivery_mode must be 'notify_only' or 'wake_current_session'",
        }
    if run_at is not None and not _is_valid_aware_iso(run_at):
        return {
            "status": "error",
            "reason": "invalid_run_at",
            "error": "run_at must be a timezone-aware ISO8601 timestamp",
        }
    if expires_at is not None and expires_at != "" and not _is_valid_aware_iso(expires_at):
        return {
            "status": "error",
            "reason": "invalid_expires_at",
            "error": "expires_at must be a timezone-aware ISO8601 timestamp",
        }

    with _dedicated_connection() as conn:
        _ensure_scheduled_tasks_table(conn)
        conn.execute("BEGIN IMMEDIATE")
        if not _verify_durable_scope_on_conn(conn, scope, durable_role):
            conn.rollback()
            return {
                "status": "denied",
                "reason": "unauthenticated_or_invalid_home",
                "error": "Authenticated Chat/Code home or durable role is invalid",
            }

        row = conn.execute("SELECT * FROM scheduled_tasks WHERE task_id = ?", (tid,)).fetchone()
        if row is None:
            conn.rollback()
            return {"status": "error", "reason": "not_found", "error": f"Task {tid!r} not found"}

        task = _scheduled_task_from_row(row)
        if not is_bound_reminder_row(task):
            conn.rollback()
            return {
                "status": "error",
                "reason": "unbound_requires_explicit_repair",
                "error": f"Task {tid!r} is unbound; explicit repair is required before editing",
            }

        if not _task_matches_exact_scope(task, scope, durable_role):
            conn.rollback()
            return {
                "status": "denied",
                "reason": "scope_mismatch",
                "error": "Cannot edit reminder outside current authenticated home and role",
            }

        if (
            task["status"] == "accepted"
            or task["dispatch_state"] in _BLOCKING_DISPATCH_STATES
            or task["accepted_run_id"]
            or task["accepted_claim_token"]
            or int(task["accepted_claim_epoch"] or 0) > 0
            or int(task["accepted_binding_version"] or 0) > 0
        ):
            conn.rollback()
            return {
                "status": "denied",
                "reason": "active_run_claim",
                "error": "Cannot edit reminder with an active or uncertain run claim",
            }

        inbox_rows, fence_err = _inspect_inbox_claim_fence(
            conn,
            owner_id=scope.owner_id,
            task_id=tid,
            occurrence_id=task["occurrence_id"],
            inbox_kilde_id=task["inbox_kilde_id"],
        )
        if fence_err:
            conn.rollback()
            return {
                "status": "denied",
                "reason": fence_err,
                "error": "Cannot edit reminder while inbox claim state is unreadable or malformed",
            }
        blocked, block_reason = _has_blocking_inbox_claim(inbox_rows, updated_at)
        if blocked:
            conn.rollback()
            return {
                "status": "denied",
                "reason": block_reason,
                "error": "Cannot edit reminder while inbox claim or execution is active or uncertain",
            }
        if task["status"] == "registered" or any(
            str(_row_get(r, "status", "") or "") == "aaben" for r in inbox_rows
        ):
            conn.rollback()
            return {
                "status": "error",
                "reason": "unsupported_edit_after_registration",
                "error": "Reminder is already registered in inbox; cancel and reschedule instead of invalidating binding",
            }

        if task["status"] != "pending":
            conn.rollback()
            return {
                "status": "error",
                "reason": f"not_editable:{task['status']}",
                "error": f"Task {tid!r} is {task['status']}, cannot edit",
            }

        new_revision = int(task["revision"]) + 1
        new_occurrence_id = f"rem:{tid}:r{new_revision}"
        new_authority_ref = f"reminder:{tid}:rev:{new_revision}:{uuid4().hex[:8]}"
        base_lineage = str(task["lineage"] or f"reminder:{tid}")
        new_lineage = f"{base_lineage}|r{new_revision}"[-240:]

        new_focus = focus if focus is not None else task["focus"]
        new_run_at = run_at if run_at is not None else task["run_at"]
        new_expires_at = expires_at if expires_at is not None else task["expires_at"]
        if not _is_valid_aware_iso(new_run_at):
            conn.rollback()
            return {"status": "error", "reason": "invalid_run_at", "error": "run_at must be timezone-aware ISO8601"}
        if new_expires_at:
            if not _is_valid_aware_iso(new_expires_at) or datetime.fromisoformat(new_expires_at) <= datetime.fromisoformat(new_run_at):
                conn.rollback()
                return {"status": "error", "reason": "invalid_expires_at", "error": "expires_at must be after run_at"}
        new_delivery_mode = delivery_mode if delivery_mode is not None else task["delivery_mode"]
        new_due_tz = due_timezone if due_timezone is not None else task["due_timezone"]

        cur = conn.execute(
            """
            UPDATE scheduled_tasks
            SET focus = ?, run_at = ?, expires_at = ?, delivery_mode = ?, due_timezone = ?,
                revision = ?, occurrence_id = ?, authority_ref = ?, lineage = ?,
                dispatch_state = 'pending', last_error = '', inbox_kilde_id = '', updated_at = ?
            WHERE task_id = ? AND status = 'pending' AND revision = ?
            """,
            (
                new_focus,
                new_run_at,
                new_expires_at,
                new_delivery_mode,
                new_due_tz,
                new_revision,
                new_occurrence_id,
                new_authority_ref,
                new_lineage,
                updated_at,
                tid,
                task["revision"],
            ),
        )
        if cur.rowcount != 1:
            conn.rollback()
            return {
                "status": "error",
                "reason": "concurrent_modification",
                "error": "Update failed — task changed concurrently",
            }
        conn.commit()
        updated = conn.execute("SELECT * FROM scheduled_tasks WHERE task_id = ?", (tid,)).fetchone()
    return {"status": "ok", "task": _scheduled_task_from_row(updated)}


def update_scheduled_task(
    task_id: str,
    *,
    focus: str | None = None,
    run_at: str | None = None,
    updated_at: str,
) -> dict[str, Any] | None:
    """Legacy compatibility wrapper — delegates to verified scoped revision edit."""
    from core.runtime.db_inbox_decisions import capture_verified_decision_scope

    scope, durable_role = capture_verified_decision_scope()
    if scope is None:
        return None
    res = edit_bound_scheduled_task(
        task_id,
        scope=scope,
        durable_role=durable_role,
        focus=focus,
        run_at=run_at,
        updated_at=updated_at,
    )
    return res.get("task") if res.get("status") == "ok" else None


def list_scheduled_tasks_for_scope(
    scope: Any,
    *,
    limit: int = 50,
    status: str | None = None,
    statuses: tuple[str, ...] | None = None,
) -> list[dict[str, Any]]:
    """List bound scheduled tasks strictly for one exact verified Chat/Code home."""
    if scope is None:
        return []
    bounded_limit = max(1, min(500, int(limit)))
    where = [
        "owner_id = ?",
        "domain = ?",
        "session_id = ?",
        "workspace = ?",
        "workspace_kind = ?",
        "workspace_root = ?",
        "revision >= 1",
    ]
    params: list[object] = [
        scope.owner_id,
        scope.domain,
        scope.session_id,
        scope.workspace,
        scope.workspace_kind,
        scope.workspace_root,
    ]
    if statuses:
        placeholders = ", ".join("?" for _ in statuses)
        where.append(f"status IN ({placeholders})")
        params.extend(statuses)
    elif status:
        where.append("status = ?")
        params.append(status)

    with _dedicated_connection() as conn:
        _ensure_scheduled_tasks_table(conn)
        rows = conn.execute(
            f"SELECT * FROM scheduled_tasks WHERE {' AND '.join(where)} ORDER BY run_at DESC LIMIT ?",
            (*params, bounded_limit),
        ).fetchall()
    return [_scheduled_task_from_row(r) for r in rows]


def count_scheduled_tasks_for_scope(scope: Any, status: str | None = None) -> int:
    if scope is None:
        return 0
    where = [
        "owner_id = ?",
        "domain = ?",
        "session_id = ?",
        "workspace = ?",
        "workspace_kind = ?",
        "workspace_root = ?",
        "revision >= 1",
    ]
    params: list[object] = [
        scope.owner_id,
        scope.domain,
        scope.session_id,
        scope.workspace,
        scope.workspace_kind,
        scope.workspace_root,
    ]
    if status:
        where.append("status = ?")
        params.append(status)
    with _dedicated_connection() as conn:
        _ensure_scheduled_tasks_table(conn)
        row = conn.execute(
            f"SELECT COUNT(*) FROM scheduled_tasks WHERE {' AND '.join(where)}",
            params,
        ).fetchone()
    return int(row[0]) if row else 0


def list_scheduled_tasks(limit: int = 20, status: str | None = None) -> list[dict[str, Any]]:
    """List scheduled tasks strictly scoped to the verified current Chat/Code home.

    Fails closed (returns empty list) when unauthenticated or scope invalid.
    Never leaks legacy unbound rows or other sessions/owners.
    """
    from core.runtime.db_inbox_decisions import capture_verified_decision_scope

    scope, _role = capture_verified_decision_scope()
    if scope is None:
        return []
    return list_scheduled_tasks_for_scope(scope, limit=limit, status=status)


def count_scheduled_tasks(status: str | None = None) -> int:
    """Count scheduled tasks, optionally filtered by status. Observability helper."""
    with _dedicated_connection() as conn:
        _ensure_scheduled_tasks_table(conn)
        if status:
            row = conn.execute(
                "SELECT COUNT(*) FROM scheduled_tasks WHERE status = ?", (status,)
            ).fetchone()
        else:
            row = conn.execute("SELECT COUNT(*) FROM scheduled_tasks").fetchone()
    return int(row[0]) if row else 0
