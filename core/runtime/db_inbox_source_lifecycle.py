"""Replayable source receipts on the canonical inbox occurrence, never a queue."""
from core.runtime import db_inbox as db
from core.runtime.db_inbox_admission import _same_claim

EVENT_COLUMNS = {'accepted': 'source_accepted_ack', 'terminal': 'source_terminal_ack'}


def _read(claim, run_id, event):
    with db.connect() as conn:
        db._ensure_skema(conn)
        row = conn.execute('SELECT * FROM inbox_items WHERE bruger_id=? AND kilde_id=?',
                           (claim['bruger_id'], claim['kilde_id'])).fetchone()
        if not _same_claim(row, claim) or row['admitted_run_id'] != run_id:
            return None
        if row['admission_state'] not in ({'accepting', 'accepted', 'terminal'} if event == 'accepted' else {'terminal'}):
            return None
        return db._post_fra_raekke(row)


def _ack(post, event):
    column = EVENT_COLUMNS[event]
    with db.connect() as conn:
        db._ensure_skema(conn)
        return conn.execute(f'UPDATE inbox_items SET {column}=1,source_callback_error=\'\' '
            'WHERE bruger_id=? AND kilde_id=? AND claim_token=? AND claim_epoch=? AND binding_version=? AND admitted_run_id=? AND admission_state=?',
            (post['bruger_id'], post['kilde_id'], post['claim_token'], post['claim_epoch'], post['binding_version'],
             post['admitted_run_id'], post['admission_state'])).rowcount == 1


def _failure(claim, run_id, reason):
    try:
        with db.connect() as conn:
            db._ensure_skema(conn)
            conn.execute('UPDATE inbox_items SET source_callback_error=? WHERE bruger_id=? '
                'AND kilde_id=? AND claim_token=? AND claim_epoch=? AND binding_version=? AND admitted_run_id=?',
                (reason, claim['bruger_id'], claim['kilde_id'], claim['claim_token'],
                 claim['claim_epoch'], claim['binding_version'], run_id))
    except Exception:
        pass  # The unacknowledged column survives even if error recording fails.


def deliver(claim, *, run_id, event):
    """Callback is idempotent by exact claim/run/event; failed ack stays replayable.

    No source callback executes for a stale claim. Source implementations must
    commit their effect and receipt together, because our ack can fail afterward.
    """
    if event not in EVENT_COLUMNS:
        return False
    try:
        post = _read(claim, run_id, event)
        if post is None:
            return False
        if str(post.get(EVENT_COLUMNS[event]) or '0') == '1':
            return True
        if event == 'terminal' and str(post.get('source_accepted_ack') or '0') != '1':
            return False
        from core.services.inbox_source_adapters import source_event
        if not source_event(post, event):
            _failure(claim, run_id, event + ':source_effect_deferred')
            return False
        acknowledged = _ack(post, event)
        if not acknowledged:
            _failure(claim, run_id, event + ':ack_conflict')
        return acknowledged
    except Exception as exc:
        # The unacknowledged column is the durable reconciliation intent. Do
        # not clear or release the admitted claim after any uncertain failure.
        _failure(claim, run_id, event + ':' + type(exc).__name__)
        return False


def reconcile(owner):
    """Replay admitted receipts only; incomplete/rejected pre-start stays held."""
    with db.connect() as conn:
        db._ensure_skema(conn)
        rows = conn.execute("SELECT * FROM inbox_items WHERE bruger_id=? AND admitted_run_id!='' "
            "AND admission_state IN ('accepted','terminal') "
            "AND (source_accepted_ack=0 OR (admission_state='terminal' AND source_terminal_ack=0))",
            (owner,)).fetchall()
    for row in rows:
        post = db._post_fra_raekke(row)
        if deliver(post, run_id=post['admitted_run_id'], event='accepted') and post['admission_state'] == 'terminal':
            deliver(post, run_id=post['admitted_run_id'], event='terminal')
