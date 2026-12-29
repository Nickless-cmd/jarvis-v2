"""Continuity-v1 inkrement 2: SQLite-lageret for lokal kontinuitet.

Egen fil (``continuity.db``), IKKE hoved-DB'en: hoved-DB'ens skema står bag en drift-gate der
kun kører på CT105, så en migrering herfra ville være ukontrolleret. En separat fil kan testes
på en tmp-sti og kan ikke ramme produktionens tabeller.

Alle skrivninger sker i ``BEGIN IMMEDIATE``-transaktioner. En skrivning der fejler løfter
undtagelsen: kalderen må aldrig tro at noget er committet, der ikke er det (spec §3.1,
«Storage cannot commit»). Ingen model- eller netværkskald nogen steder i dette modul.
"""
from __future__ import annotations

import json
import logging
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Literal

from core.services.continuity_records import Observation, utc_iso

logger = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS observations (
    ingest_id INTEGER PRIMARY KEY AUTOINCREMENT,
    obs_id TEXT NOT NULL UNIQUE,
    source TEXT NOT NULL,
    source_generation INTEGER NOT NULL,
    seq INTEGER,
    dedupe_key TEXT NOT NULL,
    subject TEXT NOT NULL,
    scope TEXT NOT NULL,
    kind TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    ingested_at TEXT NOT NULL,
    fields_json TEXT NOT NULL,
    evidence_ref TEXT NOT NULL,
    retention_class TEXT NOT NULL,
    time_uncertain INTEGER NOT NULL,
    UNIQUE (source, source_generation, dedupe_key)
);
CREATE TABLE IF NOT EXISTS tombstones (
    obs_id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    reason TEXT NOT NULL,
    at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS generations (
    owner_id TEXT PRIMARY KEY,
    privacy_generation INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS leases (
    partition TEXT PRIMARY KEY,
    holder TEXT NOT NULL,
    generation INTEGER NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS revisions (
    partition TEXT NOT NULL,
    revision INTEGER NOT NULL,
    effective_at TEXT NOT NULL,
    rule_version TEXT NOT NULL,
    positions_json TEXT NOT NULL,
    values_json TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    previous_revision INTEGER,
    PRIMARY KEY (partition, revision)
);
CREATE TABLE IF NOT EXISTS current_revision (
    partition TEXT PRIMARY KEY,
    revision INTEGER NOT NULL
);
"""

AddResult = Literal["added", "duplicate", "conflict", "tombstoned"]


def _row_to_observation(row: sqlite3.Row) -> Observation:
    return Observation(
        source=row["source"],
        source_generation=row["source_generation"],
        seq=row["seq"],
        dedupe_key=row["dedupe_key"],
        subject=row["subject"],
        scope=row["scope"],
        kind=row["kind"],
        occurred_at=row["occurred_at"],
        ingested_at=row["ingested_at"],
        fields=json.loads(row["fields_json"]),
        evidence_ref=row["evidence_ref"],
        retention_class=row["retention_class"],
        time_uncertain=bool(row["time_uncertain"]),
    )


class ContinuityStore:
    def __init__(self, path: Path, *, clock: Callable[[], datetime]) -> None:
        self.path = Path(path)
        self._clock = clock
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # executescript committer implicit og kan derfor ikke ligge inde i _tx(). Alle
        # statements er IF NOT EXISTS, så en samtidig åbning er ufarlig.
        conn = sqlite3.connect(self.path, timeout=5.0, isolation_level=None)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(_SCHEMA)
        finally:
            conn.close()

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=5.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA busy_timeout=5000")
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")
        finally:
            conn.close()

    @contextmanager
    def _read(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=5.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def now_iso(self) -> str:
        return utc_iso(self._clock())

    # ── observationer ────────────────────────────────────────────────────────
    def add_observation(self, obs: Observation) -> AddResult:
        with self._tx() as conn:
            if conn.execute("SELECT 1 FROM tombstones WHERE obs_id = ?", (obs.obs_id,)).fetchone():
                return "tombstoned"
            existing = conn.execute(
                "SELECT * FROM observations WHERE source=? AND source_generation=? AND dedupe_key=?",
                (obs.source, obs.source_generation, obs.dedupe_key),
            ).fetchone()
            if existing is not None:
                same = (
                    existing["kind"] == obs.kind
                    and existing["subject"] == obs.subject
                    and existing["occurred_at"] == obs.occurred_at
                    and json.loads(existing["fields_json"]) == obs.fields
                )
                return "duplicate" if same else "conflict"
            conn.execute(
                "INSERT INTO observations (obs_id, source, source_generation, seq, dedupe_key, "
                "subject, scope, kind, occurred_at, ingested_at, fields_json, evidence_ref, "
                "retention_class, time_uncertain) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    obs.obs_id, obs.source, obs.source_generation, obs.seq, obs.dedupe_key,
                    obs.subject, obs.scope, obs.kind, obs.occurred_at, obs.ingested_at,
                    json.dumps(obs.fields, ensure_ascii=False, sort_keys=True),
                    obs.evidence_ref, obs.retention_class, int(obs.time_uncertain),
                ),
            )
            return "added"

    def observations(
        self, *, since_ingest_id: int = 0, limit: int = 500,
    ) -> list[tuple[int, Observation]]:
        with self._read() as conn:
            rows = conn.execute(
                "SELECT * FROM observations WHERE ingest_id > ? ORDER BY ingest_id ASC LIMIT ?",
                (int(since_ingest_id), int(limit)),
            ).fetchall()
        return [(int(r["ingest_id"]), _row_to_observation(r)) for r in rows]

    # ── tombstones og generationer ───────────────────────────────────────────
    def tombstone(self, obs_id: str, *, source: str, reason: str) -> None:
        """Marker en nøgle som slettet. Gemmer kun hash og kilde, aldrig indhold."""
        with self._tx() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO tombstones (obs_id, source, reason, at) VALUES (?,?,?,?)",
                (obs_id, source, reason, self.now_iso()),
            )

    def privacy_generation(self, owner_id: str) -> int:
        """Ejerens egen generation plus den globale («*»): en global bump rammer alle."""
        with self._read() as conn:
            rows = conn.execute(
                "SELECT COALESCE(SUM(privacy_generation), 0) AS g FROM generations "
                "WHERE owner_id IN (?, '*')",
                (owner_id,),
            ).fetchone()
        return int(rows["g"])

    def bump_privacy_generation(self, owner_id: str) -> int:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO generations (owner_id, privacy_generation) VALUES (?, 1) "
                "ON CONFLICT(owner_id) DO UPDATE SET privacy_generation = privacy_generation + 1",
                (owner_id,),
            )
            row = conn.execute(
                "SELECT privacy_generation FROM generations WHERE owner_id = ?", (owner_id,),
            ).fetchone()
        return int(row["privacy_generation"])
