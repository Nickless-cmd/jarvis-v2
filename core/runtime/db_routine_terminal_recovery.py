"""Repair a parked inbox projection only from the same claim's settled source receipts."""
from __future__ import annotations

import json
import logging
import sqlite3
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger(__name__)

_WAKE = (
    "SELECT i.id, i.bruger_id, i.kilde_id, i.claim_token, i.claim_epoch, "
    "i.binding_version, i.admitted_run_id, v.status AS run_status "
    "FROM inbox_items i JOIN visible_runs v ON v.run_id = i.admitted_run_id "
    "AND v.user_id = i.bruger_id AND v.session_id = i.session_id "
    "WHERE i.origin = 'self_wakeup' AND i.admission_state = 'needs_reconcile' "
    "AND i.admitted_run_id != '' AND i.source_accepted_ack = 1 "
    "AND i.source_terminal_ack = 0 AND i.permission_session = i.session_id "
    "AND v.status IN ('interrupted', 'completed', 'failed', 'cancelled') "
    "AND v.finished_at != ''"
)

_CANDIDATES = """
SELECT i.id, i.bruger_id, i.session_id, i.kilde_id, i.binding_json, i.claim_epoch,
       r.definition_snapshot_enc, i.binding_version, i.claim_token, i.admitted_run_id, r.run_id, r.routine_id, r.status,
       r.lease_holder, r.lease_generation, r.result_enc, v.status AS outcome,
       a.event_id AS accept_id, a.payload_enc AS accepted, t.event_id AS terminal_id,
       t.payload_enc AS terminal
FROM inbox_items i
JOIN routine_runs r ON r.run_id=i.task_id AND r.visible_run_id=i.admitted_run_id
   AND r.session_id=i.session_id AND r.owner_user_id=i.bruger_id
JOIN visible_runs v ON v.run_id=i.admitted_run_id AND v.user_id=i.bruger_id AND v.session_id=i.session_id
JOIN routine_run_events a ON a.run_id=r.run_id AND a.kind='inbox_accepted' AND a.terminal=0
   AND a.created_at=r.started_at
JOIN routine_run_events t ON t.run_id=r.run_id AND t.kind=r.status AND t.terminal=1
   AND t.created_at=r.finished_at AND t.seq>a.seq
WHERE i.origin='routine' AND i.kildetype='vaekning' AND i.status='aaben'
   AND i.admission_state='needs_reconcile' AND i.source_accepted_ack=1 AND i.source_terminal_ack=0
   AND i.permission_session=i.session_id AND i.session_id!='' AND i.admitted_run_id!=''
   AND r.status IN ('succeeded','failed','cancelled') AND r.lease_generation>0
   AND v.finished_at!='' AND v.started_at!=''
   AND NOT EXISTS (SELECT 1 FROM routine_runs x WHERE x.visible_run_id=r.visible_run_id AND x.run_id!=r.run_id)
   AND NOT EXISTS (SELECT 1 FROM routine_tool_effects e WHERE e.run_id=r.run_id
                   AND e.status IN ('outcome_unknown','dispatching'))
"""


def _proven(conn: sqlite3.Connection, row: sqlite3.Row) -> bool:
    from core.runtime.db_inbox_admission import occurrence_key
    from core.runtime.db_routine_inbox import _open_json_readonly
    from core.services import inbox_binding, routine_inbox_adapter as source
    from core.services.routine_crypto import _read_existing_owner_key

    owner, sid, rid = row["bruger_id"], row["session_id"], row["run_id"]
    fields = source._claim_fields(dict(row))
    if not fields or source._lease_holder(*fields) != row["lease_holder"]:
        return False
    if row["kilde_id"] != occurrence_key(owner, "routine", row["routine_id"], rid):
        return False
    if row["accept_id"] != f"{rid}:inbox-accepted:{source._receipt_digest(*fields, 'accepted')}":
        return False
    if row["terminal_id"] != f"{rid}:inbox-terminal:{source._receipt_digest(*fields, 'terminal')}":
        return False
    outcome = {"succeeded": "completed", "failed": "failed", "cancelled": "cancelled"}[row["status"]]
    if row["outcome"] != outcome:
        return False
    try:
        binding = inbox_binding.authority_from_dict(json.loads(row["binding_json"]))
        if (binding.source_kind != "routine" or binding.source_id != row["routine_id"]
                or binding.occurrence_id != rid or binding.scope.owner_id != owner
                or binding.scope.session_id != sid or type(binding.revision) is not int):
            return False
        key = _read_existing_owner_key(owner, conn=conn)
        snapshot = _open_json_readonly(owner, row["definition_snapshot_enc"], key=key)
        scope, booking = source._extract_booking(snapshot, routine_id=row["routine_id"], owner=owner)
        if (scope != binding.scope or binding.revision != booking["revision"]
                or binding.authority_ref != booking["authority_ref"] or binding.lineage != booking["lineage"]
                or binding.wake_allowed is not True or booking["wake_allowed"] is not True
                or binding.active is not True):
            return False
        accepted, terminal, result = (
            _open_json_readonly(owner, row[name], key=key)
            for name in ("accepted", "terminal", "result_enc")
        )
    except Exception:  # Incomplete binding or unreadable receipts cannot establish settlement.
        return False
    token, epoch, version, visible = fields
    common = {"session_id": sid, "visible_run_id": visible, "booking_revision": binding.revision,
              "lease_generation": row["lease_generation"]}
    return (
        accepted == {**common, "claim_token": token, "claim_epoch": epoch, "binding_version": version}
        and result == {**common, "outcome": outcome}
        and isinstance(terminal, dict) and terminal.get("visible_run_id") == visible
        and terminal.get("diagnostic_code") == ("" if outcome == "completed" else outcome)
    )


def _optional_rows(conn: sqlite3.Connection, query: str) -> list[sqlite3.Row]:
    """The routine tables and inbox tables can be initialized independently."""
    try:
        return conn.execute(query).fetchall()
    except sqlite3.OperationalError as exc:
        if str(exc).startswith("no such table:"):
            return []
        raise


def settle_terminal_needs_reconcile(*, now: str | None = None) -> list[dict[str, Any]]:
    """Require matching receipts for routine recovery and preserve self-wakeup callbacks."""
    from core.runtime import db_inbox as db
    from core.runtime.db_routine_inbox import _writer_connection

    stamp = now or datetime.now(UTC).isoformat()
    statuses = {"completed": db.STATUS_DONE, "failed": db.STATUS_FEJLET, "cancelled": db.STATUS_DROP}
    settled: list[dict[str, Any]] = []
    wake_claims: list[tuple[dict[str, Any], str]] = []
    with _writer_connection() as conn:
        # Optional schemas are created by their owners. No DDL or writer lock on an idle poll.
        candidates = _optional_rows(conn, _CANDIDATES)
        # Key lookup and reading sealed payloads must not block other writers.
        proof = {row["id"]: row for row in candidates if _proven(conn, row)}
        if not proof and not _optional_rows(conn, _WAKE + " LIMIT 1"):
            return []
        conn.execute("BEGIN IMMEDIATE")
        try:
            for row in (conn.execute(_CANDIDATES).fetchall() if proof else []):
                if proof.get(row["id"]) != row:
                    continue
                outcome = row["outcome"]
                cur = conn.execute(
                    "UPDATE inbox_items SET admission_state='terminal', status=?, "
                    "afgjort_at=?, afgjort_grund=?, source_terminal_ack=1, "
                    "source_callback_error='', admission_reason='reconciled_terminal_run' "
                    "WHERE id=? AND admission_state='needs_reconcile'",
                    (statuses[outcome], stamp, outcome, row["id"]),
                )
                if cur.rowcount == 1:
                    settled.append({"inbox_id": row["id"], "run_id": row["run_id"], "grund": outcome})
            wake_rows = _optional_rows(conn, _WAKE)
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
