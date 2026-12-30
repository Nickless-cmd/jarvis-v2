"""Continuity-v1 inkrement 2: SQLite-lageret for lokal kontinuitet.

Egen fil (``continuity.db``), IKKE hoved-DB'en: hoved-DB'ens skema står bag en drift-gate der
kun kører på CT105, så en migrering herfra ville være ukontrolleret. En separat fil kan testes
på en tmp-sti og kan ikke ramme produktionens tabeller.

Alle skrivninger sker i ``BEGIN IMMEDIATE``-transaktioner. En skrivning der fejler løfter
undtagelsen: kalderen må aldrig tro at noget er committet, der ikke er det (spec §3.1,
«Storage cannot commit»). Ingen model- eller netværkskald nogen steder i dette modul.
"""
from __future__ import annotations

import fcntl
import json
import logging
import os
import sqlite3
import time
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

from core.services.continuity_records import Observation, Revision, parse_utc, utc_iso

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
    privacy_generation INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (partition, revision)
);
CREATE TABLE IF NOT EXISTS current_revision (
    partition TEXT PRIMARY KEY,
    revision INTEGER NOT NULL
);
"""

#: Særligt «ejer»-navn: summen af alle rettighedsgenerationer.
PRIVACY_ALL = "ALL"
READ_PAGE = 5_000  # rækker pr. side når hele historikken læses
#: Ejerens samtykke og dets spor: DRIFTSSTATE som en gendannelse aldrig må sætte tilbage. Tabellerne oprettes af kontakt- og
#: meddelelsesmodulerne (de hører ikke til skemaet her), så de læses generisk ud fra live-filens egen definition.
CONSENT_TABLES = ("source_switches", "notice_settings", "switch_log", "notice_log")

AddResult = Literal["added", "duplicate", "conflict", "tombstoned"]
PublishResult = Literal["published", "stale_writer", "superseded_rights", "conflict"]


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


class StoreBusy(sqlite3.OperationalError):
    """Lageret kunne ikke fås inden timeout: en anden skriver holder låsen, eller en vedligeholdelse
    (restore) er i gang. En eksplicit fejl, aldrig en uendelig ventetid; indtagelsen går i kø."""


class ContinuityStore:
    def __init__(
        self, path: Path, *, clock: Callable[[], datetime],
        busy_timeout_s: float = 5.0, maintenance_timeout_s: float = 30.0,
    ) -> None:
        self.path = Path(path)
        self._clock = clock
        self.busy_timeout_s = busy_timeout_s
        self.maintenance_timeout_s = maintenance_timeout_s
        self._lock_path = self.path.with_name(self.path.name + ".maint")
        self._restore_hook: Callable[[], None] | None = None  # prøve-krog, kun for tests
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # executescript committer implicit og kan derfor ikke ligge inde i _tx(). Alle
        # statements er IF NOT EXISTS, så en samtidig åbning er ufarlig.
        with self._locked(exclusive=False):
            conn = sqlite3.connect(self.path, timeout=busy_timeout_s, isolation_level=None)
            try:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.executescript(_SCHEMA)
            finally:
                conn.close()

    @contextmanager
    def _locked(self, *, exclusive: bool) -> Iterator[None]:
        """Cross-proces-lås på en sidefil. DELT for hver forbindelse (læsere og skrivere), EKSKLUSIV for
        vedligeholdelse (restore): den venter til alle er færdige og holder alle andre ude.

        Aldrig en uendelig ventetid: kan låsen ikke fås inden ``maintenance_timeout_s``, rejses StoreBusy."""
        fd = os.open(self._lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        flag = (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB
        deadline = time.monotonic() + self.maintenance_timeout_s
        try:
            while True:
                try:
                    fcntl.flock(fd, flag)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise StoreBusy("lageret er optaget af en vedligeholdelse eller en langvarig forbindelse")
                    time.sleep(0.01)
            try:
                yield
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    @staticmethod
    def _busy(exc: sqlite3.OperationalError) -> sqlite3.OperationalError:
        text = str(exc).lower()
        return StoreBusy(str(exc)) if "locked" in text or "busy" in text else exc

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        with self._locked(exclusive=False):
            conn = sqlite3.connect(self.path, timeout=self.busy_timeout_s, isolation_level=None)
            conn.row_factory = sqlite3.Row
            try:
                try:
                    conn.execute("PRAGMA journal_mode=WAL")
                    conn.execute(f"PRAGMA busy_timeout={int(self.busy_timeout_s * 1000)}")
                    conn.execute("BEGIN IMMEDIATE")
                except sqlite3.OperationalError as exc:
                    raise self._busy(exc) from exc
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
        with self._locked(exclusive=False):
            conn = sqlite3.connect(self.path, timeout=self.busy_timeout_s, isolation_level=None)
            conn.row_factory = sqlite3.Row
            try:
                yield conn
            finally:
                conn.close()

    def transaction(self) -> AbstractContextManager[sqlite3.Connection]:
        """En skrive-transaktion (BEGIN IMMEDIATE) til moduler der har egne tabeller i samme fil."""
        return self._tx()

    def reader(self) -> AbstractContextManager[sqlite3.Connection]:
        return self._read()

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

    def all_observations(self, *, page: int | None = None) -> list[tuple[int, Observation]]:
        """ALLE observationer i indtagelsesrækkefølge, læst side for side.

        ``observations(limit=N)`` giver de ÆLDSTE N rækker. Lageret vokser uden oprydning (bridge- og heartbeat-målinger), så en
        fast grænse ville for evigt skjule alt nyere. En læser af hele historikken bruger denne."""
        size = max(1, int(page or READ_PAGE))
        out: list[tuple[int, Observation]] = []
        last = 0
        while True:
            rows = self.observations(since_ingest_id=last, limit=size)
            out.extend(rows)
            if len(rows) < size:
                return out
            last = rows[-1][0]

    #: Observationer der stammer fra eventbussen: skift (``bus:<id>``) og målinger (``sample:<kilde>:<minut>``). Begge bærer bussens id i ``seq``.
    #: Andre observationer (proben, tilmeldinger, tab) har deres egne nøgler og må aldrig tælle med i positionen.
    #: ``seq IS NOT NULL`` er det der afgør det: bridge-probens målinger hedder OGSÅ ``sample:...`` (``sample:bridge:<proces>:<ejer>:<klient>``) men
    #: har ingen bus-id. Nøglepræfikset alene lod dem tælle med, og et oversprunget bagkatalog fik et hul på 20 sekunder i stedet for tolv dage.
    _BUS_ORIGIN = "(seq IS NOT NULL AND (substr(dedupe_key, 1, 4) = 'bus:' OR substr(dedupe_key, 1, 7) = 'sample:'))"

    def max_bus_seq(self) -> int:
        """Højeste eventbus-position der er indtaget (0 hvis ingen). Slået op direkte, ikke ud fra en afkortet læsning.

        Både skift og målinger tæller: tidligere talte kun ``bus:`` med, så et lager med kun heartbeat-målinger (``sample:``) gav 0, og en
        genstart afspillede hele bussens historik igen."""
        with self._read() as conn:
            row = conn.execute(
                f"SELECT COALESCE(MAX(seq), 0) AS m FROM observations WHERE {self._BUS_ORIGIN}"
            ).fetchone()
        return int(row["m"])

    def last_bus_time(self) -> str | None:
        """Kildetiden på den nyeste observation fra bussen, eller None hvis bussen aldrig har været overvåget."""
        with self._read() as conn:
            row = conn.execute(f"SELECT MAX(occurred_at) AS t FROM observations WHERE {self._BUS_ORIGIN}").fetchone()
        return row["t"] if row and row["t"] else None

    def max_ingest_id(self) -> int:
        with self._read() as conn:
            row = conn.execute("SELECT COALESCE(MAX(ingest_id), 0) AS m FROM observations").fetchone()
        return int(row["m"])

    # ── lease (spec §3: én aktiv skriver pr. partition) ──────────────────────
    def acquire_lease(self, partition: str, holder: str, ttl_s: int) -> int | None:
        """Generation hvis holderen nu har leasen, ellers None.

        Samme holder får samme generation så længe leasen er gyldig. En anden holder kan
        overtage EFTER udløb og får da en højere generation: den gamle skriver mister
        publiceringsretten ved næste commit (``publish`` tjekker generationen)."""
        now = self._clock()
        expires = utc_iso(now + timedelta(seconds=ttl_s))
        with self._tx() as conn:
            row = conn.execute("SELECT * FROM leases WHERE partition = ?", (partition,)).fetchone()
            if row is None:
                conn.execute(
                    "INSERT INTO leases (partition, holder, generation, expires_at) VALUES (?,?,1,?)",
                    (partition, holder, expires),
                )
                return 1
            expired = parse_utc(row["expires_at"]) <= now
            if row["holder"] == holder and not expired:
                conn.execute("UPDATE leases SET expires_at = ? WHERE partition = ?", (expires, partition))
                return int(row["generation"])
            if expired:
                generation = int(row["generation"]) + 1
                conn.execute(
                    "UPDATE leases SET holder = ?, generation = ?, expires_at = ? WHERE partition = ?",
                    (holder, generation, expires, partition),
                )
                return generation
            return None

    def renew_lease(self, partition: str, holder: str, generation: int, ttl_s: int) -> bool:
        now = self._clock()
        with self._tx() as conn:
            row = conn.execute("SELECT * FROM leases WHERE partition = ?", (partition,)).fetchone()
            if (
                row is None or row["holder"] != holder or int(row["generation"]) != int(generation)
                or parse_utc(row["expires_at"]) <= now
            ):
                return False
            conn.execute(
                "UPDATE leases SET expires_at = ? WHERE partition = ?",
                (utc_iso(now + timedelta(seconds=ttl_s)), partition),
            )
            return True

    # ── revisioner ───────────────────────────────────────────────────────────
    def publish(
        self, rev: Revision, *, lease_generation: int, holder: str,
        privacy_owner: str, privacy_generation: int,
    ) -> PublishResult:
        """Publicér ÉN hel revision, eller intet. Afviser en gammel skriver (lease/generation),
        et resultat bygget under overhalede rettigheder og en revision der ikke følger den forrige.
        Alt tjekkes og skrives i samme transaktion, så en læser aldrig ser en halv revision."""
        now = self._clock()
        with self._tx() as conn:
            lease = conn.execute("SELECT * FROM leases WHERE partition = ?", (rev.partition,)).fetchone()
            if (
                lease is None or lease["holder"] != holder
                or int(lease["generation"]) != int(lease_generation)
                or parse_utc(lease["expires_at"]) <= now
            ):
                return "stale_writer"
            if privacy_owner == PRIVACY_ALL:
                current_privacy = conn.execute(
                    "SELECT COALESCE(SUM(privacy_generation), 0) AS g FROM generations"
                ).fetchone()["g"]
            else:
                current_privacy = conn.execute(
                    "SELECT COALESCE(SUM(privacy_generation), 0) AS g FROM generations "
                    "WHERE owner_id IN (?, '*')", (privacy_owner,),
                ).fetchone()["g"]
            if int(current_privacy) != int(privacy_generation):
                return "superseded_rights"
            pointer = conn.execute(
                "SELECT revision FROM current_revision WHERE partition = ?", (rev.partition,),
            ).fetchone()
            current = int(pointer["revision"]) if pointer else None
            if rev.revision != (current or 0) + 1 or rev.previous_revision != current:
                return "conflict"
            conn.execute(
                "INSERT INTO revisions (partition, revision, effective_at, rule_version, positions_json, "
                "values_json, evidence_json, previous_revision, privacy_generation) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    rev.partition, rev.revision, rev.effective_at, rev.rule_version,
                    json.dumps({k: list(v) for k, v in rev.source_positions.items()}, sort_keys=True),
                    json.dumps(rev.values, ensure_ascii=False, sort_keys=True),
                    json.dumps(list(rev.evidence_ids)), rev.previous_revision,
                    int(privacy_generation),
                ),
            )
            conn.execute(
                "INSERT INTO current_revision (partition, revision) VALUES (?, ?) "
                "ON CONFLICT(partition) DO UPDATE SET revision = excluded.revision",
                (rev.partition, rev.revision),
            )
            return "published"

    def current_revision(self, partition: str) -> Revision | None:
        with self._read() as conn:
            row = conn.execute(
                "SELECT r.* FROM revisions r JOIN current_revision c "
                "ON c.partition = r.partition AND c.revision = r.revision WHERE r.partition = ?",
                (partition,),
            ).fetchone()
        if row is None:
            return None
        return Revision(
            partition=row["partition"], revision=int(row["revision"]),
            effective_at=row["effective_at"], rule_version=row["rule_version"],
            source_positions={k: (int(v[0]), int(v[1])) for k, v in json.loads(row["positions_json"]).items()},
            values=json.loads(row["values_json"]),
            evidence_ids=tuple(json.loads(row["evidence_json"])),
            previous_revision=row["previous_revision"],
            privacy_generation=int(row["privacy_generation"]),
        )

    # ── sletning og restore (spec §7, R5) ────────────────────────────────────
    def purge_source(self, source: str, *, reason: str) -> int:
        """Slet en kilde: tombstone nøglerne, fjern observationerne, blank ALLE afledte
        revisioner og bump den globale rettighedsgeneration.

        Revisionerne blankes (``{"purged": true}``) men beholder deres numre, så næste
        refresh udgiver N+1 og en visning af den gamle er forældet i mellemtiden. Alt sker i
        én transaktion: enten er kilden helt væk, eller intet er ændret."""
        now = self.now_iso()
        with self._tx() as conn:
            ids = [r["obs_id"] for r in conn.execute(
                "SELECT obs_id FROM observations WHERE source = ?", (source,)).fetchall()]
            if not ids:
                return 0
            conn.executemany(
                "INSERT OR IGNORE INTO tombstones (obs_id, source, reason, at) VALUES (?,?,?,?)",
                [(i, source, reason, now) for i in ids],
            )
            conn.execute("DELETE FROM observations WHERE source = ?", (source,))
            self._blank_revisions(conn)
            self._bump(conn, "*")
        return len(ids)

    @staticmethod
    def _blank_revisions(conn: sqlite3.Connection) -> None:
        conn.execute(
            "UPDATE revisions SET values_json = ?, evidence_json = '[]', positions_json = '{}'",
            ('{"purged": true}',),
        )

    @staticmethod
    def _bump(conn: sqlite3.Connection, owner_id: str) -> None:
        conn.execute(
            "INSERT INTO generations (owner_id, privacy_generation) VALUES (?, 1) "
            "ON CONFLICT(owner_id) DO UPDATE SET privacy_generation = privacy_generation + 1",
            (owner_id,),
        )

    def export_snapshot(self, dest: Path) -> None:
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        src = sqlite3.connect(self.path, timeout=5.0)
        out = sqlite3.connect(dest)
        try:
            src.backup(out)
        finally:
            out.close()
            src.close()

    def restore_snapshot(self, snapshot_path: Path) -> None:
        """Gendan en (ældre) snapshot UDEN at lade det slettede genopstå.

        Tombstones, rettighedsgenerationer, lease-rækker og ejerens samtykke (kontakter, valgte meddelelser og
        deres logs, ``CONSENT_TABLES``) er DRIFTSSTATE og må aldrig gå baglæns: de læses før restore og lægges oven på
        snapshotten bagefter, så en gendannelse ikke tænder en kilde eller en meddelelse ejeren har slukket, og ikke
        sender en meddelelse igen som nedkølingen holdt tilbage. Tombstonede
        observationer fjernes igen, afledte revisioner blankes, og den globale generation bumpes,
        så en visning bygget før restore er forældet."""
        # EKSKLUSIV vedligeholdelse på tværs af processer, også for læsere (Codex' fund på b119c7413):
        # uden den kunne en purge fra en anden proces falde ned mellem læsning af driftsstate og
        # overlejringen, og alle slettede rækker kom tilbage; og læsere så de slettede rækker midt i.
        # Alt bygges på en KOPI, verificeres, og først derefter skiftes den ind i ét atomisk skridt:
        # en fejl midtvejs efterlader live-filen uændret og viser aldrig slettet indhold.
        temp = self.path.with_name(self.path.name + ".restore-tmp")
        with self._locked(exclusive=True):
            try:
                live = sqlite3.connect(self.path, timeout=self.busy_timeout_s)
                try:
                    tombstones = live.execute("SELECT obs_id, source, reason, at FROM tombstones").fetchall()
                    generations = live.execute("SELECT owner_id, privacy_generation FROM generations").fetchall()
                    leases = live.execute("SELECT partition, holder, generation, expires_at FROM leases").fetchall()
                    consent = self._read_consent(live)
                finally:
                    live.close()
                if self._restore_hook is not None:
                    self._restore_hook()
                temp.unlink(missing_ok=True)
                snap = sqlite3.connect(Path(snapshot_path))
                copy = sqlite3.connect(temp)
                try:
                    snap.backup(copy)
                finally:
                    copy.close()
                    snap.close()
                self._overlay_and_verify(temp, tombstones, generations, leases, consent)
                for sidecar in ("-wal", "-shm"):  # intet andet har filen åben: vi holder den eksklusive lås
                    Path(str(self.path) + sidecar).unlink(missing_ok=True)
                os.replace(temp, self.path)
            except BaseException:
                temp.unlink(missing_ok=True)
                raise

    @staticmethod
    def _read_consent(live: sqlite3.Connection) -> list[tuple[str, str, list[str], list[tuple]]]:
        """(tabel, create-sql, index-sql, rækker) for hver samtykketabel live-filen HAR; en tabel der ikke findes har intet at bevare."""
        out = []
        for name in CONSENT_TABLES:
            row = live.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()
            if row is None or not row[0]:
                continue
            indexes = [r[0] for r in live.execute(
                "SELECT sql FROM sqlite_master WHERE type='index' AND tbl_name=? AND sql IS NOT NULL", (name,)).fetchall()]
            out.append((name, row[0], indexes, live.execute(f'SELECT * FROM "{name}"').fetchall()))
        return out

    def _overlay_and_verify(
        self, path: Path, tombstones: list, generations: list, leases: list, consent: list | None = None,
    ) -> None:
        conn = sqlite3.connect(path, isolation_level=None)
        try:
            conn.execute("PRAGMA journal_mode=DELETE")  # én fil, ingen sidevogne at skifte
            conn.execute("BEGIN IMMEDIATE")
            conn.executemany(
                "INSERT OR IGNORE INTO tombstones (obs_id, source, reason, at) VALUES (?,?,?,?)", tombstones,
            )
            conn.execute("DELETE FROM observations WHERE obs_id IN (SELECT obs_id FROM tombstones)")
            for owner, gen in generations:
                conn.execute(
                    "INSERT INTO generations (owner_id, privacy_generation) VALUES (?, ?) "
                    "ON CONFLICT(owner_id) DO UPDATE SET privacy_generation = "
                    "MAX(privacy_generation, excluded.privacy_generation)", (owner, gen),
                )
            conn.execute("DELETE FROM leases")
            conn.executemany(
                "INSERT INTO leases (partition, holder, generation, expires_at) VALUES (?,?,?,?)", leases,
            )
            for name, create_sql, index_sql, rows in consent or []:
                # Tabellen genskabes fra live-definitionen: snapshottens kan være ældre eller mangle helt, og live-rækkerne vinder.
                conn.execute(f'DROP TABLE IF EXISTS "{name}"')
                conn.execute(create_sql)
                for statement in index_sql:
                    conn.execute(statement)
                if rows:
                    conn.executemany(f'INSERT INTO "{name}" VALUES ({",".join("?" * len(rows[0]))})', rows)
            self._blank_revisions(conn)
            self._bump(conn, "*")
            conn.execute("COMMIT")
        finally:
            conn.close()
        self._verify_copy(path)

    @staticmethod
    def _verify_copy(path: Path) -> None:
        """Den færdige kopi skal være hel og må ikke indeholde en eneste tombstonet observation,
        før den skiftes ind. Ellers rejses en fejl og live-filen er urørt."""
        conn = sqlite3.connect(path)
        try:
            if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("restore: kopien består ikke integrity_check")
            leaked = conn.execute(
                "SELECT COUNT(*) FROM observations WHERE obs_id IN (SELECT obs_id FROM tombstones)"
            ).fetchone()[0]
            if leaked:
                raise sqlite3.DatabaseError("restore: en tombstonet observation er stadig i kopien")
        finally:
            conn.close()

    # ── tombstones og generationer ───────────────────────────────────────────
    def tombstone(self, obs_id: str, *, source: str, reason: str) -> None:
        """Marker en nøgle som slettet. Gemmer kun hash og kilde, aldrig indhold."""
        with self._tx() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO tombstones (obs_id, source, reason, at) VALUES (?,?,?,?)",
                (obs_id, source, reason, self.now_iso()),
            )

    def privacy_generation(self, owner_id: str) -> int:
        """Ejerens egen generation plus den globale («*»): en global bump rammer alle.

        ``PRIVACY_ALL`` giver summen af ALLE generationer: en fælles revision rummer data fra
        flere ejere og må derfor blive forældet når én af dem tilbagekalder."""
        with self._read() as conn:
            if owner_id == PRIVACY_ALL:
                rows = conn.execute(
                    "SELECT COALESCE(SUM(privacy_generation), 0) AS g FROM generations"
                ).fetchone()
            else:
                rows = conn.execute(
                    "SELECT COALESCE(SUM(privacy_generation), 0) AS g FROM generations "
                    "WHERE owner_id IN (?, '*')",
                    (owner_id,),
                ).fetchone()
        return int(rows["g"])

    def bump_privacy_generation(self, owner_id: str) -> int:
        with self._tx() as conn:
            self._bump(conn, owner_id)
            row = conn.execute(
                "SELECT privacy_generation FROM generations WHERE owner_id = ?", (owner_id,),
            ).fetchone()
        return int(row["privacy_generation"])
