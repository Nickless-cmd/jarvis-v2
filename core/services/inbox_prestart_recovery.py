"""Recover a self-wake rejected *before* thread start after its receipt was saved.

Only park_prestart_claim writes this reason. An expired lease, missing visible
run or session idleness alone must never re-arm a wake. Leave all ambiguous
and terminal admissions fenced for explicit review.
"""
from datetime import UTC, datetime
import logging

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
    """Retry a confirmed SQLite acknowledgement loss once via normal admission."""
    with db_inbox.connect() as conn:
        db_inbox._ensure_skema(conn)
        ids = conn.execute(f"SELECT id FROM inbox_items WHERE bruger_id=? AND {_CANDIDATE} LIMIT 8",
                           (owner,)).fetchall()
    for row in ids:
        try:
            if _recover(owner, row[0]):
                logger.info("inbox wake recovered rejected prestart row=%d", row[0])
        except Exception as exc:
            logger.warning("inbox prestart recovery deferred row=%d error=%s", row[0], type(exc).__name__)
