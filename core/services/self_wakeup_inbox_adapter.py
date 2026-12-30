"""M2 self-wakeup source adapter for the unified inbox architecture.

Reuses the existing `self_wakeups.json` statefile and `med_laas('self_wakeups')`,
M1 `inbox_binding`, `wake_gateway`, and `db_inbox_source_lifecycle`.

Lock ordering contract (deadlock-free):
  1. `resolve` and `wake_gate` are strictly read-only (`self_wakeup._load()`),
     never acquire `med_laas`, and never write during M1 reservation.
  2. `wake_gateway.anmod_om_vaekning` (SQLite write TX) is always invoked
     OUTSIDE `med_laas`.
  3. `source_event` is invoked by `db_inbox_source_lifecycle.deliver` OUTSIDE
     any SQLite write transaction. It acquires `med_laas('self_wakeups')` first
     and performs only short read-only SQLite `SELECT`s inside `med_laas` to
     verify the fresh durable M1 claim, user role, and Chat/Code `InboxScope`,
     then commits state + receipt atomically via `self_wakeup._save`.
"""
from __future__ import annotations

import logging
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

from core.runtime.state_store import med_laas
from core.services.inbox_binding import (
    InboxScope,
    SourceAuthority,
    authority_from_dict,
    canonical_owner,
    capture_authenticated_scope,
    capture_booking_scope,
    validate_scope,
)

logger = logging.getLogger(__name__)

SOURCE_KIND = "self_wakeup"
ALLOWED_ROLES = frozenset({"owner", "member", "admin"})
IN_APP_CHANNELS = frozenset({"", "app", "webchat", "desk"})
EXPLICIT_EXTERNAL_CHANNELS = frozenset({"discord", "telegram"})
STALE_FIRED_EXPIRY_HOURS = 24

def canonical_registration_text(record: dict[str, Any]) -> str:
    """Return immutable canonical registration text for `wake_gateway`.

    Must remain byte-for-byte identical across booking, due dispatch, operator
    callback, and restarts so `db_inbox_admission.register_occurrence` dedups
    cleanly without `occurrence_changed` conflicts.
    """
    saved = str(record.get("canonical_tekst") or "").strip()
    if saved:
        return saved
    wid = str(record.get("wakeup_id") or "").strip()
    prompt = str(record.get("prompt") or "").strip()
    reason = str(record.get("reason") or "").strip()
    if not wid:
        return prompt or reason
    return (
        f"[SELF-WAKEUP FIRED — wakeup_id={wid}]\n"
        f"Du bad dig selv: {prompt}\n"
        f"Kontekst: {reason or '(ingen begrundelse angivet)'}\n"
        "\nUDFØR opgaven nu med dine tools — beskriv den ikke bare. "
        "Når du er færdig, kald `mark_wakeup_consumed` med wakeup_id="
        f"\"{wid}\".\n"
        "RAPPORTÉR KUN hvis der er noget NYT Bjørn skal vide. "
        "Fandt kontrollen intet nyt, så afslut med præcis "
        "[wakeup:no-update] og intet andet."
    )


def normalize_wakeup_channel(channel: str | None) -> tuple[str, bool] | None:
    """Return `(normalized_channel, delivery_only)` or `None` if unsupported.

    In-app channels wake their bound Chat/Code home. Explicit external channels
    (Discord/Telegram) are delivery-only opt-in and never wake externally.
    """
    ch = str(channel or "").strip().lower()
    if ch in IN_APP_CHANNELS:
        return ("app", False)
    if ch in EXPLICIT_EXTERNAL_CHANNELS:
        return (ch, True)
    return None


def _durable_user_role(owner_id: str) -> tuple[str, str] | None:
    """Read-only fresh durable `(role, workspace)` check from SQLite `users`."""
    if not owner_id:
        return None
    try:
        from core.runtime import db
        user = db.get_user_row(owner_id)
    except Exception:  # self-safe: uventet fejl ved opslag → tomt svar (None) – aldrig et gæt
        return None
    if not user or user.get("deleted_at"):
        return None
    role = str(user.get("role") or "").strip().lower()
    workspace = str(user.get("workspace") or "").strip()
    if role not in ALLOWED_ROLES or not workspace:
        return None
    return (role, workspace)


def capture_current_scope_strict() -> InboxScope | None:
    """Capture exact authenticated Chat/Code home and verify fresh durable role."""
    from core.identity.workspace_context import current_role

    auth_role = str(current_role() or "").strip().lower()
    if auth_role not in ALLOWED_ROLES:
        return None
    scope = capture_authenticated_scope()
    if scope is None or scope.domain not in {"chat", "code"}:
        return None
    if scope.session_id.startswith("auto-"):
        return None
    durable = _durable_user_role(scope.owner_id)
    if durable is None:
        return None
    durable_role, durable_ws = durable
    if durable_role != auth_role or durable_ws != scope.workspace:
        return None
    return scope


def capture_booking_context(
    *,
    session_id: str | None = None,
    user_id: str | None = None,
    workspace_name: str | None = None,
    role: str | None = None,
) -> tuple[InboxScope | None, str, str]:
    """Validate current authenticated booking context and deny any conflict.

    Returns `(scope, auth_role, error_reason)`. Never guesses a workspace,
    owner, or session, and never creates a new dedicated session.
    """
    from core.identity.workspace_context import (
        current_role,
        current_session_id,
        current_user_id,
        current_workspace_name,
    )

    ctx_uid = str(current_user_id() or "").strip()
    ctx_owner = canonical_owner(ctx_uid) if ctx_uid else ""
    ctx_sid = str(current_session_id() or "").strip()
    ctx_ws = str(current_workspace_name() or "").strip()
    ctx_role = str(current_role() or "").strip().lower()

    if not ctx_owner or not ctx_ws or ctx_role not in ALLOWED_ROLES:
        return (None, "", "unauthenticated_context")

    durable = _durable_user_role(ctx_owner)
    if durable is None:
        return (None, "", "revoked_role")
    durable_role, durable_ws = durable
    if durable_role != ctx_role:
        return (None, "", "revoked_role")
    if durable_ws != ctx_ws:
        return (None, "", "conflicting_workspace")

    sup_uid = str(user_id or "").strip()
    if sup_uid:
        sup_owner = canonical_owner(sup_uid)
        if not sup_owner or sup_owner != ctx_owner:
            return (None, "", "conflicting_owner")

    sup_role = str(role or "").strip().lower()
    if sup_role and sup_role != ctx_role:
        return (None, "", "conflicting_role")

    sup_ws = str(workspace_name or "").strip()
    if sup_ws and sup_ws != ctx_ws:
        return (None, "", "conflicting_workspace")

    sup_sid = str(session_id or "").strip()
    if ctx_sid and sup_sid and sup_sid != ctx_sid:
        return (None, "", "conflicting_session")

    scope = capture_booking_scope(sup_sid)
    if scope is None or scope.domain not in {"chat", "code"}:
        return (None, "", "invalid_scope")
    if scope.session_id.startswith("auto-"):
        return (None, "", "invalid_scope")
    try:
        from core.identity.owner_resolver import session_is_external_channel
        if session_is_external_channel(scope.session_id):
            return (None, "", "external_session_forbidden")
    except Exception:  # self-safe: ekstern-kanal-tjek er best-effort; kan det ikke udføres, fortsætter vi med det allerede validerede scope
        pass
    return (scope, ctx_role, "")


def build_immutable_authority(
    *,
    scope: InboxScope,
    wakeup_id: str,
    fire_at_iso: str,
    expires_at_iso: str,
    wake_allowed: bool,
    task_id: str = "",
) -> SourceAuthority:
    """Construct the immutable M1 `SourceAuthority` persisted at booking."""
    origin_run = ""
    try:
        from core.services.session_context_resolve import aktivt_run_id
        origin_run = str(aktivt_run_id("") or "").strip()
    except Exception:
        origin_run = ""
    parts = [f"run:{origin_run}" if origin_run else f"session:{scope.session_id}"]
    clean_task = str(task_id or "").strip()
    if clean_task:
        parts.append(f"task:{clean_task}")
    lineage = "|".join(parts)
    authority_ref = f"{SOURCE_KIND}:{wakeup_id}:r1"
    return SourceAuthority(
        scope=scope,
        source_kind=SOURCE_KIND,
        source_id=wakeup_id,
        occurrence_id=wakeup_id,
        authority_ref=authority_ref,
        revision=1,
        wake_allowed=bool(wake_allowed),
        active=True,
        due_at=fire_at_iso,
        expires_at=expires_at_iso,
        lineage=lineage,
    )


def parse_record_binding(record: dict[str, Any]) -> SourceAuthority | None:
    """Parse and integrity-check persisted immutable M1 binding. Never guesses."""
    if not isinstance(record, dict):
        return None
    raw_binding = record.get("m1_binding")
    if not isinstance(raw_binding, dict):
        return None
    try:
        auth = authority_from_dict(raw_binding)
    except (TypeError, ValueError, KeyError):  # self-safe: malformet binding/metadata → tomt svar (None) – aldrig et gæt
        return None

    wid = str(record.get("wakeup_id") or "").strip()
    occ = str(record.get("occurrence_id") or wid).strip()
    booking_role = str(record.get("booking_role") or "").strip().lower()
    if not wid or not occ or booking_role not in ALLOWED_ROLES:
        return None
    if (
        auth.source_kind != SOURCE_KIND
        or auth.source_id != wid
        or auth.occurrence_id != occ
        or not auth.authority_ref
        or auth.authority_ref != str(record.get("authority_ref") or "")
        or type(auth.revision) is not int
        or auth.revision < 1
        or auth.revision != record.get("revision")
        or not auth.lineage
        or auth.lineage != str(record.get("lineage") or "")
    ):
        return None
    if (
        auth.scope.owner_id != str(record.get("user_id") or "")
        or auth.scope.session_id != str(record.get("session_id") or "")
        or auth.scope.workspace != str(record.get("workspace_name") or "")
        or auth.scope.domain != str(record.get("domain") or "")
        or auth.scope.workspace_kind != str(record.get("workspace_kind") or "")
        or auth.scope.workspace_root != str(record.get("workspace_root") or "")
        or auth.due_at != str(record.get("fire_at") or "")
        or auth.expires_at != str(record.get("expires_at") or "")
        or auth.wake_allowed is not (not bool(record.get("delivery_only")))
    ):
        return None
    return auth


def record_matches_scope(record: dict[str, Any], scope: InboxScope | None) -> bool:
    """Return True iff record has a valid immutable binding matching `scope`."""
    if scope is None:
        return False
    auth = parse_record_binding(record)
    return bool(auth is not None and auth.scope == scope)


def is_record_expired(record: dict[str, Any], *, now: datetime | None = None) -> bool:
    """Return True iff the record's persisted `expires_at` has elapsed."""
    raw = str(record.get("expires_at") or "").strip()
    if not raw:
        return False
    try:
        stamp = datetime.fromisoformat(raw)
    except ValueError:  # self-safe: ugyldig tid/værdi i kilden → behandles som udløbet/ugyldigt (True)
        return True
    if stamp.tzinfo is None:
        return True
    return stamp <= (now or datetime.now(UTC))


def verify_record_fresh_authority(
    record: dict[str, Any],
    *,
    require_due: bool = False,
    require_wake_allowed: bool = False,
) -> tuple[bool, str]:
    """Fresh read-only check of immutable binding, durable role, scope, expiry."""
    auth = parse_record_binding(record)
    if auth is None:
        return (False, "unbound")
    status = str(record.get("status") or "")
    if status not in {"pending", "fired"} or record.get("m1_terminal"):
        return (False, "inactive_authority")
    booking_role = str(record.get("booking_role") or "").strip().lower()
    durable = _durable_user_role(auth.scope.owner_id)
    if durable is None or durable[0] != booking_role or durable[1] != auth.scope.workspace:
        return (False, "revoked_role")
    if not validate_scope(auth.scope):
        return (False, "invalid_scope")
    now = datetime.now(UTC)
    if auth.expires_at:
        try:
            exp = datetime.fromisoformat(auth.expires_at)
        except ValueError:  # self-safe: ugyldig tid/værdi i kilden → afvises (False) – fail-closed
            return (False, "invalid_time")
        if exp.tzinfo is None:
            return (False, "invalid_time")
        if exp <= now:
            return (False, "expired")
    if require_due and auth.due_at:
        try:
            due = datetime.fromisoformat(auth.due_at)
        except ValueError:  # self-safe: ugyldig tid/værdi i kilden → afvises (False) – fail-closed
            return (False, "invalid_time")
        if due.tzinfo is None:
            return (False, "invalid_time")
        if due > now:
            return (False, "not_due")
    if require_wake_allowed and auth.wake_allowed is not True:
        return (False, "notify_only")
    return (True, "authorized")


def resolve(source_id: str, occurrence_id: str) -> SourceAuthority | None:
    """Read-only M1 source authority resolver for `self_wakeup`.

    Never writes to state and never acquires `med_laas`. Legacy unbound records
    return `None` (`unbound`). Cancelled/consumed/settled/revoked-role records
    return `active=False` (`inactive_authority`).
    """
    from core.services.self_wakeup import _load

    sid = str(source_id or "").strip()
    occ = str(occurrence_id or "").strip()
    if not sid or not occ:
        return None
    from core.services.prompt_sections.central_wakeup_source import read_row
    record = read_row(sid, occ)
    if record is None:
        record = next(
            (
                r for r in _load()
                if str(r.get("wakeup_id") or "") == sid
                and str(r.get("occurrence_id") or r.get("wakeup_id") or "") == occ
            ),
            None,
        )
    if record is None:
        return None
    auth = parse_record_binding(record)
    if auth is None:
        return None
    booking_role = str(record.get("booking_role") or "").strip().lower()
    durable = _durable_user_role(auth.scope.owner_id)
    role_valid = (
        durable is not None
        and durable[0] == booking_role
        and durable[1] == auth.scope.workspace
    )
    status = str(record.get("status") or "")
    is_active = (
        role_valid
        and status in {"pending", "fired"}
        and not record.get("m1_terminal")
    )
    return auth if is_active else replace(auth, active=False)


resolve_authority = resolve


def wake_gate(auth: SourceAuthority) -> tuple[bool, str]:
    """Read-only M1 wake gate preventing duplicate wake or revoked-role start."""
    from core.services.self_wakeup import _load

    record = next(
        (
            r for r in _load()
            if str(r.get("wakeup_id") or "") == auth.source_id
            and str(r.get("occurrence_id") or r.get("wakeup_id") or "") == auth.occurrence_id
        ),
        None,
    )
    if record is None:
        return (False, "unbound")
    parsed = parse_record_binding(record)
    if parsed is None or parsed != auth:
        return (False, "authority_changed")
    if record.get("m1_terminal") or str(record.get("status") or "") not in {"pending", "fired"}:
        return (False, "inactive_authority")
    if record.get("m1_accepted"):
        return (False, "already_accepted")
    booking_role = str(record.get("booking_role") or "").strip().lower()
    durable = _durable_user_role(auth.scope.owner_id)
    if durable is None or durable[0] != booking_role or durable[1] != auth.scope.workspace:
        return (False, "revoked_role")
    return (True, "ok")


def _receipt_key(post: dict[str, Any]) -> dict[str, Any] | None:
    try:
        kilde_id = str(post.get("kilde_id") or "").strip()
        claim_token = str(post.get("claim_token") or "").strip()
        claim_epoch = int(post.get("claim_epoch") or 0)
        binding_version = int(post.get("binding_version") or 0)
        run_id = str(post.get("admitted_run_id") or "").strip()
    except (TypeError, ValueError):  # self-safe: malformet binding/metadata → tomt svar (None) – aldrig et gæt
        return None
    if not kilde_id or not claim_token or not run_id or claim_epoch < 1 or binding_version < 1:
        return None
    return {
        "kilde_id": kilde_id,
        "claim_token": claim_token,
        "claim_epoch": claim_epoch,
        "binding_version": binding_version,
        "run_id": run_id,
    }


def _same_receipt(saved: Any, key: dict[str, Any]) -> bool:
    if not isinstance(saved, dict):
        return False
    return all(saved.get(field) == key[field] for field in key)


def _read_fresh_m1_claim(post: dict[str, Any], event: str) -> dict[str, Any] | None:
    """Verify fresh durable matching M1 claim via pure SELECT (no DDL under lock)."""
    import sqlite3
    from core.runtime import db_inbox

    key = _receipt_key(post)
    owner = str(post.get("bruger_id") or "").strip()
    if key is None or not owner:
        return None
    try:
        with db_inbox.connect() as conn:
            row = conn.execute(
                "SELECT * FROM inbox_items WHERE bruger_id=? AND kilde_id=?",
                (owner, key["kilde_id"]),
            ).fetchone()
    except sqlite3.OperationalError:  # self-safe: canonical tabel/DB er ikke læsbar → tomt svar (None) – aldrig et gæt
        return None
    if row is None:
        return None
    fresh = db_inbox._post_fra_raekke(row)
    fresh_key = _receipt_key(fresh)
    if fresh_key != key or fresh.get("binding") != post.get("binding"):
        return None
    state = str(fresh.get("admission_state") or "").strip()
    if event == "accepted":
        if state not in {"accepting", "accepted", "terminal"}:
            return None
    elif event == "terminal":
        if state != "terminal":
            return None
        if str(fresh.get("source_accepted_ack") or "0") != "1":
            return None
    else:
        return None
    return fresh


def _extract_terminal_outcome(post: dict[str, Any]) -> str:
    """Use only the canonical persisted M1 settlement, never caller hints."""
    pair = (post.get("status"), post.get("afgjort_grund"))
    return {("done", "completed"): "success", ("fejlet", "failed"): "failed",
            ("drop", "cancelled"): "cancelled",
            ("drop", "interrupted"): "interrupted"}.get(pair, "unknown")


def source_event(post: dict[str, Any], event: str) -> bool:
    """Explicit fixed M1 lifecycle callback (`accepted` and `terminal`).

    Only mutates `self_wakeups.json` after verifying a fresh durable matching M1
    claim in SQLite inside `med_laas('self_wakeups')`. Commits effect and exact
    claim/epoch/run receipt atomically; any save failure returns False so M1
    does not acknowledge and leaves the occurrence reconcilable.
    """
    from core.services.self_wakeup import (
        _STATE_KEY,
        _StateUnreadable,
        _load,
        _save,
        _sikker_skrivning,
    )

    if event not in {"accepted", "terminal"} or not isinstance(post, dict):
        return False
    key = _receipt_key(post)
    if key is None:
        return False
    try:
        expected_auth = authority_from_dict(post.get("binding") or {})
    except (TypeError, ValueError, KeyError):  # self-safe: malformet binding/metadata → afvises (False) – fail-closed
        return False
    if expected_auth.source_kind != SOURCE_KIND:
        return False
    if (
        str(post.get("bruger_id") or "") != expected_auth.scope.owner_id
        or str(post.get("session_id") or "") != expected_auth.scope.session_id
    ):
        return False

    publish_event: tuple[str, dict[str, Any]] | None = None
    try:
        with med_laas(_STATE_KEY):
            _sikker_skrivning()
            fresh_post = _read_fresh_m1_claim(post, event)
            if fresh_post is None:
                return False
            try:
                fresh_auth = authority_from_dict(fresh_post.get("binding") or {})
            except (TypeError, ValueError, KeyError):  # self-safe: malformet binding/metadata → afvises (False) – fail-closed
                return False
            if (
                fresh_auth != expected_auth
                or fresh_auth.source_kind != SOURCE_KIND
                or str(fresh_post.get("bruger_id") or "") != fresh_auth.scope.owner_id
                or str(fresh_post.get("session_id") or "") != fresh_auth.scope.session_id
            ):
                return False

            records = _load()
            record = next(
                (
                    r for r in records
                    if str(r.get("wakeup_id") or "") == fresh_auth.source_id
                    and str(r.get("occurrence_id") or r.get("wakeup_id") or "")
                    == fresh_auth.occurrence_id
                ),
                None,
            )
            if record is None:
                return False

            parsed = parse_record_binding(record)
            if parsed is None or parsed != fresh_auth:
                return False

            now_iso = datetime.now(UTC).isoformat()
            if event == "accepted":
                # Revalidate live principal/role/scope/cancellation on BOTH
                # initial acceptance and any replay before accepting/acking.
                ok_auth, _reason = verify_record_fresh_authority(
                    record,
                    require_due=True,
                    require_wake_allowed=True,
                )
                if not ok_auth:
                    return False

                existing = record.get("m1_accepted")
                if existing is not None:
                    return _same_receipt(existing, key)

                if str(record.get("status") or "") == "pending":
                    record["status"] = "fired"
                    record["fired_at"] = record.get("fired_at") or now_iso
                record["dispatched"] = True
                record["dispatched_at"] = now_iso
                record["m1_accepted"] = {**key, "accepted_at": now_iso}
                _save(records)
                publish_event = (
                    "self_wakeup.dispatched",
                    {"wakeup_id": fresh_auth.source_id, "run_id": key["run_id"]},
                )
            else:
                accepted = record.get("m1_accepted")
                if not _same_receipt(accepted, key):
                    return False

                outcome = _extract_terminal_outcome(fresh_post)
                if outcome not in {"success", "failed", "cancelled", "interrupted"}:
                    return False

                # Revalidate live durable principal/role and live home scope
                # atomically under med_laas before any terminal state change.
                booking_role = str(record.get("booking_role") or "").strip().lower()
                durable = _durable_user_role(parsed.scope.owner_id)
                if (
                    durable is None
                    or durable[0] != booking_role
                    or durable[1] != parsed.scope.workspace
                ):
                    return False
                if not validate_scope(parsed.scope):
                    return False

                existing_term = record.get("m1_terminal")
                if existing_term is not None:
                    return (
                        _same_receipt(existing_term, key)
                        and existing_term.get("outcome") == outcome
                    )

                prev_status = str(record.get("status") or "")
                # Never overwrite a cancelled/failed/consumed source wake with
                # a conflicting terminal settlement.
                if prev_status == "cancelled" and outcome != "cancelled":
                    return False
                if prev_status == "consumed" and outcome != "success":
                    return False
                if prev_status == "failed" and outcome != "failed":
                    return False
                if prev_status not in {"pending", "fired", "consumed", "cancelled", "failed"}:
                    return False

                if outcome == "success":
                    record["status"] = "consumed"
                    record["consumed_at"] = record.get("consumed_at") or now_iso
                    record["terminal_outcome"] = "success"
                    if prev_status != "consumed":
                        publish_event = (
                            "self_wakeup.consumed",
                            {"wakeup_id": fresh_auth.source_id, "run_id": key["run_id"]},
                        )
                elif outcome == "cancelled":
                    record["status"] = "cancelled"
                    record["cancelled_at"] = record.get("cancelled_at") or now_iso
                    record["terminal_outcome"] = "cancelled"
                    if prev_status != "cancelled":
                        publish_event = (
                            "self_wakeup.cancelled",
                            {"wakeup_id": fresh_auth.source_id, "run_id": key["run_id"]},
                        )
                elif outcome == "interrupted":
                    record["status"] = "interrupted"
                    record["interrupted_at"] = record.get("interrupted_at") or now_iso
                    record["terminal_outcome"] = "interrupted"
                else:
                    record["status"] = "failed"
                    record["failed_at"] = now_iso
                    record["terminal_outcome"] = "failed"
                    if prev_status != "failed":
                        publish_event = (
                            "self_wakeup.failed",
                            {"wakeup_id": fresh_auth.source_id, "run_id": key["run_id"]},
                        )
                record["m1_terminal"] = {
                    **key,
                    "outcome": outcome,
                    "settled_at": now_iso,
                }
                _save(records)
    except (_StateUnreadable, OSError, Exception) as exc:  # noqa: BLE001
        logger.warning(
            "self_wakeup_inbox_adapter: source_event(%s) failed for %s: %s",
            event,
            expected_auth.source_id,
            exc,
        )
        return False

    if publish_event is not None:
        try:
            from core.eventbus.bus import event_bus
            event_bus.publish(publish_event[0], publish_event[1])
        except Exception:  # noqa: BLE001
            pass
    return True


def active_canonical_claim_reason(record: dict[str, Any]) -> tuple[str, str] | None:
    """Pure SELECT check for an active canonical M1 automatic/decision claim.

    Returns `(reason_code, detail)` when a canonical claim, active lease,
    decision fence, or `needs_reconcile` state exists for this occurrence.
    Never executes DDL or opens a SQLite writer transaction.
    """
    import sqlite3
    from core.runtime import db_inbox
    from core.runtime.db_inbox_admission import occurrence_key

    if record.get("m1_accepted") and not record.get("m1_terminal"):
        return ("active_automatic_claim", "wakeup has active accepted M1 run")
    auth = parse_record_binding(record)
    if auth is None:
        return None
    kid = occurrence_key(
        auth.scope.owner_id,
        auth.source_kind,
        auth.source_id,
        auth.occurrence_id,
    )
    try:
        with db_inbox.connect() as conn:
            row = conn.execute(
                "SELECT status, admission_state, claim_token, claim_expires_at, admitted_run_id "
                "FROM inbox_items WHERE bruger_id=? AND kilde_id=?",
                (auth.scope.owner_id, kid),
            ).fetchone()
    except sqlite3.OperationalError:  # self-safe: canonical claim-state ikke læsbar → needs_reconcile, aldrig et gæt
        return ("needs_reconcile", "canonical claim state is unavailable")
    if row is None:
        return None
    adm_state = str(row["admission_state"] or "").strip()
    if adm_state == "needs_reconcile":
        return ("needs_reconcile", "canonical inbox item is in needs_reconcile")
    if adm_state in {"starting", "accepting", "accepted"}:
        return ("active_automatic_claim", f"canonical inbox item is in state {adm_state}")
    if adm_state == "claimed" and str(row["claim_token"] or ""):
        now_iso = datetime.now(UTC).isoformat()
        if str(row["claim_expires_at"] or "") > now_iso:
            return ("active_automatic_claim", "canonical inbox item has an active lease")
    return None


def _read_fresh_decision_fence(post: dict[str, Any], action: str) -> dict[str, Any] | None:
    """Verify fresh durable manual decision fence via pure SELECT (no DDL)."""
    import sqlite3
    from core.runtime import db_inbox
    from core.runtime.db_inbox_decisions import (
        DECISION_PENDING_PREFIX,
        DECISION_TOKEN_PREFIX,
    )

    try:
        owner = str(post.get("bruger_id") or "").strip()
        kilde_id = str(post.get("kilde_id") or "").strip()
        claim_token = str(post.get("claim_token") or "").strip()
        claim_epoch = int(post.get("claim_epoch") or 0)
        binding_version = int(post.get("binding_version") or 0)
    except (TypeError, ValueError):  # self-safe: malformet binding/metadata → tomt svar (None) – aldrig et gæt
        return None
    expected_token_prefix = f"{DECISION_TOKEN_PREFIX}{action}:"
    expected_reason = f"{DECISION_PENDING_PREFIX}{action}"
    if (
        not owner
        or not kilde_id
        or not claim_token.startswith(expected_token_prefix)
        or claim_epoch < 1
        or binding_version < 1
        or str(post.get("admitted_run_id") or "") != ""
        or str(post.get("admission_state") or "") != "accepting"
        or str(post.get("admission_reason") or "") != expected_reason
    ):
        return None
    try:
        with db_inbox.connect() as conn:
            row = conn.execute(
                "SELECT * FROM inbox_items WHERE bruger_id=? AND kilde_id=?",
                (owner, kilde_id),
            ).fetchone()
    except sqlite3.OperationalError:  # self-safe: canonical tabel/DB er ikke læsbar → tomt svar (None) – aldrig et gæt
        return None
    if row is None:
        return None
    fresh = db_inbox._post_fra_raekke(row)
    if (
        str(fresh.get("bruger_id") or "") != owner
        or str(fresh.get("kilde_id") or "") != kilde_id
        or str(fresh.get("status") or "") != db_inbox.STATUS_AABEN
        or str(fresh.get("claim_token") or "") != claim_token
        or int(fresh.get("claim_epoch") or 0) != claim_epoch
        or int(fresh.get("binding_version") or 0) != binding_version
        or str(fresh.get("admission_state") or "") != "accepting"
        or str(fresh.get("admission_reason") or "") != expected_reason
        or str(fresh.get("admitted_run_id") or "") != ""
        or fresh.get("binding") != post.get("binding")
    ):
        return None
    return fresh


def source_decision(
    post: dict[str, Any],
    action: str,
    *,
    reason: str = "",
    bevis: str = "",
) -> dict[str, Any]:
    """Canonical M1/M2 manual decision handler (`done` / `drop`) for `self_wakeup`.

    Invoked ONLY after `db_inbox_decisions` commits and closes its SQLite
    reservation fence. Acquires `med_laas('self_wakeups')` first, then runs
    pure `SELECT` verification of the live decision fence, current
    authenticated scope + durable role, immutable binding, and source state,
    committing the state change and exact decision receipt atomically.
    """
    from core.runtime.db_inbox_decisions import capture_verified_decision_scope
    from core.services.self_wakeup import (
        _STATE_KEY,
        _StateUnreadable,
        _load,
        _save,
        _sikker_skrivning,
    )

    def _reject(rej_reason: str, err: str) -> dict[str, Any]:
        return {
            "status": "rejected",
            "reason": rej_reason,
            "error": err,
            "definite_no_effect": True,
        }

    def _uncertain(err_reason: str, err: str) -> dict[str, Any]:
        return {
            "status": "error",
            "reason": err_reason,
            "error": err,
            "definite_no_effect": False,
        }

    action_n = str(action or "").strip().lower()
    if action_n not in {"done", "drop"}:
        return _reject("validation_failed", f"unsupported decision action: {action!r}")
    clean_reason = str(reason or "").strip()
    clean_bevis = str(bevis or "").strip()
    if action_n == "drop" and not clean_reason:
        return _reject("validation_failed", "reason is required for drop")
    if not isinstance(post, dict):
        return _reject("validation_failed", "decision post must be a dict")

    try:
        post_auth = authority_from_dict(post.get("binding") or {})
    except (TypeError, ValueError, KeyError):  # self-safe: ugyldig binding → afvist som authority_changed
        return _reject("authority_changed", "invalid decision post binding")
    if post_auth.source_kind != SOURCE_KIND:
        return _reject("authority_changed", "unexpected source kind for self_wakeup decision")

    publish_event: tuple[str, dict[str, Any]] | None = None
    try:
        with med_laas(_STATE_KEY):
            _sikker_skrivning()
            fresh_post = _read_fresh_decision_fence(post, action_n)
            if fresh_post is None:
                return _reject("authority_changed", "fresh durable decision fence missing or stale")
            try:
                expected = authority_from_dict(fresh_post.get("binding") or {})
            except (TypeError, ValueError, KeyError):  # self-safe: ugyldig fence-binding → afvist som authority_changed
                return _reject("authority_changed", "invalid fresh fence binding")
            if (
                expected != post_auth
                or expected.source_kind != SOURCE_KIND
                or str(fresh_post.get("bruger_id") or "") != expected.scope.owner_id
                or str(fresh_post.get("session_id") or "") != expected.scope.session_id
            ):
                return _reject("authority_changed", "fresh fence binding mismatch")

            scope, durable_role = capture_verified_decision_scope()
            if scope is None or not durable_role or scope != expected.scope:
                return _reject(
                    "scope_or_role_revoked",
                    "authenticated scope or durable role does not match bound wakeup home",
                )

            records = _load()
            record = next(
                (
                    r for r in records
                    if str(r.get("wakeup_id") or "") == expected.source_id
                    and str(r.get("occurrence_id") or r.get("wakeup_id") or "")
                    == expected.occurrence_id
                ),
                None,
            )
            if record is None:
                return _reject("source_missing", "wakeup record not found")

            parsed = parse_record_binding(record)
            if parsed is None or parsed != expected:
                return _reject("authority_changed", "wakeup binding does not match decision fence")

            booking_role = str(record.get("booking_role") or "").strip().lower()
            if booking_role != durable_role:
                return _reject("role_revoked", "wakeup booking role no longer matches durable role")
            if not validate_scope(expected.scope):
                return _reject("scope_or_role_revoked", "bound Chat/Code home is no longer valid")

            claim_token = str(fresh_post.get("claim_token") or "")
            claim_epoch = int(fresh_post.get("claim_epoch") or 0)
            binding_version = int(fresh_post.get("binding_version") or 0)
            receipt = f"decision:{claim_token}:{claim_epoch}:{binding_version}:{action_n}"

            existing_receipts = record.get("inbox_receipts")
            if isinstance(existing_receipts, list) and receipt in existing_receipts:
                expected_status = "consumed" if action_n == "done" else "cancelled"
                if str(record.get("status") or "") == expected_status:
                    return {"status": "ok"}
                return _reject(
                    "source_transition_rejected",
                    f"existing receipt conflicts with wakeup status={record.get('status')}",
                )

            if record.get("m1_accepted") and not record.get("m1_terminal"):
                if action_n == "drop":
                    return _reject(
                        "active_run_cancel_unsupported",
                        "cannot drop wakeup with active accepted automatic run (run-stop unsupported)",
                    )
                return _reject(
                    "active_automatic_claim",
                    "cannot manually complete wakeup while automatic run claim is active",
                )

            ok_auth, auth_reason = verify_record_fresh_authority(
                record,
                require_due=False,
                require_wake_allowed=False,
            )
            if not ok_auth:
                mapped = {
                    "revoked_role": "role_revoked",
                    "invalid_scope": "scope_or_role_revoked",
                }.get(auth_reason, "authority_changed")
                return _reject(mapped, f"wakeup authority invalid ({auth_reason})")

            prev_status = str(record.get("status") or "")
            if prev_status not in {"pending", "fired"}:
                return _reject(
                    "source_transition_rejected",
                    f"wakeup status={prev_status} cannot apply {action_n}",
                )

            now_iso = datetime.now(UTC).isoformat()
            receipts = record.get("inbox_receipts")
            if not isinstance(receipts, list):
                receipts = []
                record["inbox_receipts"] = receipts
            receipts.append(receipt)

            if action_n == "done":
                was_fired = prev_status == "fired"
                record["status"] = "consumed"
                record["consumed_at"] = now_iso
                if (was_fired and not record.get("dispatched")
                        and not record.get("dispatch_skipped")):
                    record["consumed_without_dispatch"] = True
                    record["consumed_without_dispatch_reason"] = "consumed_via_inbox_done"
                if clean_bevis:
                    record["consumed_bevis"] = clean_bevis[:500]
                record["m1_decision"] = {
                    "action": "done",
                    "receipt": receipt,
                    "claim_token": claim_token,
                    "claim_epoch": claim_epoch,
                    "binding_version": binding_version,
                    "decided_at": now_iso,
                }
                publish_event = (
                    "self_wakeup.consumed",
                    {"wakeup_id": expected.source_id},
                )
            else:
                record["status"] = "cancelled"
                record["cancelled_at"] = now_iso
                record["cancel_reason"] = clean_reason[:500]
                record["m1_decision"] = {
                    "action": "drop",
                    "receipt": receipt,
                    "reason": clean_reason[:500],
                    "claim_token": claim_token,
                    "claim_epoch": claim_epoch,
                    "binding_version": binding_version,
                    "decided_at": now_iso,
                }
                publish_event = (
                    "self_wakeup.cancelled",
                    {"wakeup_id": expected.source_id, "reason": clean_reason[:80]},
                )

            try:
                _save(records)
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "self_wakeup_inbox_adapter: source_decision(%s) save failed for %s: %s",
                    action_n,
                    expected.source_id,
                    exc,
                )
                return _uncertain("source_save_failed", str(exc))
    except _StateUnreadable as exc:  # self-safe: tilstand ikke læsbar → 'uncertain' (state_unreadable), aldrig et gæt
        return _uncertain("state_unreadable", str(exc))
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "self_wakeup_inbox_adapter: source_decision(%s) failed for %s: %s",
            action_n,
            post_auth.source_id,
            exc,
        )
        return _uncertain("source_decision_failed", str(exc))

    if publish_event is not None:
        try:
            from core.eventbus.bus import event_bus
            event_bus.publish(publish_event[0], publish_event[1])
        except Exception:  # noqa: BLE001
            pass
    return {"status": "ok"}


def build_execution_prompt(post: dict[str, Any]) -> str:
    """Read-only runtime prompt builder re-reading live wakeup state (incl. extra).

    Called at wake/dispatch time without mutating `inbox_items` or
    `payload_hash`. Validates immutable binding, active status, fresh durable
    role, live Chat/Code scope, and non-expiry; returns empty string on any
    invalid/revoked/expired/cancelled source.
    """
    from core.services.self_wakeup import _load, direktiv_for

    if not isinstance(post, dict):
        return ""
    try:
        expected = authority_from_dict(post.get("binding") or {})
    except (TypeError, ValueError, KeyError):  # self-safe: malformet binding/metadata → tom streng – aldrig et gæt
        return ""
    if expected.source_kind != SOURCE_KIND:
        return ""
    if (
        str(post.get("bruger_id") or "") != expected.scope.owner_id
        or str(post.get("session_id") or "") != expected.scope.session_id
    ):
        return ""

    record = next(
        (
            r for r in _load()
            if str(r.get("wakeup_id") or "") == expected.source_id
            and str(r.get("occurrence_id") or r.get("wakeup_id") or "")
            == expected.occurrence_id
        ),
        None,
    )
    if record is None:
        return ""
    parsed = parse_record_binding(record)
    if parsed is None or parsed != expected:
        return ""
    ok_auth, _reason = verify_record_fresh_authority(
        record,
        require_due=False,
        require_wake_allowed=True,
    )
    if not ok_auth:
        return ""
    return direktiv_for(record)


def register_self_wakeup_occurrence(record: dict[str, Any]) -> dict[str, Any]:
    """Register the single canonical inbox projection via `wake_gateway`.

    Payload and origin are strictly canonical and immutable across booking,
    due dispatch, operator callbacks, and restarts so duplicate registrations
    always dedup cleanly rather than conflicting on `payload_hash`.

    Never guesses owner, workspace, or session for legacy unbound records:
    unbound records pass only their recorded `user_id` (if any) so `wake_gateway`
    parks them with `authority=None` instead of upgrading legacy fields.
    """
    from core.services.wake_gateway import anmod_om_vaekning

    wid = str(record.get("wakeup_id") or "").strip()
    occ = str(record.get("occurrence_id") or wid).strip()
    auth = parse_record_binding(record)
    if auth is not None:
        bruger_id = auth.scope.owner_id
        session_id = auth.scope.session_id
        permission_session = auth.scope.session_id
        tool_scope = auth.scope.domain
    else:
        bruger_id = str(record.get("user_id") or "").strip()
        session_id = ""
        permission_session = ""
        tool_scope = ""

    return anmod_om_vaekning(
        kilde=SOURCE_KIND,
        sag=f"wakeup:{wid}",
        tekst=canonical_registration_text(record),
        bruger_id=bruger_id,
        session_id=session_id,
        permission_session=permission_session,
        tool_scope=tool_scope,
        task_id=str(record.get("task_id") or ""),
        origin=SOURCE_KIND,
        importance="normal",
        source_kind=SOURCE_KIND,
        source_id=wid,
        occurrence_id=occ,
    )


def handle_operator_wakeup_fired(
    payload: dict[str, Any],
    *,
    callback_authenticated: bool | None = None,
    authenticated_owner_id: str | None = None,
    authenticated_workspace: str | None = None,
    authenticated_role: str | None = None,
) -> dict[str, Any]:
    """Verified API operator callback helper — gateway registration only.

    Verifies callback authentication, durable principal role, actual persisted
    wakeup record, immutable bound scope, and payload non-conflict, then
    registers via canonical `wake_gateway`. Never starts a run directly and
    never falls back to payload target/owner or latest owner session.
    """
    from core.identity.workspace_context import (
        current_role,
        current_session_id,
        current_user_id,
        current_workspace_name,
    )
    from core.services.self_wakeup import _load, marker_gateway_handoff

    body = payload if isinstance(payload, dict) else {}
    wid = str(body.get("wakeup_id") or "").strip()

    def _deny(reason: str) -> dict[str, Any]:
        return {
            "received": False,
            "wakeup_id": wid,
            "re_engaged": False,
            "registered": False,
            "reason": reason,
            "skipped": reason,
        }

    if not wid:
        return _deny("missing_wakeup_id")
    if callback_authenticated is False:
        return _deny("callback_unauthenticated")

    raw_uid = str(
        authenticated_owner_id if authenticated_owner_id is not None else (current_user_id() or "")
    ).strip()
    caller_owner = canonical_owner(raw_uid) if raw_uid else ""
    caller_ws = str(
        authenticated_workspace if authenticated_workspace is not None else (current_workspace_name() or "")
    ).strip()
    caller_role = str(
        authenticated_role if authenticated_role is not None else (current_role() or "")
    ).strip().lower()
    if not caller_owner or not caller_ws or caller_role not in ALLOWED_ROLES:
        return _deny("callback_unauthenticated")

    durable = _durable_user_role(caller_owner)
    if durable is None or durable[0] != caller_role or durable[1] != caller_ws:
        return _deny("revoked_role")

    record = next((r for r in _load() if str(r.get("wakeup_id") or "") == wid), None)
    if record is None:
        return _deny("wakeup_not_found")

    occ = str(record.get("occurrence_id") or wid)
    auth = resolve(wid, occ)
    if auth is None or not auth.active:
        return _deny("unbound_or_inactive")
    ok_auth, auth_reason = verify_record_fresh_authority(record)
    if not ok_auth:
        return _deny(auth_reason)

    if auth.scope.owner_id != caller_owner or auth.scope.workspace != caller_ws:
        return _deny("scope_mismatch")

    ctx_sid = str(current_session_id() or "").strip()
    if ctx_sid and ctx_sid != auth.scope.session_id:
        return _deny("scope_mismatch")

    payload_sid = str(body.get("session_id") or "").strip()
    if payload_sid and payload_sid != auth.scope.session_id:
        return _deny("payload_scope_mismatch")

    payload_uid = str(body.get("user_id") or body.get("owner_id") or "").strip()
    if payload_uid and canonical_owner(payload_uid) != auth.scope.owner_id:
        return _deny("payload_owner_mismatch")

    payload_ws = str(body.get("workspace") or body.get("workspace_name") or "").strip()
    if payload_ws and payload_ws != auth.scope.workspace:
        return _deny("payload_workspace_mismatch")

    kv = register_self_wakeup_occurrence(record)
    gw_status = str((kv or {}).get("status") or "")
    gw_reason = str((kv or {}).get("grund") or (kv or {}).get("reason") or "")
    registered = gw_status in {"queued", "deduped"}
    if registered:
        marker_gateway_handoff(
            wid,
            registered=True,
            status=gw_status,
            reason=gw_reason,
        )
    return {
        "received": True,
        "wakeup_id": wid,
        "re_engaged": False,
        "registered": registered,
        "gateway_status": gw_status,
        "reason": gw_reason,
        "skipped": "" if registered else (gw_reason or "gateway_rejected"),
    }
