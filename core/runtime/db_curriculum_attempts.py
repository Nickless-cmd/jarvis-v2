"""Curriculum run attempts — the persistent link intervention → execution attempt.

Phase 1 of the epistemic feedback loop (2026-12-01). The loop could not be
closed because nothing durable connected a curriculum intervention to the
autonomous run it actually produced.

## Why this is a separate relation and not a field

The link was measured missing on 1/12-2026: ``source_id=task_id or run.run_id``
is written **only** in the failure branch (``report_background_outcome``), so a
successful curriculum run left no connection anywhere.

Three existing fields were checked before adding a relation, and each was
rejected for a concrete reason:

* ``runtime_tasks.artifact_ref`` is ONE field on ONE row and is rewritten by
  every ``update_task``. It cannot carry "this intervention was executed three
  times, with these three run ids". It also holds ``run:work:<task_id>`` — a
  task id wearing a run prefix — so it is not a run identity to begin with.
  It is left untouched: changing its value would be a silent re-meaning for
  every reader.
* ``runtime_tasks.origin_ref`` is already the heartbeat run id. It keeps that
  meaning; the curriculum link does not borrow it.
* ``run_id_aliases`` means wrapper → inner for the SAME turn. Writing a
  task id into it would make ``konflikter()`` report false contract breaches
  and would give one field two meanings — exactly the mistake this module
  exists to avoid.

So the link lives in its own relation, keyed by ``(task_id, run_id)``.

## Identity contract

* ``task_id`` is the authoritative **intervention** identity. Unchanged.
* ``run_id`` is the authoritative identity of ONE **execution attempt**.
* Attempts are **append-only**. A retry, an interruption or a restart adds a
  row; it never rewrites an older one. History is therefore preserved by
  construction, not by convention.
* ``UNIQUE(task_id, run_id)`` makes a repeated delivery of the same callback
  idempotent: the same attempt delivered twice yields one row, and the
  original ``started_at`` is kept because ``INSERT OR IGNORE`` leaves the
  existing row alone.

One intervention may have several attempts; one domain may have several
interventions. Both are represented without any field carrying two identities.

## What this relation does NOT claim

An attempt row means the run was **created**. It says nothing about whether it
started, finished, produced a result, or was evaluated. Those are separate
lifecycle facts owned by ``visible_runs`` (status/finished_at) and
``runtime_action_outcomes`` (produced work). Dispatch success is not learning.

Historical tasks are deliberately NOT backfilled. A task from before this
relation existed has no verifiable run identity, and assigning one by
inference would be an invented identity. ``list_attempts`` returns an empty
list for them, which is the honest answer.

## Write and read chain

Written from the ``started_callback`` of ``start_autonomous_run`` — the moment
the run is born, before the worker thread does anything — so the row exists
even if the caller crashes immediately afterwards. Read by Mission Control
(``/learning-curriculum``) so the connection is observable before it is allowed
to influence any curriculum decision.
"""
from __future__ import annotations

import logging
import sqlite3
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger(__name__)


def _ensure(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS curriculum_run_attempts (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id    TEXT NOT NULL,
            run_id     TEXT NOT NULL,
            domain     TEXT NOT NULL DEFAULT '',
            session_id TEXT NOT NULL DEFAULT '',
            started_at TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(task_id, run_id)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_curriculum_attempts_task"
        " ON curriculum_run_attempts(task_id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_curriculum_attempts_domain"
        " ON curriculum_run_attempts(domain)"
    )


def record_attempt(
    task_id: str,
    run_id: str,
    *,
    domain: str = "",
    session_id: str = "",
    started_at: str | None = None,
) -> str:
    """Append one execution attempt. Returner ``created`` / ``existing`` / ``failed``.

    Tre udfald, fordi kalderen skal kunne skelne dem: ``existing`` er den samme
    kendsgerning leveret igen, mens ``failed`` er en MANGLENDE forbindelse der
    skal være synlig. En boolsk retur ville smelte de to sammen og gøre en tabt
    forbindelse tavs — samme fejlklasse som en gate ingen tilstand kan opfylde.

    Idempotent: samme ``(task_id, run_id)`` leveret igen giver ``existing`` og
    rører ikke den eksisterende række — det oprindelige ``started_at`` bevares,
    fordi det er den samme kendsgerning, ikke en ny.

    Self-safe som ``db_tempo``: en forbindelse der ikke kan skrives må ikke
    vælte det run den beskriver. Fejlen logges og returneres som ``failed``.
    """
    opgave = str(task_id or "").strip()
    run = str(run_id or "").strip()
    if not opgave or not run:
        return "failed"
    nu = datetime.now(UTC).isoformat()
    try:
        # Lazy: en modul-bundet `connect` holder en kopi fra den modul-instans der
        # var importeret dengang, og `isolated_runtime` reloader `db_core`. Se
        # tests/conftest.py::_afvis_skrivning_til_prod_db for det målte tilfælde.
        from core.runtime.db_core import connect

        with connect() as conn:
            _ensure(conn)
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO curriculum_run_attempts
                    (task_id, run_id, domain, session_id, started_at, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    opgave,
                    run,
                    str(domain or "").strip(),
                    str(session_id or "").strip(),
                    str(started_at or nu),
                    nu,
                ),
            )
            return "created" if cur.rowcount else "existing"
    except Exception:  # noqa: BLE001 — en måling må ikke vælte det den måler
        logger.warning(
            "curriculum-attempt kunne ikke gemmes (task=%s run=%s)",
            opgave,
            run,
            exc_info=True,
        )
        return "failed"


def list_attempts(
    *,
    task_id: str | None = None,
    domain: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Returnér forsøg, ældste først. Tom liste = ingen verificerbar run-identitet."""
    clauses: list[str] = []
    params: list[object] = []
    if task_id:
        clauses.append("task_id = ?")
        params.append(str(task_id).strip())
    if domain:
        clauses.append("domain = ?")
        params.append(str(domain).strip())
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    try:
        from core.runtime.db_core import connect

        with connect() as conn:
            _ensure(conn)
            rows = conn.execute(
                f"""
                SELECT id, task_id, run_id, domain, session_id, started_at, created_at
                FROM curriculum_run_attempts
                {where_sql}
                ORDER BY id ASC
                LIMIT ?
                """,
                (*params, max(int(limit), 1)),
            ).fetchall()
    except Exception:  # noqa: BLE001
        logger.warning("curriculum-attempts kunne ikke læses", exc_info=True)
        return []
    return [dict(row) for row in rows]


def attempt_count(task_id: str) -> int:
    """Antal registrerede udførelsesforsøg for én intervention."""
    opgave = str(task_id or "").strip()
    if not opgave:
        return 0
    try:
        from core.runtime.db_core import connect

        with connect() as conn:
            _ensure(conn)
            row = conn.execute(
                "SELECT COUNT(*) FROM curriculum_run_attempts WHERE task_id = ?",
                (opgave,),
            ).fetchone()
    except Exception:  # noqa: BLE001
        logger.warning("curriculum-attempts kunne ikke tælles", exc_info=True)
        return 0
    return int(row[0]) if row else 0
