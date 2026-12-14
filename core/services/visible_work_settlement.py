"""Reconcile work projections from terminal parent runs in the same transaction."""
from __future__ import annotations


def settle_terminal_work(conn, *, run_id: str | None = None) -> dict[str, int]:
    """Settle only nonterminal projections; preserve existing completion timestamps.

    With no run_id this is an explicit, idempotent historical repair. It never
    changes parent runs, already terminal projections, or recoverable parents.
    The caller owns the transaction; no independent connection or side effects.
    """
    counts = {}
    for table in ('visible_work_units', 'visible_work_notes'):
        query = f"""
            UPDATE {table} AS work
            SET status = (SELECT status FROM visible_runs WHERE run_id = work.run_id),
                finished_at = CASE WHEN COALESCE(work.finished_at, '') = ''
                    THEN (SELECT finished_at FROM visible_runs WHERE run_id = work.run_id)
                    ELSE work.finished_at END
            WHERE work.status IN ('running', 'recovering')
              AND EXISTS (SELECT 1 FROM visible_runs AS parent
                  WHERE parent.run_id = work.run_id
                    AND parent.status IN ('completed', 'failed', 'interrupted')
                    AND COALESCE(parent.finished_at, '') != '')
        """
        args = ()
        if run_id is not None:
            query += ' AND work.run_id = ?'
            args = (run_id,)
        counts[table] = conn.execute(query, args).rowcount
    return counts
