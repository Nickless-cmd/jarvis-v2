"""Recover definite failures before admission and rejected self-wake receipts.

Only park_prestart_claim writes prestart_source_rejected. An expired lease, missing visible
run or session idleness alone must never re-arm a wake. Leave all ambiguous
and terminal admissions fenced for explicit review.
"""
from datetime import UTC, datetime
import logging
from threading import Lock

from core.runtime import db_inbox, db_inbox_admission as admission, state_store
from core.services import self_wakeup as wake, self_wakeup_inbox_adapter as source

logger = logging.getLogger(__name__)
_CANDIDATE = """status='aaben' AND kildetype='vaekning' AND origin='self_wakeup'
    AND admission_state='needs_reconcile' AND admission_reason='prestart_source_rejected'
    AND source_callback_error='accepted:OperationalError'
    AND source_accepted_ack=0 AND source_terminal_ack=0 AND binding_version>0
    AND admitted_run_id<>'' AND claim_epoch>0 AND claim_token<>''
    AND leveret_til_run_id='' AND afgjort_at=''"""


def _recover(owner, row_id):
    # Source lock precedes a dedicated SQLite writer. Never roll back the latter
    # by checking out a nested pooled connection during authority verification.
    with state_store.med_laas(wake._STATE_KEY):
        wake._sikker_skrivning()
        records = state_store.load_json(wake._STATE_KEY, None)
        if not isinstance(records, list) or not all(isinstance(r, dict) for r in records):
            return False
        with admission._authority_connection() as conn:
            conn.execute("PRAGMA busy_timeout=100")
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(f"SELECT * FROM inbox_items WHERE id=? AND bruger_id=? AND {_CANDIDATE}",
                               (row_id, owner)).fetchone()
            if row is None:
                return False
            post = db_inbox._post_fra_raekke(row)
            key = source._receipt_key(post)
            binding = post["binding"]
            if not key or binding.get("source_kind") != "self_wakeup":
                return False
            run_id = key["run_id"]
            if not run_id.startswith("autonomous-") or conn.execute(
                "SELECT 1 FROM visible_runs WHERE run_id=?", (run_id,)
            ).fetchone():
                return False
            matches = [r for r in records if r.get("wakeup_id") == binding.get("source_id")]
            if len(matches) != 1:
                return False
            record = matches[0]
            auth = source.parse_record_binding(record)
            if (not auth or auth.scope.owner_id != owner or auth.scope.session_id != row["session_id"]
                    or row["permission_session"] != auth.scope.session_id
                    or row["tool_scope"] != auth.scope.domain
                    or auth != source.authority_from_dict(binding)
                    or record.get("status") != "fired" or record.get("m1_decision")
                    or record.get("consumed_at") or not source.verify_record_fresh_authority(
                        record, require_due=True, require_wake_allowed=True)[0]):
                return False
            archived = record.get("m1_rejected_prestart")
            accepted = record.get("m1_accepted")
            if archived is None and source._same_receipt(accepted, key):
                # Write the compensation first. A crash before SQLite commit
                # resumes from this exact receipt; a second failure stays held.
                record["m1_rejected_prestart"] = dict(accepted, rejected_at=datetime.now(UTC).isoformat())
                record.update(m1_accepted=None, dispatched=False, dispatched_at="")
                state_store.save_json_private(wake._STATE_KEY, records)
            elif (accepted is not None or record.get("dispatched")
                  or not source._same_receipt(archived, key)):
                return False
            changed = conn.execute(
                f"""UPDATE inbox_items SET admission_state='bound', admission_reason='prestart_recovered',
                    claim_token='', claim_expires_at='', admitted_run_id='', source_callback_error='',
                    sidste_vaekning_tur='', sidste_vaekning_at=''
                    WHERE id=? AND claim_token=? AND claim_epoch=? AND admitted_run_id=? AND {_CANDIDATE}""",
                (row_id, key["claim_token"], key["claim_epoch"], run_id))
            if changed.rowcount != 1:
                raise RuntimeError("self-wake prestart reservation changed")
    return True


def recover(owner):
    """Recover a rejected source acknowledgement or a provably unused start."""
    with db_inbox.connect() as conn:
        db_inbox._ensure_skema(conn)
        ids = conn.execute(f"SELECT id FROM inbox_items WHERE bruger_id=? AND {_CANDIDATE} LIMIT 8",
                           (owner,)).fetchall()
        starting = _starting_page(conn, owner)
    for row in starting:
        try:
            if _release_unstarted(dict(row)):
                logger.info("inbox released unused start row=%d", row["id"])
        except Exception as exc:
            logger.warning("inbox start held row=%d error=%s", row["id"], type(exc).__name__)
    for row in ids:
        try:
            if _recover(owner, row[0]):
                logger.info("inbox wake recovered rejected prestart row=%d", row[0])
        except Exception as exc:
            logger.warning("inbox prestart recovery deferred row=%d error=%s", row[0], type(exc).__name__)


_STARTING = """status='aaben' AND kildetype='vaekning' AND origin IN ('self_wakeup','routine')
    AND admission_state='starting' AND admission_reason='' AND claim_expires_at<>''
    AND source_accepted_ack=0 AND source_terminal_ack=0 AND source_callback_error=''
    AND binding_version>0 AND claim_epoch>0 AND claim_token<>'' AND claim_token=sidste_vaekning_tur
    AND admitted_run_id='' AND leveret_til_run_id='' AND leveret_at='' AND afgjort_at=''"""


_START_PAGE_SIZE = 8
_start_cursors: dict[str, tuple[int, int]] = {}
_cursor_lock = Lock()


def _starting_page(conn, owner):
    """Rotate a bounded scan per owner. The cursor is only a scheduling hint.

    Freeze the upper id for each pass so new arrivals cannot starve retries.
    A restart simply scans from the beginning. No cursor authorizes release.
    """
    with _cursor_lock:
        cursor = _start_cursors.get(owner)
    now = datetime.now(UTC).isoformat()
    query = f"SELECT * FROM inbox_items WHERE bruger_id=? AND {_STARTING} AND claim_expires_at<=?"
    order = " ORDER BY id LIMIT ?"
    rows = []
    end = None
    if cursor:
        after, end = cursor
        rows = conn.execute(query + " AND id>? AND id<=?" + order,
                            (owner, now, after, end, _START_PAGE_SIZE)).fetchall()
    if not rows:
        rows = conn.execute(query + order, (owner, now, _START_PAGE_SIZE)).fetchall()
        if len(rows) == _START_PAGE_SIZE:
            end = conn.execute("SELECT MAX(id) FROM inbox_items WHERE bruger_id=? AND status='aaben'",
                               (owner,)).fetchone()[0]
    with _cursor_lock:
        # A concurrent sweep may already have advanced this owner.
        if _start_cursors.get(owner) == cursor:
            if len(rows) == _START_PAGE_SIZE and end and rows[-1]["id"] < end:
                _start_cursors[owner] = (rows[-1]["id"], end)
            else:
                _start_cursors.pop(owner, None)
    return rows


def _unused_source(conn, row, records):
    from core.services import inbox_binding

    post = db_inbox._post_fra_raekke(row)
    binding = post["binding"]
    if (binding.get("source_kind") != row["origin"]
            or not inbox_binding.decision_for_item(post).allowed):
        return False
    if row["kilde_id"] != admission.occurrence_key(
            row["bruger_id"], binding["source_kind"], binding["source_id"], binding["occurrence_id"]):
        return False
    if row["origin"] == "routine":
        return bool(conn.execute("""SELECT 1 FROM routine_runs WHERE run_id=? AND routine_id=?
            AND owner_user_id=? AND status='queued' AND lease_generation=0
            AND COALESCE(lease_holder,'')='' AND COALESCE(lease_expires_at,'')=''
            AND COALESCE(visible_run_id,'')='' AND COALESCE(started_at,'')=''
            AND COALESCE(finished_at,'')='' AND COALESCE(session_id,'') IN ('',?)""",
            (binding["occurrence_id"], binding["source_id"], row["bruger_id"], row["session_id"])
        ).fetchone() and row["task_id"] == binding["occurrence_id"])
    matches = [r for r in records if r.get("wakeup_id") == binding["source_id"]]
    return (len(matches) == 1 and matches[0].get("status") == "fired"
            and not any(matches[0].get(k) for k in ("m1_accepted", "m1_decision", "dispatched",
                                                      "consumed_at", "m1_rejected_prestart")))


def _release_unstarted(old):
    """The starter holds this same reservation until mandatory admission.

    No source effects precede the starting -> accepting CAS. Recheck under
    SQLite's write lock, then invalidate only this exact, expired attempt.
    A late starter cannot admit with its former token, even after re-claim.
    """
    from contextlib import nullcontext
    from core.services.background_start_reservation import reserve_background_start

    start = datetime.fromisoformat(old["sidste_vaekning_at"])
    expiry = datetime.fromisoformat(old["claim_expires_at"])
    if not start < expiry <= datetime.now(UTC) or not old["session_id"]:
        return False
    with reserve_background_start(old["session_id"]) as slot:
        if not slot.acquired:
            return False
        self_wake = old["origin"] == "self_wakeup"
        with state_store.med_laas(wake._STATE_KEY) if self_wake else nullcontext():
            records = state_store.load_json(wake._STATE_KEY, None) if self_wake else []
            with admission._authority_connection() as conn:
                conn.execute("PRAGMA busy_timeout=100")
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(f"SELECT * FROM inbox_items WHERE id=? AND {_STARTING}",
                                   (old["id"],)).fetchone()
                if not row or dict(row) != old:
                    return False
                if conn.execute("""SELECT 1 FROM visible_runs WHERE run_id=? OR
                    (session_id=? AND (status='running' OR started_at>=? OR finished_at>=?)) LIMIT 1""",
                    (row["task_id"], row["session_id"], row["sidste_vaekning_at"],
                     row["sidste_vaekning_at"])).fetchone() or not _unused_source(conn, row, records):
                    return False
                return conn.execute(f"""UPDATE inbox_items SET admission_state='bound',
                    admission_reason='expired_before_admission', claim_token='', claim_expires_at='',
                    sidste_vaekning_tur='', sidste_vaekning_at=''
                    WHERE id=? AND claim_token=? AND claim_epoch=? AND {_STARTING}""",
                    (old["id"], old["claim_token"], old["claim_epoch"])).rowcount == 1
