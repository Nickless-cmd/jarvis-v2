"""Server-owned inbox source adapter for scheduled reminders (M2/M3).

Strict lock and authority discipline:
- resolve_authority / wake_gate / build_execution_prompt use pure SELECT on a
  dedicated ClosingConnection (zero DDL, zero writes, no db_core.connect reuse).
- source_event and source_decision serialize mutations on a dedicated
  ClosingConnection with BEGIN IMMEDIATE and never hold a SQLite writer lock
  across external I/O.
- Unbound, revoked, cancelled, expired, wrong-home, or role-mismatched records
  fail closed; uncertain terminal outcomes park in needs_reconcile.
"""
from __future__ import annotations

import inspect
import json
import logging
import sqlite3
from datetime import UTC, datetime
from typing import Any, Callable

from core.runtime import db_scheduled_tasks as db_st
from core.services import inbox_binding as binding
from core.services.inbox_binding import InboxScope, SourceAuthority

logger = logging.getLogger(__name__)

SOURCE_KIND = "reminder"
DELIVERY_NOTIFY_ONLY = "notify_only"
DELIVERY_WAKE_SESSION = "wake_current_session"
ACTIVE_TASK_STATUSES = frozenset({"pending", "registered", "accepted", "notify_inflight", "needs_reconcile"})
PRE_WAKE_TASK_STATUSES = frozenset({"pending", "registered"})
TERMINAL_RUN_STATUSES = frozenset({"completed", "failed", "interrupted"})
BLOCKING_DISPATCH_STATES = frozenset({"accepted", "needs_reconcile", "uncertain", "notify_inflight"})

COMPLETED_REASONS = frozenset({"completed", "run_completed", "succeeded", "done", "ok"})
INTERRUPTED_REASONS = frozenset({
    "interrupted", "run_interrupted", "aborted", "stopped",
    "cancelled", "run_cancelled", "timeout",
})
FAILED_REASONS = frozenset({"failed", "run_failed", "error"})
COMPLETED_INBOX_STATUSES = frozenset({"done", "afsluttet", "udfoert"})
FAILED_INBOX_STATUSES = frozenset({"drop", "droppet", "fejl", "failed", "annulleret"})


def ensure_reminder_authority_registered() -> None:
    """Ensure reminder resolver is discoverable without shadowing BUILTINS wake_gate."""
    try:
        from core.services import inbox_source_adapters
        if inbox_source_adapters.resolver(SOURCE_KIND) is resolve_authority:
            return
    except Exception:  # self-safe: resolver-registrering er best-effort; fejl ignoreres og fallback-registrering nedenfor tager over
        pass
    if binding._resolvers.get(SOURCE_KIND) is resolve_authority:
        return
    binding.register_source_authority(SOURCE_KIND, resolve_authority)


def _parse_iso_utc(raw: str) -> datetime | None:
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:  # self-safe: ugyldig tid/værdi i kilden → tomt svar (None) – aldrig et gæt
        return None
    if dt.tzinfo is None:
        return None
    return dt.astimezone(UTC)


def _is_expired(expires_at: str, now: datetime | None = None) -> bool:
    text = str(expires_at or "").strip()
    if not text:
        return False
    stamp = _parse_iso_utc(text)
    if stamp is None:
        return True
    return stamp <= (now or datetime.now(UTC))


def authority_from_task(
    task: dict[str, Any],
    occurrence_id: str,
    *,
    conn: sqlite3.Connection | None = None,
) -> SourceAuthority | None:
    """Reconstruct immutable SourceAuthority purely from durable scheduled_tasks fields."""
    if not db_st.is_bound_reminder_row(task):
        return None
    task_id = str(task.get("task_id") or "").strip()
    stored_occ = str(task.get("occurrence_id") or "").strip()
    if stored_occ != str(occurrence_id or "").strip():
        return None

    owner_id = str(task.get("owner_id") or "").strip()
    if binding.canonical_owner(owner_id) != owner_id:
        return None

    scope = InboxScope(
        owner_id=owner_id,
        domain=str(task["domain"]),
        session_id=str(task["session_id"]),
        workspace=str(task["workspace"]),
        workspace_kind=str(task.get("workspace_kind") or ""),
        workspace_root=str(task.get("workspace_root") or ""),
    )
    durable_role = str(task.get("role") or "").strip().lower()
    if conn is not None:
        if not db_st._verify_durable_scope_on_conn(conn, scope, durable_role):
            return None
    else:
        with db_st._dedicated_connection() as check_conn:
            if not db_st._verify_durable_scope_on_conn(check_conn, scope, durable_role):
                return None

    status = str(task.get("status") or "").strip().lower()
    if status == "revoked":
        return None
    cancelled_at = str(task.get("cancelled_at") or "").strip()
    active = status in ACTIVE_TASK_STATUSES and not cancelled_at

    return SourceAuthority(
        scope=scope,
        source_kind=SOURCE_KIND,
        source_id=task_id,
        occurrence_id=stored_occ,
        authority_ref=str(task["authority_ref"]),
        revision=int(task["revision"]),
        wake_allowed=(str(task["delivery_mode"]) == DELIVERY_WAKE_SESSION),
        active=active,
        due_at=str(task["run_at"]),
        expires_at=str(task.get("expires_at") or ""),
        lineage=str(task["lineage"]),
    )


def resolve_authority(source_id: str, occurrence_id: str) -> SourceAuthority | None:
    """Pure SELECT resolver for reminder authority. Zero DDL, zero writes."""
    task_id = str(source_id or "").strip()
    occ = str(occurrence_id or "").strip()
    if not task_id or not occ:
        return None
    try:
        with db_st._dedicated_connection() as conn:
            task = db_st.read_scheduled_task_readonly(task_id, conn=conn)
            if task is None:
                return None
            return authority_from_task(task, occ, conn=conn)
    except sqlite3.Error:  # self-safe: canonical tabel/DB er ikke læsbar → tomt svar (None) – aldrig et gæt
        return None
    except Exception:  # self-safe: uventet fejl ved opslag → tomt svar (None) – aldrig et gæt
        return None


def wake_gate(auth: SourceAuthority) -> tuple[bool, str]:
    """Fail-closed pre-wake source gate using pure SELECT."""
    if not isinstance(auth, SourceAuthority) or auth.source_kind != SOURCE_KIND:
        return False, "source_mismatch"
    if auth.wake_allowed is not True:
        return False, "notify_only"
    try:
        with db_st._dedicated_connection() as conn:
            task = db_st.read_scheduled_task_readonly(auth.source_id, conn=conn)
            if task is None:
                return False, "unbound"
            if str(task.get("occurrence_id") or "") != auth.occurrence_id or int(task.get("revision") or 0) != auth.revision:
                return False, "authority_changed"
            if str(task.get("cancelled_at") or "").strip():
                return False, "inactive_authority"
            status = str(task.get("status") or "").strip().lower()
            if status not in PRE_WAKE_TASK_STATUSES:
                return False, "inactive_authority"
            dispatch_state = str(task.get("dispatch_state") or "").strip().lower()
            if dispatch_state in BLOCKING_DISPATCH_STATES:
                return False, f"dispatch_{dispatch_state}"
            if str(task.get("accepted_run_id") or "").strip() or str(task.get("accepted_claim_token") or "").strip():
                return False, "already_admitted"
            if _is_expired(str(task.get("expires_at") or "")):
                return False, "expired"
            return True, "ok"
    except Exception:  # self-safe: uventet fejl ved opslag → afvises (False) – fail-closed
        return False, "authority_unavailable"


def canonical_registration_text(task: dict[str, Any]) -> str:
    """Immutable canonical registration text for wake_gateway dedup stability."""
    task_id = str(task.get("task_id") or "").strip()
    occ = str(task.get("occurrence_id") or "").strip()
    rev = int(task.get("revision") or 0)
    due_at = str(task.get("run_at") or "").strip()
    focus = str(task.get("focus") or "").strip()
    if not task_id or not occ or rev < 1 or not due_at or not focus:
        raise ValueError("bound reminder fields are required for canonical registration text")
    return f"[reminder:{task_id}:{occ}:r{rev}:due={due_at}] {focus}"


def deliver_notify_only_reminder(
    authority: SourceAuthority,
    task: dict[str, Any],
    *,
    transport: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Deliver notify_only reminder to exact verified user client; never admits/wakes.

    Returns structured outcome in {'delivered', 'definite_no_effect', 'uncertain'}.
    Timeouts, exceptions, and ambiguous responses are classified 'uncertain'.
    """
    if not isinstance(authority, SourceAuthority) or authority.source_kind != SOURCE_KIND:
        return {"outcome": "definite_no_effect", "delivered": False, "definite_no_effect": True, "reason": "source_mismatch"}
    if authority.wake_allowed is not False or not authority.active:
        return {"outcome": "definite_no_effect", "delivered": False, "definite_no_effect": True, "reason": "invalid_notify_authority"}
    if not binding.validate_scope(authority.scope):
        return {"outcome": "definite_no_effect", "delivered": False, "definite_no_effect": True, "reason": "invalid_scope"}
    if _is_expired(authority.expires_at):
        return {"outcome": "definite_no_effect", "delivered": False, "definite_no_effect": True, "reason": "expired"}

    focus = str(task.get("focus") or "").strip()
    if not focus:
        return {"outcome": "definite_no_effect", "delivered": False, "definite_no_effect": True, "reason": "focus_required"}
    message = f"[reminder] {focus}"

    try:
        if transport is not None:
            sig = inspect.signature(transport)
            params = sig.parameters
            accepts_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
            kwargs: dict[str, Any] = {}
            for key, val in (
                ("owner_id", authority.scope.owner_id),
                ("session_id", authority.scope.session_id),
                ("domain", authority.scope.domain),
                ("workspace", authority.scope.workspace),
                ("task_id", authority.source_id),
                ("occurrence_id", authority.occurrence_id),
                ("source", "reminder-notify-only"),
            ):
                if accepts_kw or key in params:
                    kwargs[key] = val
            result = transport(message, **kwargs)
            if isinstance(result, dict) and result.get("delivered") is True:
                return {"outcome": "delivered", "delivered": True, "via": str(result.get("via") or "client"), "result": result}
            err = str((result or {}).get("error") or (result or {}).get("reason") or "transport_failed") if isinstance(result, dict) else "invalid_transport_response"
            if isinstance(result, dict) and result.get("definite_no_effect") is True:
                return {"outcome": "definite_no_effect", "delivered": False, "definite_no_effect": True, "reason": err}
            return {"outcome": "uncertain", "delivered": False, "definite_no_effect": False, "reason": err}

        from core.services.notification_bridge import delivery_confirmed, send_session_notification

        sig = inspect.signature(send_session_notification)
        params = sig.parameters
        accepts_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
        kwargs = {"source": "reminder-notify-only"}
        for key, val in (
            ("session_id", authority.scope.session_id),
            ("user_id", authority.scope.owner_id),
            ("owner_id", authority.scope.owner_id),
            ("workspace_name", authority.scope.workspace),
            ("dedupe_key", f"reminder:{authority.source_id}:{authority.occurrence_id}"),
        ):
            if accepts_kw or key in params:
                kwargs[key] = val
        if "session_id" not in kwargs or "user_id" not in kwargs:
            return {
                "outcome": "definite_no_effect",
                "delivered": False,
                "definite_no_effect": True,
                "reason": "exact_client_targeting_unavailable",
            }
        result = send_session_notification(message, **kwargs)
        if isinstance(result, dict) and result.get("delivered") is not False and delivery_confirmed(result) and result.get("session_id") == authority.scope.session_id:
            return {"outcome": "delivered", "delivered": True, "via": str(result.get("via") or "client"), "result": result}
        err = str((result or {}).get("error") or (result or {}).get("reason") or "transport_failed") if isinstance(result, dict) else "transport_failed"
        if isinstance(result, dict) and result.get("definite_no_effect") is True:
            return {"outcome": "definite_no_effect", "delivered": False, "definite_no_effect": True, "reason": err}
        return {"outcome": "uncertain", "delivered": False, "definite_no_effect": False, "reason": err}
    except Exception as exc:  # self-safe: transportfejl → 'uncertain' (aldrig 'delivered'), fejltypen bevares i reason
        return {
            "outcome": "uncertain",
            "delivered": False,
            "definite_no_effect": False,
            "reason": f"transport_error:{type(exc).__name__}",
        }


def build_execution_prompt(post: dict[str, Any]) -> str | None:
    """Build fresh execution prompt ONLY after exact source authorization."""
    try:
        expected = binding.authority_from_dict(post.get("binding") or {})
    except (TypeError, ValueError, KeyError):  # self-safe: malformet binding/metadata → tomt svar (None) – aldrig et gæt
        return None
    if expected.source_kind != SOURCE_KIND or expected.wake_allowed is not True:
        return None
    if (
        str(post.get("bruger_id") or "") != expected.scope.owner_id
        or str(post.get("session_id") or "") != expected.scope.session_id
    ):
        return None

    decision = binding.evaluate_authority(
        SOURCE_KIND,
        expected.source_id,
        expected.occurrence_id,
        expected=expected,
        action="read",
    )
    if not decision.allowed or decision.authority != expected:
        return None
    now = datetime.now(UTC)
    due_dt = _parse_iso_utc(expected.due_at)
    if due_dt is None or due_dt > now or _is_expired(expected.expires_at, now):
        return None

    task = db_st.read_scheduled_task_readonly(expected.source_id)
    if task is None:
        return None
    status = str(task.get("status") or "").strip().lower()
    dispatch_state = str(task.get("dispatch_state") or "").strip().lower()
    if status not in ACTIVE_TASK_STATUSES or dispatch_state in {"needs_reconcile", "uncertain"}:
        return None
    post_run = str(post.get("admitted_run_id") or "").strip()
    row_run = str(task.get("accepted_run_id") or "").strip()
    if status == "accepted" and (not post_run or row_run != post_run):
        return None

    focus = str(task.get("focus") or "").strip()
    if not focus:
        return None
    return (
        f"[SCHEDULED REMINDER — task_id={expected.source_id} "
        f"occurrence={expected.occurrence_id} home={expected.scope.domain}]\n"
        f"Due: {expected.due_at}\n"
        f"Focus: {focus}\n\n"
        "Execute this reminder within the current authorized session scope "
        "and report the concise outcome."
    )


def view_reader(
    scope: InboxScope | None,
    *,
    limit: int | None = 50,
    offset: int = 0,
    include_terminal: bool = False,
) -> dict[str, Any]:
    """Pure-SELECT scoped reminder collector matching M1/M4 ok|partial|unknown contract."""
    if scope is None or not binding.validate_scope(scope):
        return {
            "status": "unknown",
            "reason": "invalid_scope",
            "items": [],
            "total": None,
            "known_total": 0,
            "unresolved": 0,
            "count_exact": False,
        }
    try:
        with db_st._dedicated_connection() as conn:
            if include_terminal:
                rows = conn.execute(
                    "SELECT * FROM scheduled_tasks "
                    "WHERE owner_id = ? AND domain = ? AND session_id = ? "
                    "AND workspace = ? AND workspace_kind = ? AND workspace_root = ? "
                    "AND revision >= 1 ORDER BY run_at ASC, id ASC",
                    (
                        scope.owner_id, scope.domain, scope.session_id,
                        scope.workspace, scope.workspace_kind, scope.workspace_root,
                    ),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM scheduled_tasks "
                    "WHERE owner_id = ? AND domain = ? AND session_id = ? "
                    "AND workspace = ? AND workspace_kind = ? AND workspace_root = ? "
                    "AND revision >= 1 AND status IN ('pending', 'registered', 'accepted', 'notify_inflight', 'needs_reconcile') "
                    "ORDER BY run_at ASC, id ASC",
                    (
                        scope.owner_id, scope.domain, scope.session_id,
                        scope.workspace, scope.workspace_kind, scope.workspace_root,
                    ),
                ).fetchall()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            return {
                "status": "ok",
                "items": [],
                "total": 0,
                "known_total": 0,
                "unresolved": 0,
                "count_exact": True,
            }
        return {
            "status": "unknown",
            "reason": "storage_unavailable",
            "items": [],
            "total": None,
            "known_total": 0,
            "unresolved": 0,
            "count_exact": False,
        }
    except Exception:  # self-safe: lager utilgængeligt → status 'unknown' (storage_unavailable), aldrig et gæt på tal
        return {
            "status": "unknown",
            "reason": "storage_unavailable",
            "items": [],
            "total": None,
            "known_total": 0,
            "unresolved": 0,
            "count_exact": False,
        }

    selected: list[dict[str, Any]] = []
    unresolved = 0
    for raw in rows:
        task = db_st._scheduled_task_from_row(raw)
        if not db_st.is_bound_reminder_row(task):
            unresolved += 1
            continue
        if include_terminal and task["status"] not in ACTIVE_TASK_STATUSES:
            auth = resolve_authority(task["task_id"], task["occurrence_id"])
            if auth is None or auth.scope != scope:
                unresolved += 1
                continue
        else:
            decision = binding.evaluate_authority(
                SOURCE_KIND, task["task_id"], task["occurrence_id"], action="read",
            )
            if not decision.allowed or decision.authority is None or decision.authority.scope != scope:
                if (task["status"] in {"notify_inflight", "needs_reconcile"}
                        or task["dispatch_state"] in BLOCKING_DISPATCH_STATES
                        or decision.reason in {
                    "authority_unavailable", "unbound", "unknown_source",
                    "invalid_time", "binding_mismatch", "authority_changed",
                    "source_mismatch",
                }):
                    unresolved += 1
                continue
        selected.append({
            "source_kind": SOURCE_KIND,
            "task_id": task["task_id"],
            "occurrence_id": task["occurrence_id"],
            "authority_ref": task["authority_ref"],
            "revision": task["revision"],
            "focus": task["focus"],
            "due_at": task["run_at"],
            "due_timezone": task["due_timezone"],
            "expires_at": task["expires_at"],
            "delivery_mode": task["delivery_mode"],
            "wake_allowed": task["wake_allowed"],
            "status": task["status"],
            "dispatch_state": task["dispatch_state"],
            "inbox_kilde_id": task["inbox_kilde_id"],
            "accepted_run_id": task["accepted_run_id"],
            "terminal_outcome": task["terminal_outcome"],
            "mirror_opt_in": task["mirror_opt_in"],
            "mirror_status": task["mirror_status"],
        })

    start = max(0, int(offset))
    sliced = selected[start:] if limit is None else selected[start:start + max(0, min(500, int(limit)))]
    return {
        "status": "partial" if unresolved else "ok",
        "items": sliced,
        "total": None if unresolved else len(selected),
        "known_total": len(selected),
        "unresolved": unresolved,
        "count_exact": not unresolved,
    }


def _classify_canonical_terminal_outcome(irow: sqlite3.Row) -> str:
    """Classify terminal outcome strictly from canonical inbox_items row under TX."""
    grund = str(db_st._row_get(irow, "afgjort_grund", "") or "").strip().lower()
    reason = str(db_st._row_get(irow, "admission_reason", "") or "").strip().lower()
    inbox_status = str(db_st._row_get(irow, "status", "") or "").strip().lower()

    if grund in INTERRUPTED_REASONS or reason in INTERRUPTED_REASONS:
        return "interrupted"
    if grund in FAILED_REASONS or reason in FAILED_REASONS or inbox_status in {"fejlet", "fejl", "failed"}:
        return "failed"
    if inbox_status in {"drop", "droppet", "annulleret"}:
        return "interrupted"
    if grund in COMPLETED_REASONS and inbox_status in COMPLETED_INBOX_STATUSES:
        return "completed"
    if not grund and inbox_status in COMPLETED_INBOX_STATUSES and (not reason or reason in COMPLETED_REASONS):
        return "completed"
    return "uncertain"


def _verify_canonical_inbox_claim(
    conn: sqlite3.Connection,
    *,
    expected: SourceAuthority,
    kilde_id: str,
    claim_token: str,
    claim_epoch: int,
    binding_version: int,
    run_id: str,
    event: str,
) -> sqlite3.Row | None:
    """SELECT exact current inbox_items row under writer TX and verify claim/binding."""
    try:
        irow = conn.execute(
            "SELECT * FROM inbox_items WHERE bruger_id = ? AND kilde_id = ?",
            (expected.scope.owner_id, kilde_id),
        ).fetchone()
    except sqlite3.Error:  # self-safe: canonical tabel/DB er ikke læsbar → tomt svar (None) – aldrig et gæt
        return None
    if irow is None:
        return None
    try:
        raw_binding = json.loads(str(db_st._row_get(irow, "binding_json", "{}") or "{}"))
        canonical_auth = binding.authority_from_dict(raw_binding)
    except (TypeError, ValueError, KeyError):  # self-safe: malformet binding/metadata → tomt svar (None) – aldrig et gæt
        return None
    if canonical_auth != expected:
        return None
    if (
        str(db_st._row_get(irow, "bruger_id", "") or "") != expected.scope.owner_id
        or str(db_st._row_get(irow, "session_id", "") or "") != expected.scope.session_id
        or str(db_st._row_get(irow, "claim_token", "") or "") != claim_token
        or int(db_st._row_get(irow, "claim_epoch", 0) or 0) != claim_epoch
        or int(db_st._row_get(irow, "binding_version", 0) or 0) != binding_version
        or str(db_st._row_get(irow, "admitted_run_id", "") or "") != run_id
    ):
        return None
    adm_state = str(db_st._row_get(irow, "admission_state", "") or "").strip()
    if event == "accepted":
        if adm_state not in {"accepting", "accepted", "terminal"}:
            return None
    else:
        if adm_state != "terminal" or int(db_st._row_get(irow, "source_accepted_ack", 0) or 0) != 1:
            return None
    return irow


def source_event(post: dict[str, Any], event: str) -> bool:
    """Serialized accepted/terminal receipt handler verified against canonical inbox_items under TX."""
    if event not in {"accepted", "terminal"}:
        return False
    try:
        expected = binding.authority_from_dict(post.get("binding") or {})
    except (TypeError, ValueError, KeyError):  # self-safe: malformet binding/metadata → afvises (False) – fail-closed
        return False
    if expected.source_kind != SOURCE_KIND or expected.wake_allowed is not True:
        return False
    if (str(post.get("bruger_id") or "") != expected.scope.owner_id
            or str(post.get("session_id") or "") != expected.scope.session_id):
        return False

    kilde_id = str(post.get("kilde_id") or "").strip()
    claim_token = str(post.get("claim_token") or "").strip()
    run_id = str(post.get("admitted_run_id") or "").strip()
    raw_epoch = post.get("claim_epoch")
    raw_bver = post.get("binding_version")
    if isinstance(raw_epoch, bool) or isinstance(raw_bver, bool):
        return False
    try:
        claim_epoch = int(raw_epoch or 0)
        binding_version = int(raw_bver or 0)
    except (TypeError, ValueError):  # self-safe: malformet binding/metadata → afvises (False) – fail-closed
        return False
    if not kilde_id or not claim_token or not run_id or claim_epoch < 1 or binding_version < 1:
        return False

    receipt_key = f"{event}:{claim_token}:{claim_epoch}:{binding_version}:{run_id}"
    now = datetime.now(UTC)
    now_iso = now.isoformat()

    with db_st._dedicated_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        irow = _verify_canonical_inbox_claim(
            conn,
            expected=expected,
            kilde_id=kilde_id,
            claim_token=claim_token,
            claim_epoch=claim_epoch,
            binding_version=binding_version,
            run_id=run_id,
            event=event,
        )
        if irow is None:
            conn.rollback()
            return False

        task = db_st.read_scheduled_task_readonly(expected.source_id, conn=conn)
        if task is None:
            conn.rollback()
            return False
        if task["inbox_kilde_id"] and task["inbox_kilde_id"] != kilde_id:
            conn.rollback()
            return False

        receipts = list(task.get("inbox_receipts") or [])
        same_claim = (
            task["accepted_claim_token"] == claim_token
            and int(task["accepted_claim_epoch"]) == claim_epoch
            and int(task["accepted_binding_version"]) == binding_version
            and task["accepted_run_id"] == run_id
        )
        fresh_scope_ok = (
            db_st.is_bound_reminder_row(task)
            and db_st._verify_durable_scope_on_conn(conn, expected.scope, str(task.get("role") or ""))
        )
        current = authority_from_task(task, expected.occurrence_id, conn=conn)
        live_auth_ok = (
            current is not None
            and current == expected
            and current.active
            and current.wake_allowed
            and not str(task.get("cancelled_at") or "").strip()
        )

        if receipt_key in receipts and same_claim:
            conn.rollback()
            if not fresh_scope_ok:
                return False
            if event == "accepted":
                return not str(task.get("cancelled_at") or "").strip()
            return task["status"] in TERMINAL_RUN_STATUSES

        status = str(task.get("status") or "").strip().lower()
        dispatch_state = str(task.get("dispatch_state") or "").strip().lower()

        if event == "accepted":
            if not live_auth_ok or _is_expired(expected.expires_at, now):
                conn.rollback()
                return False
            if status not in PRE_WAKE_TASK_STATUSES:
                conn.rollback()
                return False
            if dispatch_state in BLOCKING_DISPATCH_STATES:
                conn.rollback()
                return False
            if (
                task["accepted_run_id"]
                or task["accepted_claim_token"]
                or int(task["accepted_claim_epoch"]) > 0
                or int(task["accepted_binding_version"]) > 0
            ):
                conn.rollback()
                return False
            receipts.append(receipt_key)
            cur = conn.execute(
                "UPDATE scheduled_tasks SET status='accepted', dispatch_state='accepted', "
                "inbox_kilde_id=CASE WHEN inbox_kilde_id='' THEN ? ELSE inbox_kilde_id END, "
                "accepted_run_id=?, accepted_claim_token=?, accepted_claim_epoch=?, "
                "accepted_binding_version=?, accepted_at=?, last_error='', "
                "inbox_receipts=?, updated_at=? "
                "WHERE task_id=? AND status IN ('pending','registered') "
                "AND occurrence_id=? AND revision=? "
                "AND accepted_run_id='' AND accepted_claim_token=''",
                (
                    kilde_id, run_id, claim_token, claim_epoch, binding_version,
                    now_iso, json.dumps(receipts), now_iso,
                    expected.source_id, expected.occurrence_id, expected.revision,
                ),
            )
            if cur.rowcount != 1:
                conn.rollback()
                return False
            conn.commit()
            return True

        accepted_receipt = f"accepted:{claim_token}:{claim_epoch}:{binding_version}:{run_id}"
        if status != "accepted" or not same_claim or accepted_receipt not in receipts:
            conn.rollback()
            return False
        outcome = _classify_canonical_terminal_outcome(irow)
        if not live_auth_ok:
            conn.execute(
                "UPDATE scheduled_tasks SET dispatch_state='needs_reconcile', "
                "last_error=?, updated_at=? "
                "WHERE task_id=? AND status='accepted' AND occurrence_id=? AND revision=? "
                "AND accepted_run_id=? AND accepted_claim_token=? "
                "AND accepted_claim_epoch=? AND accepted_binding_version=?",
                (
                    f"terminal_after_revoke:{outcome}"[:240], now_iso,
                    expected.source_id, expected.occurrence_id, expected.revision,
                    run_id, claim_token, claim_epoch, binding_version,
                ),
            )
            conn.commit()
            return False
        if outcome == "uncertain":
            conn.execute(
                "UPDATE scheduled_tasks SET dispatch_state='needs_reconcile', "
                "last_error='uncertain_terminal_outcome', updated_at=? "
                "WHERE task_id=? AND status='accepted' AND occurrence_id=? AND revision=? "
                "AND accepted_run_id=? AND accepted_claim_token=? "
                "AND accepted_claim_epoch=? AND accepted_binding_version=?",
                (
                    now_iso, expected.source_id, expected.occurrence_id, expected.revision,
                    run_id, claim_token, claim_epoch, binding_version,
                ),
            )
            conn.commit()
            return False

        receipts.append(receipt_key)
        if outcome == "completed":
            cur = conn.execute(
                "UPDATE scheduled_tasks SET status='completed', dispatch_state='completed', "
                "fired_at=?, terminal_outcome='completed', terminal_at=?, "
                "last_error='', inbox_receipts=?, updated_at=? "
                "WHERE task_id=? AND status='accepted' AND occurrence_id=? AND revision=? "
                "AND accepted_run_id=? AND accepted_claim_token=? "
                "AND accepted_claim_epoch=? AND accepted_binding_version=?",
                (
                    now_iso, now_iso, json.dumps(receipts), now_iso,
                    expected.source_id, expected.occurrence_id, expected.revision,
                    run_id, claim_token, claim_epoch, binding_version,
                ),
            )
        else:
            cur = conn.execute(
                "UPDATE scheduled_tasks SET status=?, dispatch_state=?, "
                "terminal_outcome=?, terminal_at=?, last_error=?, "
                "inbox_receipts=?, updated_at=? "
                "WHERE task_id=? AND status='accepted' AND occurrence_id=? AND revision=? "
                "AND accepted_run_id=? AND accepted_claim_token=? "
                "AND accepted_claim_epoch=? AND accepted_binding_version=?",
                (
                    outcome, outcome, outcome, now_iso, outcome,
                    json.dumps(receipts), now_iso,
                    expected.source_id, expected.occurrence_id, expected.revision,
                    run_id, claim_token, claim_epoch, binding_version,
                ),
            )
        if cur.rowcount != 1:
            conn.rollback()
            return False
        conn.commit()
        return True


def _reject(reason: str, error: str) -> dict[str, Any]:
    return {
        "status": "rejected",
        "reason": reason,
        "error": error,
        "definite_no_effect": True,
    }


def source_decision(
    post: dict[str, Any],
    action: str,
    *,
    reason: str = "",
    bevis: str = "",
) -> dict[str, Any]:
    """Fenced manual done/drop decision per inbox-source-decision-contract.md."""
    from core.runtime import db_inbox_decisions

    action_norm = str(action or "").strip().lower()
    if action_norm not in {"done", "drop"}:
        return _reject("validation_failed", f"unsupported decision action: {action_norm}")
    if action_norm == "drop" and not str(reason or "").strip():
        return _reject("validation_failed", "reason is required for drop")

    try:
        expected = binding.authority_from_dict(post.get("binding") or {})
    except (TypeError, ValueError, KeyError):  # self-safe: ugyldig binding → afvist som authority_changed
        return _reject("authority_changed", "invalid reminder binding")
    if expected.source_kind != SOURCE_KIND:
        return _reject("authority_changed", "binding source_kind mismatch")
    if (str(post.get("bruger_id") or "") != expected.scope.owner_id
            or str(post.get("session_id") or "") != expected.scope.session_id):
        return _reject("authority_changed", "binding envelope mismatch")

    claim_token = str(post.get("claim_token") or "").strip()
    try:
        claim_epoch = int(post.get("claim_epoch") or 0)
        binding_version = int(post.get("binding_version") or 0)
    except (TypeError, ValueError):  # self-safe: ugyldig fence-metadata → afvist som validation_failed
        return _reject("validation_failed", "invalid decision fence metadata")
    if not claim_token.startswith(db_inbox_decisions.DECISION_TOKEN_PREFIX) or claim_epoch < 1 or binding_version < 1:
        return _reject("validation_failed", "missing reserved decision fence")

    receipt = f"decision:{claim_token}:{claim_epoch}:{binding_version}:{action_norm}"
    now = datetime.now(UTC)
    now_iso = now.isoformat()
    mutated = False

    kilde_id = str(post.get("kilde_id") or "").strip()
    if not kilde_id:
        return _reject("validation_failed", "missing inbox kilde_id")

    try:
        with db_st._dedicated_connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            scope, durable_role = db_inbox_decisions.capture_verified_decision_scope(conn)
            if scope is None or scope != expected.scope:
                conn.rollback()
                return _reject("scope_or_role_revoked", "authenticated scope or role does not match reminder home")

            irow = conn.execute(
                "SELECT * FROM inbox_items WHERE bruger_id = ? AND kilde_id = ?",
                (expected.scope.owner_id, kilde_id),
            ).fetchone()
            try:
                current_binding = binding.authority_from_dict(json.loads(
                    str(db_st._row_get(irow, "binding_json", "{}")))) if irow else None
            except (TypeError, ValueError, KeyError):
                conn.rollback()
                return _reject("authority_changed", "invalid canonical decision binding")
            if (
                irow is None
                or str(db_st._row_get(irow, "claim_token", "") or "") != claim_token
                or int(db_st._row_get(irow, "claim_epoch", 0) or 0) != claim_epoch
                or int(db_st._row_get(irow, "binding_version", 0) or 0) != binding_version
                or str(db_st._row_get(irow, "admission_state", "") or "") != "accepting"
                or str(db_st._row_get(irow, "admission_reason", "") or "") != f"decision_pending:{action_norm}"
                or str(db_st._row_get(irow, "admitted_run_id", "") or "")
                or current_binding != expected
            ):
                conn.rollback()
                return _reject("authority_changed", "canonical decision reservation fence missing or stale")

            task = db_st.read_scheduled_task_readonly(expected.source_id, conn=conn)
            if task is None:
                conn.rollback()
                return _reject("source_missing", "reminder record not found")

            row_role = str(task.get("role") or "").strip().lower()
            if row_role != durable_role or not db_st._verify_durable_scope_on_conn(conn, expected.scope, row_role):
                conn.rollback()
                return _reject("role_revoked", "durable user role or scope changed since reminder booking")

            receipts = list(task.get("inbox_receipts") or [])
            expected_terminal = "completed" if action_norm == "done" else "cancelled"
            if receipt in receipts:
                conn.rollback()
                if task["status"] == expected_terminal:
                    return {"status": "ok"}
                return _reject("authority_changed", "receipt exists but task state does not match")

            current = authority_from_task(task, expected.occurrence_id, conn=conn)
            if current is None or current != expected or not current.active:
                conn.rollback()
                return _reject("authority_changed", "reminder authority changed or inactive")
            if _is_expired(current.expires_at, now):
                conn.rollback()
                return _reject("authority_changed", "reminder expired")

            status = str(task.get("status") or "").strip().lower()
            dispatch_state = str(task.get("dispatch_state") or "").strip().lower()
            if (
                status == "accepted"
                or dispatch_state in BLOCKING_DISPATCH_STATES
                or task["accepted_run_id"]
                or task["accepted_claim_token"]
                or int(task["accepted_claim_epoch"]) > 0
                or int(task["accepted_binding_version"]) > 0
            ):
                conn.rollback()
                return _reject("source_transition_rejected", "cannot decide reminder while run or claim is active/uncertain")

            receipts.append(receipt)
            if action_norm == "done":
                cur = conn.execute(
                    "UPDATE scheduled_tasks SET status='completed', dispatch_state='manual_done', "
                    "fired_at=?, terminal_outcome='manual_done', terminal_at=?, "
                    "last_error='', inbox_receipts=?, updated_at=? "
                    "WHERE task_id=? AND status IN ('pending','registered') "
                    "AND occurrence_id=? AND revision=? "
                    "AND accepted_run_id='' AND accepted_claim_token=''",
                    (
                        now_iso, now_iso, json.dumps(receipts), now_iso,
                        expected.source_id, expected.occurrence_id, expected.revision,
                    ),
                )
            else:
                cur = conn.execute(
                    "UPDATE scheduled_tasks SET status='cancelled', dispatch_state='cancelled', "
                    "cancelled_at=?, terminal_outcome='manual_drop', terminal_at=?, "
                    "last_error='', inbox_receipts=?, updated_at=? "
                    "WHERE task_id=? AND status IN ('pending','registered') "
                    "AND occurrence_id=? AND revision=? "
                    "AND accepted_run_id='' AND accepted_claim_token=''",
                    (
                        now_iso, now_iso, json.dumps(receipts), now_iso,
                        expected.source_id, expected.occurrence_id, expected.revision,
                    ),
                )
            if cur.rowcount != 1:
                conn.rollback()
                return _reject("authority_changed", "reminder modified concurrently")
            mutated = True
            conn.commit()
            return {"status": "ok"}
    except Exception as exc:
        if not mutated:
            return _reject("source_transition_rejected", f"pre-write failure: {type(exc).__name__}")
        return {
            "status": "error",
            "reason": "source_save_failed",
            "error": f"{type(exc).__name__}: {exc}",
            "definite_no_effect": False,
        }
