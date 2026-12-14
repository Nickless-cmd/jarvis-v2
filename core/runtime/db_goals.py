"""Long-horizon goals store — persistent objectives Jarvis carries across sessions.

Two tables:
- long_horizon_goals: one row per goal (title, status, progress, metadata)
- long_horizon_goal_updates: append-only log of progress notes

Goals are meant to outlive a single conversation. They surface in the
heartbeat so Jarvis stays oriented toward them between interactions.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import UTC, datetime
from typing import Any

from core.runtime.db import connect


VALID_STATUSES = {"active", "paused", "completed", "abandoned"}


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, decl: str) -> None:
    """Tilføj en kolonne til en tabel der allerede findes.

    ``CREATE TABLE IF NOT EXISTS`` gør intet ved en base der findes i forvejen,
    så en ny kolonne kræver en ALTER. Tabel- og kolonnenavnene her er konstanter
    i denne fil, ikke input.
    """
    cols = {str(r[1]) for r in conn.execute(f"PRAGMA table_info({table})")}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")


def _ensure_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS long_horizon_goals (
            goal_id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            description TEXT,
            status TEXT NOT NULL DEFAULT 'active',
            priority INTEGER NOT NULL DEFAULT 50,
            progress_pct INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            target_date TEXT,
            completed_at TEXT,
            latest_note TEXT,
            tags TEXT,
            created_by TEXT
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_goals_status "
        "ON long_horizon_goals (status, priority DESC, updated_at DESC)"
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS long_horizon_goal_updates (
            update_id TEXT PRIMARY KEY,
            goal_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            note TEXT NOT NULL,
            progress_delta INTEGER,
            source TEXT,
            axis TEXT,
            FOREIGN KEY (goal_id) REFERENCES long_horizon_goals(goal_id)
        )
        """
    )
    # `axis` (13/12-2026): hvilken nævner `progress_pct` blev målt på. Uden den
    # er rækkefølgen 20 → 27 → 55 → 56 udefinerbar for enhver læser — også mig
    # selv en uge senere: tre af springene kom fra en omdefineret nævner, ikke
    # fra ændret adfærd.
    _ensure_column(conn, "long_horizon_goal_updates", "axis", "TEXT")
    _ensure_column(conn, "long_horizon_goal_updates", "progress_measured", "INTEGER")
    # `progress_measured` (14/12-2026): progress_pct er INTEGER NOT NULL, så
    # «dækningen kan ikke måles» kunne ikke skrives — den gamle 20 stod fast og
    # læste som en måling. 0 = ikke målt (progress_pct er da en neutral 0, ikke
    # et tal); 1 = målt. Eksisterende rækker er målte.
    _ensure_column(
        conn, "long_horizon_goals", "progress_measured", "INTEGER NOT NULL DEFAULT 1"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_goal_updates_goal "
        "ON long_horizon_goal_updates (goal_id, created_at DESC)"
    )


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def create_goal(
    *,
    title: str,
    description: str | None = None,
    priority: int = 50,
    target_date: str | None = None,
    tags: list[str] | None = None,
    created_by: str | None = None,
) -> dict[str, Any]:
    goal_id = _new_id("goal")
    now = _now_iso()
    tags_json = json.dumps(list(tags)) if tags else None
    with connect() as conn:
        _ensure_tables(conn)
        conn.execute(
            """
            INSERT INTO long_horizon_goals (
                goal_id, title, description, status, priority, progress_pct,
                created_at, updated_at, target_date, tags, created_by
            ) VALUES (?, ?, ?, 'active', ?, 0, ?, ?, ?, ?, ?)
            """,
            (
                goal_id,
                title.strip(),
                (description or "").strip() or None,
                max(0, min(100, int(priority))),
                now,
                now,
                target_date,
                tags_json,
                created_by,
            ),
        )
        conn.commit()
    return get_goal(goal_id) or {}


def append_goal_update(
    *,
    goal_id: str,
    note: str,
    progress_delta: int | None = None,
    source: str | None = None,
    new_status: str | None = None,
    axis: str | None = None,
    absolute_progress: int | None = None,
    measured: bool = True,
) -> dict[str, Any] | None:
    """Append a progress note and optionally bump progress/status.

    ``axis`` navngiver nævneren tallet blev målt på. ``absolute_progress``
    sætter tallet direkte i stedet for at lægge et delta til: bruges når aksen
    er skiftet, hvor et delta ville påstå en bevægelse der ikke skete.

    ``measured=False`` markerer målet «ikke målt»: progress_pct nulstilles til
    en neutral 0 og ``progress_measured`` sættes til 0, så den gamle procent
    ikke længere læses som en måling. Et senere kald med delta/absolut tal
    sætter målet som målt igen (delta regnes fra 0 mens målet er «ikke målt»).
    En ren note uden tal rører ikke flaget.
    """
    goal = get_goal(goal_id)
    if not goal:
        return None
    update_id = _new_id("gup")
    now = _now_iso()
    was_measured = int(goal.get("progress_measured", 1) if goal.get("progress_measured") is not None else 1)
    new_progress = int(goal.get("progress_pct") or 0) if was_measured else 0
    new_measured = was_measured
    if not measured:
        new_progress = 0
        new_measured = 0
    elif absolute_progress is not None:
        new_progress = max(0, min(100, int(absolute_progress)))
        new_measured = 1
    elif progress_delta is not None:
        new_progress = max(0, min(100, new_progress + int(progress_delta)))
        new_measured = 1
    status = goal.get("status") or "active"
    completed_at = goal.get("completed_at")
    if new_status and new_status in VALID_STATUSES:
        status = new_status
        if status == "completed" and not completed_at:
            completed_at = now
        if status == "active":
            completed_at = None
    if new_measured and new_progress >= 100 and status == "active":
        status = "completed"
        completed_at = completed_at or now
    with connect() as conn:
        _ensure_tables(conn)
        conn.execute(
            """
            INSERT INTO long_horizon_goal_updates (
                update_id, goal_id, created_at, note, progress_delta, source, axis, progress_measured
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                update_id,
                goal_id,
                now,
                note.strip(),
                progress_delta,
                source,
                (str(axis).strip() or None) if axis is not None else None,
                new_measured,
            ),
        )
        conn.execute(
            """
            UPDATE long_horizon_goals
               SET progress_pct = ?,
                   progress_measured = ?,
                   status = ?,
                   completed_at = ?,
                   latest_note = ?,
                   updated_at = ?
             WHERE goal_id = ?
            """,
            (
                new_progress,
                new_measured,
                status,
                completed_at,
                note.strip()[:500],
                now,
                goal_id,
            ),
        )
        conn.commit()
    return get_goal(goal_id)


def _last_axis(goal_id: str) -> str | None:
    """Nævneren for den seneste opdatering der NAVNGAV en akse.

    ``None`` betyder «ikke registreret» — ikke «uændret». Rækker fra før
    13/12-2026 har ingen akse og må derfor hverken bekræfte eller afvise et
    skift; en tom baseline slår aldrig alarm.
    """
    with connect() as conn:
        _ensure_tables(conn)
        row = conn.execute(
            "SELECT axis FROM long_horizon_goal_updates "
            "WHERE goal_id = ? AND axis IS NOT NULL AND axis <> '' "
            "ORDER BY created_at DESC LIMIT 1",
            (goal_id,),
        ).fetchone()
    if not row:
        return None
    return str(row[0] or "") or None


def get_goal(goal_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        _ensure_tables(conn)
        row = conn.execute(
            "SELECT * FROM long_horizon_goals WHERE goal_id = ?",
            (goal_id,),
        ).fetchone()
    if row is None:
        return None
    return _row_to_goal(dict(row))


def list_goals(
    *,
    status: str | None = "active",
    limit: int = 50,
) -> list[dict[str, Any]]:
    where = ""
    params: list[Any] = []
    if status and status != "all":
        where = "WHERE status = ?"
        params.append(status)
    query = (
        f"SELECT * FROM long_horizon_goals {where} "
        "ORDER BY priority DESC, updated_at DESC LIMIT ?"
    )
    params.append(int(limit))
    with connect() as conn:
        _ensure_tables(conn)
        rows = conn.execute(query, params).fetchall()
    return [_row_to_goal(dict(r)) for r in rows]


def list_goal_updates(goal_id: str, *, limit: int = 20) -> list[dict[str, Any]]:
    with connect() as conn:
        _ensure_tables(conn)
        rows = conn.execute(
            "SELECT * FROM long_horizon_goal_updates "
            "WHERE goal_id = ? ORDER BY created_at DESC LIMIT ?",
            (goal_id, int(limit)),
        ).fetchall()
    return [dict(r) for r in rows]


def last_progress_map(goal_ids: list[str]) -> dict[str, str]:
    """Sidste REELLE fremskridt pr. mål — ISO-tidsstempel, kun rækker med delta.

    28/10-2026: tilføjet fordi ``detect_stale_goals`` målte ``updated_at``,
    altså RØRELSE. En note der sagde «dette mål er forladt» rørte
    ``updated_at`` og fik målet til at se friskt ud — vagten kunne gøres
    blind ved at skrive til den. Kun en opdatering der faktisk flyttede
    procenten (``progress_delta IS NOT NULL``) er fremskridt.
    """
    ids = [str(g) for g in (goal_ids or []) if g]
    if not ids:
        return {}
    placeholders = ",".join("?" * len(ids))
    with connect() as conn:
        _ensure_tables(conn)
        rows = conn.execute(
            "SELECT goal_id, MAX(created_at) AS sidste "
            "FROM long_horizon_goal_updates "
            "WHERE progress_delta IS NOT NULL "
            f"AND goal_id IN ({placeholders}) "
            "GROUP BY goal_id",
            ids,
        ).fetchall()
    return {
        str(r["goal_id"]): str(r["sidste"])
        for r in rows
        if r["goal_id"] and r["sidste"]
    }


def update_goal_fields(
    goal_id: str,
    *,
    title: str | None = None,
    description: str | None = None,
    priority: int | None = None,
    target_date: str | None = None,
    tags: list[str] | None = None,
) -> dict[str, Any] | None:
    goal = get_goal(goal_id)
    if not goal:
        return None
    sets: list[str] = []
    params: list[Any] = []
    if title is not None:
        sets.append("title = ?")
        params.append(title.strip())
    if description is not None:
        sets.append("description = ?")
        params.append(description.strip() or None)
    if priority is not None:
        sets.append("priority = ?")
        params.append(max(0, min(100, int(priority))))
    if target_date is not None:
        sets.append("target_date = ?")
        params.append(target_date or None)
    if tags is not None:
        sets.append("tags = ?")
        params.append(json.dumps(list(tags)) if tags else None)
    if not sets:
        return goal
    sets.append("updated_at = ?")
    params.append(_now_iso())
    params.append(goal_id)
    with connect() as conn:
        _ensure_tables(conn)
        conn.execute(
            f"UPDATE long_horizon_goals SET {', '.join(sets)} WHERE goal_id = ?",
            params,
        )
        conn.commit()
    return get_goal(goal_id)


def delete_goal(goal_id: str) -> bool:
    with connect() as conn:
        _ensure_tables(conn)
        cur = conn.execute(
            "DELETE FROM long_horizon_goals WHERE goal_id = ?", (goal_id,)
        )
        conn.execute(
            "DELETE FROM long_horizon_goal_updates WHERE goal_id = ?", (goal_id,)
        )
        conn.commit()
    return (cur.rowcount or 0) > 0


def count_goals(*, status: str | None = None) -> int:
    where = ""
    params: list[Any] = []
    if status:
        where = "WHERE status = ?"
        params.append(status)
    with connect() as conn:
        _ensure_tables(conn)
        row = conn.execute(
            f"SELECT COUNT(*) AS c FROM long_horizon_goals {where}",
            params,
        ).fetchone()
    return int(row["c"] if row else 0)


def _row_to_goal(row: dict[str, Any]) -> dict[str, Any]:
    tags_raw = row.get("tags")
    try:
        tags = json.loads(tags_raw) if tags_raw else []
    except Exception:
        tags = []
    row["tags"] = tags
    return row
