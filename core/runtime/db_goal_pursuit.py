"""SQLite-lager for Active Pursuit — fra langsigtet mål til arbejdsskridt og evaluering.

Én tabel, koblet direkte til de eksisterende tabeller uden at skabe et parallelsystem:
- ``goal_pursuit_steps.goal_id`` peger på ``long_horizon_goals.goal_id``
- ``goal_pursuit_steps.initiative_id`` peger på ``runtime_initiatives.initiative_id``

Hver række bærer ét afgrænset arbejdsskridt for ét aktivt mål, dets udgangspunkt
(``baseline_progress_pct`` + antal reelle fremskridtsopdateringer) samt evalueringen
af om skridtet faktisk flyttede målet — og ``next_step_hint`` så næste tur og næste
pursuit-cyklus kan bygge videre på resultatet.
"""
from __future__ import annotations

import sqlite3
import uuid
from datetime import UTC, datetime
from typing import Any

from core.runtime import db_core

VALID_PURSUIT_STATUSES = frozenset({"open", "evaluated", "superseded", "abandoned"})
VALID_PURSUIT_OUTCOMES = frozenset(
    {
        "",
        "moved",
        "no_movement",
        "axis_redefined",
        "measurement_gap",
        "declined",
        "expired",
        "blocked",
        "abandoned",
    }
)


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _new_step_id() -> str:
    return f"pursuit_{uuid.uuid4().hex[:12]}"


def _ensure_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS goal_pursuit_steps (
            step_id TEXT PRIMARY KEY,
            goal_id TEXT NOT NULL,
            step_title TEXT NOT NULL,
            rationale TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'open',
            initiative_id TEXT NOT NULL DEFAULT '',
            baseline_progress_pct INTEGER NOT NULL DEFAULT 0,
            baseline_update_count INTEGER NOT NULL DEFAULT 0,
            baseline_axis TEXT NOT NULL DEFAULT '',
            evaluated_progress_pct INTEGER,
            progress_delta INTEGER,
            initiative_status TEXT NOT NULL DEFAULT '',
            moved_goal INTEGER NOT NULL DEFAULT 0,
            outcome TEXT NOT NULL DEFAULT '',
            evaluation_note TEXT NOT NULL DEFAULT '',
            next_step_hint TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            evaluated_at TEXT,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_goal_pursuit_goal_status "
        "ON goal_pursuit_steps (goal_id, status, created_at DESC)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_goal_pursuit_status_created "
        "ON goal_pursuit_steps (status, created_at DESC)"
    )
    # `baseline_axis` (13/12-2026): nævneren ved skridtets start. Uden den kan et
    # skridt få æren for et spring der kom fra en omdefineret nævner — målt i nat:
    # 3 af 3 «moved» var netop det. Tom betyder «ukendt» og slår aldrig alarm.
    from core.runtime.db_goals import _ensure_column

    _ensure_column(conn, "goal_pursuit_steps", "baseline_axis", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(conn, "goal_pursuit_steps", "baseline_measured", "INTEGER NOT NULL DEFAULT 1")


def _row_to_step(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    d = dict(row)
    d["moved_goal"] = bool(d.get("moved_goal"))
    return d


def create_pursuit_step(
    *,
    goal_id: str,
    step_title: str,
    rationale: str = "",
    initiative_id: str = "",
    baseline_progress_pct: int = 0,
    baseline_update_count: int = 0,
    baseline_axis: str = "",
    baseline_measured: bool = True,
) -> dict[str, Any]:
    """Opret ét nyt åbent arbejdsskridt for et langsigtet mål."""
    gid = str(goal_id or "").strip()
    title = str(step_title or "").strip()[:200]
    if not gid:
        raise ValueError("goal_id is required")
    if not title:
        raise ValueError("step_title is required")

    step_id = _new_step_id()
    now = _now_iso()
    with db_core.connect() as conn:
        _ensure_tables(conn)
        conn.execute(
            """
            INSERT INTO goal_pursuit_steps (
                step_id, goal_id, step_title, rationale, status, initiative_id,
                baseline_progress_pct, baseline_update_count, baseline_axis, baseline_measured,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, 'open', ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                step_id,
                gid,
                title,
                str(rationale or "").strip()[:400],
                str(initiative_id or "").strip(),
                max(0, min(100, int(baseline_progress_pct))),
                max(0, int(baseline_update_count)),
                str(baseline_axis or "").strip()[:40],
                int(baseline_measured),
                now,
                now,
            ),
        )
        conn.commit()
    created = get_pursuit_step(step_id)
    if created is None:
        raise RuntimeError(f"failed to read back created pursuit step {step_id}")
    return created


def attach_initiative(step_id: str, initiative_id: str) -> dict[str, Any] | None:
    """Bind det registrerede runtime_initiatives-id til et pursuit-skridt."""
    now = _now_iso()
    with db_core.connect() as conn:
        _ensure_tables(conn)
        cur = conn.execute(
            """
            UPDATE goal_pursuit_steps
               SET initiative_id = ?, updated_at = ?
             WHERE step_id = ?
            """,
            (str(initiative_id or "").strip(), now, step_id),
        )
        conn.commit()
    if (cur.rowcount or 0) == 0:
        return None
    return get_pursuit_step(step_id)


def get_pursuit_step(step_id: str) -> dict[str, Any] | None:
    with db_core.connect() as conn:
        _ensure_tables(conn)
        row = conn.execute(
            "SELECT * FROM goal_pursuit_steps WHERE step_id = ?",
            (step_id,),
        ).fetchone()
    if row is None:
        return None
    return _row_to_step(row)


def get_open_pursuit_step(goal_id: str | None = None) -> dict[str, Any] | None:
    """Returnér seneste åbne skridt — for ét mål eller på tværs af alle mål."""
    with db_core.connect() as conn:
        _ensure_tables(conn)
        if goal_id is not None:
            row = conn.execute(
                """
                SELECT * FROM goal_pursuit_steps
                 WHERE goal_id = ? AND status = 'open'
                 ORDER BY created_at DESC LIMIT 1
                """,
                (str(goal_id),),
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT * FROM goal_pursuit_steps
                 WHERE status = 'open'
                 ORDER BY created_at DESC LIMIT 1
                """
            ).fetchone()
    if row is None:
        return None
    return _row_to_step(row)


def list_pursuit_steps(
    *,
    goal_id: str | None = None,
    status: str | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if goal_id is not None:
        clauses.append("goal_id = ?")
        params.append(str(goal_id))
    if status is not None and status != "all":
        clauses.append("status = ?")
        params.append(str(status))
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(max(1, min(int(limit), 200)))
    with db_core.connect() as conn:
        _ensure_tables(conn)
        rows = conn.execute(
            f"SELECT * FROM goal_pursuit_steps {where} "
            "ORDER BY created_at DESC LIMIT ?",
            params,
        ).fetchall()
    return [_row_to_step(r) for r in rows]


def record_pursuit_evaluation(
    *,
    step_id: str,
    evaluated_progress_pct: int,
    progress_delta: int,
    initiative_status: str,
    moved_goal: bool,
    outcome: str,
    evaluation_note: str,
    next_step_hint: str,
    new_status: str = "evaluated",
) -> dict[str, Any] | None:
    """Gem målingen af om skridtet flyttede målet, samt næste-skridt-hint til næste tur."""
    if new_status not in VALID_PURSUIT_STATUSES:
        raise ValueError(f"invalid pursuit status: {new_status}")
    if outcome not in VALID_PURSUIT_OUTCOMES:
        raise ValueError(f"invalid pursuit outcome: {outcome}")

    now = _now_iso()
    with db_core.connect() as conn:
        _ensure_tables(conn)
        cur = conn.execute(
            """
            UPDATE goal_pursuit_steps
               SET status = ?,
                   evaluated_progress_pct = ?,
                   progress_delta = ?,
                   initiative_status = ?,
                   moved_goal = ?,
                   outcome = ?,
                   evaluation_note = ?,
                   next_step_hint = ?,
                   evaluated_at = ?,
                   updated_at = ?
             WHERE step_id = ?
            """,
            (
                new_status,
                max(0, min(100, int(evaluated_progress_pct))),
                int(progress_delta),
                str(initiative_status or "").strip()[:60],
                1 if moved_goal else 0,
                outcome,
                str(evaluation_note or "").strip()[:600],
                str(next_step_hint or "").strip()[:400],
                now,
                now,
                step_id,
            ),
        )
        conn.commit()
    if (cur.rowcount or 0) == 0:
        return None
    return get_pursuit_step(step_id)


def count_pursuit_steps(goal_id: str) -> int:
    """Antal pursuit-skridt NOGENSINDE oprettet for målet.

    Målt 13/12-2026: `derive_next_step` udledte «runde N» af hvor mange
    evaluerede skridt der var i vinduet (`list_pursuit_steps(limit=5)`), ikke
    af historikken. Målet havde 156 skridt, men hvert nyt skridt hed «runde 5»
    — fordi vinduet var fem. Tallet var altså vinduesstørrelsen, ikke
    forsøgsnummeret, og det stod i titlen på hver tur i Bjørns kø.
    """
    with db_core.connect() as conn:
        _ensure_tables(conn)
        row = conn.execute(
            "SELECT COUNT(*) AS c FROM goal_pursuit_steps WHERE goal_id = ?",
            (str(goal_id),),
        ).fetchone()
    return int(row["c"] if row else 0)


def count_progress_updates(goal_id: str) -> int:
    """Antal målte fremskridtsopdateringer (``progress_delta IS NOT NULL``) for et mål."""
    from core.runtime.db_goals import _ensure_tables as ensure_goals_tables

    with db_core.connect() as conn:
        ensure_goals_tables(conn)
        row = conn.execute(
            """
            SELECT COUNT(*) AS c
              FROM long_horizon_goal_updates
             WHERE goal_id = ? AND progress_delta IS NOT NULL
            """,
            (str(goal_id),),
        ).fetchone()
    return int(row["c"] if row else 0)
