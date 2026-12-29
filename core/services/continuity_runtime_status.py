"""Continuity-v1 inkrement 5: delt statusflade for baggrundsjobbet.

Jobbet kører i runtime-processen, Centralen svarer fra API-processen. Status deles derfor gennem det lager de
allerede deler (``continuity.db``): ét hjerteslag pr. tick, overskrevet på stedet. Intet hjerteslag er UMÅLT; et
for gammelt hjerteslag er «står stille» (``stale``) og aldrig et gammelt «ok».
"""
from __future__ import annotations

import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from core.services.continuity_records import parse_utc
from core.services.continuity_store import ContinuityStore

#: Et hjerteslag er forældet når det er ældre end dette antal tick-intervaller.
STALE_FACTOR = 3

_SCHEMA = """CREATE TABLE IF NOT EXISTS runtime_status (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    last_tick_at TEXT NOT NULL,
    interval_s REAL NOT NULL,
    status TEXT NOT NULL,
    added INTEGER NOT NULL,
    error TEXT,
    ticks INTEGER NOT NULL,
    pending INTEGER NOT NULL,
    lost INTEGER NOT NULL,
    degraded INTEGER NOT NULL,
    last_bus_id INTEGER NOT NULL
)"""


class RuntimeStatus:
    def __init__(self, store: ContinuityStore, *, clock: Callable[[], datetime], create: bool = True) -> None:
        self.store = store
        self._clock = clock
        if create:  # skriveren (jobbet) opretter tabellen; en ren læser (Centralen) gør det aldrig
            with store.transaction() as conn:
                conn.execute(_SCHEMA)

    def write(
        self, *, interval_s: float, status: str, added: int, error: str | None, ticks: int,
        pending: int, lost: int, degraded: bool, last_bus_id: int,
    ) -> None:
        stamp = self._clock().astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self.store.transaction() as conn:
            conn.execute(
                "INSERT INTO runtime_status (id, last_tick_at, interval_s, status, added, error, ticks, pending, "
                "lost, degraded, last_bus_id) VALUES (1,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
                "last_tick_at=excluded.last_tick_at, interval_s=excluded.interval_s, status=excluded.status, "
                "added=excluded.added, error=excluded.error, ticks=excluded.ticks, pending=excluded.pending, "
                "lost=excluded.lost, degraded=excluded.degraded, last_bus_id=excluded.last_bus_id",
                (stamp, interval_s, status, added, error, ticks, pending, lost, int(degraded), last_bus_id),
            )

    def read(self) -> dict[str, Any] | None:
        try:
            with self.store.reader() as conn:
                row = conn.execute("SELECT * FROM runtime_status WHERE id=1").fetchone()
        except sqlite3.OperationalError as exc:
            if "no such table" in str(exc):  # jobbet har aldrig kørt: umålt, ikke en fejl
                return None
            raise
        if row is None:
            return None
        age = max(0, int((self._clock() - parse_utc(row["last_tick_at"])).total_seconds()))
        interval = row["interval_s"]
        return {
            "last_tick_at": row["last_tick_at"], "age_s": age, "interval_s": int(interval) if interval == int(interval) else interval,
            "stale": age > interval * STALE_FACTOR, "status": row["status"], "added": row["added"],
            "error": row["error"], "ticks": row["ticks"], "pending": row["pending"], "lost": row["lost"],
            "degraded": bool(row["degraded"]), "last_bus_id": row["last_bus_id"],
        }
