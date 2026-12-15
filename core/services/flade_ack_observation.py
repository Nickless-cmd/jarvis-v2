"""Partial observations of retained durable offers, never ACK authority.

No endpoint exposes this helper: callers must independently authorize the
scope under the same SQLite snapshot. Missing tickets and deleted/expired
rows make the total number of offers unknowable.
"""
from __future__ import annotations

import time

from core.services.flade_render_ack_state import RunScope


def retained_cohort_locked(conn, scope: RunScope) -> dict:
    """Aggregate a previously authorized scope without returning identifiers."""
    if not isinstance(scope, RunScope) or not conn.in_transaction:
        raise ValueError('authorized snapshot required')
    from core.services.routine_pause_authority_epoch import verify_shared
    verify_shared(conn)
    rows = conn.execute('''SELECT t.observation, COUNT(*) FROM flade_late_tickets t
        JOIN chat_sessions s ON s.session_id=t.session_id AND s.id=t.session_generation
          AND s.flade_authority_epoch=t.authority_epoch AND s.owner_user_id=t.principal
        JOIN users u ON u.user_id=t.principal AND u.workspace=t.workspace AND u.deleted_at IS NULL
        WHERE t.principal=? AND t.workspace=? AND t.session_id=? AND t.run_id=?
          AND t.terminal=1 AND t.expires>?
        GROUP BY t.observation''',
        (scope.principal, scope.workspace, scope.session, scope.run, time.time())).fetchall()
    counts = {'unknown': 0, 'rendered': 0, 'interactive_ready': 0, 'render_failed': 0}
    for outcome, count in rows:
        # An unrecognized observation can never become success.
        key = outcome if outcome in counts else 'unknown'
        counts[key] += count
    return {'coverage': 'partial', 'total_offers': None, 'retained': sum(counts.values()), 'client_reports': counts}
