"""Jarvis Brain — kurateret vidensjournal. Kerne-CRUD-laget.

Kun ren læs/skriv + søg. Ingen daemon-logik (det ligger i jarvis_brain_daemon.py).
Ingen LLM-kald (konsolidering ligger i daemonen).

Spec: docs/superpowers/specs/2026-05-02-jarvis-brain-design.md
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Optional
import hashlib
import json
import math
import os
import re
import secrets
import sqlite3
import threading
import time

import numpy as np
import yaml

from core.services import brain_vector_cache
from core.services.brain_file_io import MissingFrontmatterError
from core.services.brain_file_io import atomic_write as _atomic_write
from core.services.brain_file_io import parse_frontmatter

logger = logging.getLogger(__name__)

# Prøv python-ulid først, fallback til lokal Crockford b32 generator.
try:
    import ulid as _ulid_mod  # type: ignore

    def new_brain_id() -> str:
        return f"brn_{_ulid_mod.new().str}"
except ImportError:
    _CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # pragma: allowlist secret

    def new_brain_id() -> str:
        ms = int(time.time() * 1000)
        time_part = ""
        for _ in range(10):
            time_part = _CROCKFORD[ms & 0x1F] + time_part
            ms >>= 5
        rand_part = "".join(secrets.choice(_CROCKFORD) for _ in range(16))
        return f"brn_{time_part}{rand_part}"


_VALID_KINDS = {"fakta", "indsigt", "observation", "reference"}
_VALID_VISIBILITY = {"public_safe", "personal", "intimate"}
_VALID_STATUS = {"active", "superseded", "archived"}
_VALID_TRIGGER = {
    "spontaneous",
    "post_web_search",
    "reflection_slot",
    "adopted_proposal",
}


_IMPORTANCE_BY_KIND: dict[str, float] = {
    "observation": 0.4,
    "fakta":       0.8,
    "indsigt":     0.7,
    "reference":   0.9,
}


@dataclass
class BrainEntry:
    id: str
    kind: str
    visibility: str
    domain: str
    title: str
    content: str
    created_at: datetime
    updated_at: datetime
    last_used_at: Optional[datetime]
    salience_base: float
    salience_bumps: int
    recall_count: int = 0  # total number of times entry has been recalled (Memory Fix Phase 1, 2026-06-08)
    # Importance + the structural fields that follow it now have sensible
    # defaults (2026-05-15). Production call-sites in entry_from_frontmatter
    # and create_brain_entry pass them explicitly via _IMPORTANCE_BY_KIND
    # lookup. Defaults are for test fixtures and one-off construction
    # where the caller doesn't care about these axes.
    importance: float = 0.5  # 0.0–1.0, styrer hvor hurtigt entry glemmes
    related: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)  # metadata tags for filtering (B3, 2026-06-09)
    trigger: str = "spontaneous"
    status: str = "active"
    superseded_by: Optional[str] = None
    source_chronicle: Optional[str] = None
    source_url: Optional[str] = None
    # Hvem der SKREV posten. Udledt af kalderens identitet ved skrivning
    # (`derive_created_by`), aldrig hardkodet: en fremmed models post maa kunne
    # skelnes fra Jarvis' egen (GPT-kontamineringen 30/10, brn_01M665681WJ3W2NC54HR7T3Z4A).
    created_by: str = "visible_jarvis"

    def __post_init__(self) -> None:
        if self.kind not in _VALID_KINDS:
            raise ValueError(f"invalid kind: {self.kind!r}")
        if self.visibility not in _VALID_VISIBILITY:
            raise ValueError(f"invalid visibility: {self.visibility!r}")
        if self.status not in _VALID_STATUS:
            raise ValueError(f"invalid status: {self.status!r}")
        # `trigger` er BESKRIVENDE proveniens, ikke en sikkerheds-vaerdi. Et
        # ukendt navn maa derfor ikke goere posten ulaeselig — kun et TOMT
        # navn er en fejl. Maalt 15/10-2026: 31 poster bar fritekst som
        # `arkiv-migrering (11/10-2026)` og `dybdesession (30 min)`, og
        # `b4_catchup_infer` fejlede hver time paa dem (den læser posten
        # gennem `read_entry` → `entry_from_frontmatter` → her).
        # Vaernet fandtes kun her og beskyttede intet: intet forgrener paa
        # trigger, og skrive-stederne sender gyldige navne selv.
        if not str(self.trigger or "").strip():
            raise ValueError(f"invalid trigger: {self.trigger!r}")
        if self.trigger not in _VALID_TRIGGER:
            logging.getLogger(__name__).debug(
                "jarvis_brain: ukendt trigger %r paa %s — bevaret som fritekst",
                self.trigger, self.id,
            )


def derive_created_by() -> str:
    """Kalderens identitet som ejer-markering paa en brain-post.

    Udledes af runtime-konteksten, aldrig af et argument: en agent-koersel
    (`child_authority.current_agent_identity`) giver ``agent:<agent_id>``, en
    verificeret ekstern principal (`eventbus.context.get_actor`) giver
    ``<kind>:<principal_id>``. Kun uden fremmed kontekst er kalderen Jarvis selv
    (``visible_jarvis``). Opslaget kaster aldrig.
    """
    try:
        from core.services.child_authority import current_agent_identity

        ident = current_agent_identity()
        if ident is not None and str(ident.agent_id or "").strip():
            return f"agent:{str(ident.agent_id).strip()}"[:120]
    except Exception:
        logger.debug("jarvis_brain: agent-identitet ikke laeselig", exc_info=True)
    try:
        from core.eventbus.context import get_actor

        actor = get_actor() or {}
        pid = str(actor.get("principal_id") or "").strip()
        if pid:
            kind = str(actor.get("kind") or "external").strip() or "external"
            return f"{kind}:{pid}"[:120]
    except Exception:
        logger.debug("jarvis_brain: aktoer ikke laeselig", exc_info=True)
    return "visible_jarvis"


def _iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def _parse_iso(s) -> Optional[datetime]:
    """Parse ISO timestamp from string or pass-through if already datetime.

    PyYAML parses ISO timestamps directly as datetime objects, so we accept
    either form for round-trip robustness.
    """
    if s is None:
        return None
    if isinstance(s, datetime):
        return s if s.tzinfo else s.replace(tzinfo=timezone.utc)
    return datetime.fromisoformat(str(s))


def render_entry_markdown(entry: BrainEntry) -> str:
    """Render a BrainEntry as markdown with YAML frontmatter."""
    fm = {
        "id": entry.id,
        "kind": entry.kind,
        "visibility": entry.visibility,
        "domain": entry.domain,
        "title": entry.title,
        "created_at": _iso(entry.created_at),
        "updated_at": _iso(entry.updated_at),
        "last_used_at": _iso(entry.last_used_at),
        "created_by": entry.created_by or "visible_jarvis",
        "trigger": entry.trigger,
        "salience_base": entry.salience_base,
        "salience_bumps": entry.salience_bumps,
        # 2026-09-04: recall_count blev aldrig skrevet til filen (kun læst), så
        # hvert bump læste 0 tilbage → index stod på 1 for evigt.
        "recall_count": entry.recall_count,
        "importance": entry.importance,
        "related": entry.related,
        "tags": entry.tags,
        "status": entry.status,
        "superseded_by": entry.superseded_by,
        "source_chronicle": entry.source_chronicle,
        "source_url": entry.source_url,
    }
    yaml_text = yaml.safe_dump(fm, sort_keys=False, allow_unicode=True)
    return f"---\n{yaml_text}---\n\n{entry.content.rstrip()}\n"


def entry_from_frontmatter(fm: dict, body: str) -> BrainEntry:
    """Build a BrainEntry from parsed frontmatter dict + body string."""
    kind = fm["kind"]
    return BrainEntry(
        id=fm["id"],
        kind=kind,
        visibility=fm["visibility"],
        domain=fm["domain"],
        title=fm["title"],
        content=body.strip(),
        created_at=_parse_iso(fm["created_at"]),
        updated_at=_parse_iso(fm.get("updated_at") or fm["created_at"]),
        last_used_at=_parse_iso(fm.get("last_used_at")),
        salience_base=float(fm.get("salience_base", 1.0)),
        salience_bumps=int(fm.get("salience_bumps", 0)),
        recall_count=int(fm.get("recall_count", 0)),
        importance=float(fm.get("importance", _IMPORTANCE_BY_KIND.get(kind, 0.5))),
        related=list(fm.get("related") or []),
        tags=list(fm.get("tags") or []),
        trigger=fm.get("trigger", "spontaneous"),
        status=fm.get("status", "active"),
        superseded_by=fm.get("superseded_by"),
        source_chronicle=fm.get("source_chronicle"),
        source_url=fm.get("source_url"),
        created_by=str(fm.get("created_by") or "visible_jarvis"),
    )


# ---------------------------------------------------------------------------
# Paths + SQLite index
# ---------------------------------------------------------------------------


_INDEX_SCHEMA = """
CREATE TABLE IF NOT EXISTS brain_index (
    id              TEXT PRIMARY KEY,
    path            TEXT NOT NULL UNIQUE,
    kind            TEXT NOT NULL,
    visibility      TEXT NOT NULL,
    domain          TEXT NOT NULL,
    title           TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    last_used_at    TEXT,
    salience_base   REAL NOT NULL DEFAULT 1.0,
    salience_bumps  INTEGER NOT NULL DEFAULT 0,
    recall_count    INTEGER NOT NULL DEFAULT 0,
    importance      REAL NOT NULL DEFAULT 0.5,
    tags            TEXT NOT NULL DEFAULT '[]',  -- JSON array of tag strings (B3, 2026-06-09)
    related         TEXT NOT NULL DEFAULT '[]',  -- JSON array of related entry IDs (B4, 2026-06-09)
    status          TEXT NOT NULL DEFAULT 'active',
    superseded_by   TEXT,
    file_hash       TEXT NOT NULL,
    file_mtime_ns   INTEGER,
    file_size       INTEGER,
    temporal_attempt_file_hash TEXT,
    embedding       BLOB,
    embedding_dim   INTEGER,
    indexed_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS brain_relations (
    from_id TEXT NOT NULL,
    to_id   TEXT NOT NULL,
    PRIMARY KEY (from_id, to_id)
);

CREATE TABLE IF NOT EXISTS brain_proposals (
    id           TEXT PRIMARY KEY,
    path         TEXT NOT NULL,
    reason       TEXT NOT NULL,
    consolidates TEXT,
    created_at   TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending',
    adopted_at   TEXT,
    adopted_by   TEXT
);

CREATE INDEX IF NOT EXISTS idx_brain_kind_status   ON brain_index(kind, status);
CREATE INDEX IF NOT EXISTS idx_brain_visibility    ON brain_index(visibility);
CREATE INDEX IF NOT EXISTS idx_brain_last_used     ON brain_index(last_used_at DESC);
CREATE INDEX IF NOT EXISTS idx_brain_relations_to  ON brain_relations(to_id);

CREATE TABLE IF NOT EXISTS brain_temporal_edges (
    from_id       TEXT NOT NULL,
    to_id         TEXT NOT NULL,
    relation_type TEXT NOT NULL,  -- temporal|semantic|entity|chain
    confidence    REAL NOT NULL DEFAULT 0.0,
    inferred_at   TEXT NOT NULL,
    PRIMARY KEY (from_id, to_id, relation_type)
);

-- Dækkende indeks for den ENESTE læser, `_compute_search_temporal_boost`:
-- den filtrerer på (endepunkt, relation_type) og tager MAX(confidence), så
-- alle tre kolonner kan besvares fra indekset uden at røre tabellen.
--
-- De tidligere `idx_temporal_edges_from`/`_to` var strikte PRÆFIKSER af disse
-- og kunne aldrig bruges til noget de to ikke allerede dækkede. De blev målt
-- til 59,3 MB på CT105 og blev vedligeholdt ved hver eneste indsættelse —
-- ~21.000 om dagen. `_ensure_index_schema_migrations` dropper dem.
CREATE INDEX IF NOT EXISTS idx_tedges_from_rel_conf
    ON brain_temporal_edges(from_id, relation_type, confidence);
CREATE INDEX IF NOT EXISTS idx_tedges_to_rel_conf
    ON brain_temporal_edges(to_id, relation_type, confidence);
"""


def _workspace_root() -> Path:
    """Base dir for brain-relative paths. Override in tests via monkeypatch.

    Returns JARVIS_HOME so paths like shared/jarvis_brain/... are correctly
    relative. Used by brain_dir() and all relative-path storage in the index.

    NOTE: existing DB entries stored paths relative to the old workspaces/ base
    (e.g. 'default/jarvis_brain/...'). Those are reconstructed via the
    JARVIS_WORKSPACES_ROOT env override in tests. New entries store paths
    relative to JARVIS_HOME (e.g. 'shared/jarvis_brain/...').
    """
    if os.environ.get("JARVIS_WORKSPACES_ROOT"):
        # Test override: keep backwards compat for tests that monkeypatch this
        return Path(os.environ["JARVIS_WORKSPACES_ROOT"])
    return Path(os.environ.get("JARVIS_HOME") or Path.home() / ".jarvis-v2")


def _state_root() -> Path:
    return Path(
        os.environ.get("JARVIS_STATE_ROOT")
        or Path.home() / ".jarvis-v2" / "state"
    )


def brain_dir() -> Path:
    """Return the brain storage dir under JARVIS_HOME/shared/jarvis_brain.

    Uses _workspace_root() as base so tests can monkeypatch it. In production
    _workspace_root() returns JARVIS_HOME (~/.jarvis-v2), so the final path
    is ~/.jarvis-v2/shared/jarvis_brain.
    """
    return _workspace_root() / "shared" / "jarvis_brain"


def index_db_path() -> Path:
    return _state_root() / "jarvis_brain_index.sqlite"


# --- Index-connection lifecycle (fix 2026-09-13) --------------------------
#
# Målt 13. sep 2026: 98 "database is locked" på 36 timer på tværs af
# b4_catchup_infer (72), reindex_loop (15) og memory_pruning (9). Roden var
# ikke én fejl men tre ting i connect_index():
#   1. journal_mode=delete — én skrive-lock pr. commit, mens mange samtidige
#      daemons skriver til den samme 505 MB-fil.
#   2. busy_timeout=0 — ingen venten; fejl i det øjeblik en lock var taget.
#   3. executescript(_INDEX_SCHEMA) + migrations + commit ved HVERT kald, så
#      selv rene læsninger tog en skrive-lock og kolliderede med skriverne.
# Fixen: WAL (samtidige læsere + én skriver), busy_timeout=30s, og schema-DDL
# kun når den faktisk mangler. Alle tre er verificeret mod koden samme dag.
_SCHEMA_INIT_LOCK = threading.Lock()
_SCHEMA_READY: set[str] = set()
_WAL_READY: set[str] = set()


def _ensure_wal(conn: sqlite3.Connection, key: str) -> None:
    """Slå WAL til én gang per (proces, db-sti). Persistent på filen.

    WAL lader læsere og én skriver arbejde samtidigt i stedet for at
    serialisere alt gennem én eksklusiv lock. Fejler forsøget fordi en anden
    proces holder lock lige nu, fortsætter vi — busy_timeout tager næste.
    """
    if key in _WAL_READY:
        return
    try:
        row = conn.execute("PRAGMA journal_mode=WAL").fetchone()
    except sqlite3.OperationalError:
        # Bevidst fallback (busy_timeout tager næste forsøg), men ikke tavst:
        # uden WAL serialiseres alle læsere gennem én skrive-lock, og det var
        # netop de 98 "database is locked" maalt 13/9-2026. Et kast her er
        # derfor en advarsel om at den tilstand kan komme tilbage.
        logger.warning(
            "brain: kunne ikke slaa WAL til for %s — falder tilbage til "
            "rullejournal (laasekonflikter mulige)", key, exc_info=True,
        )
        return
    if row and str(row[0]).lower() == "wal":
        _WAL_READY.add(key)


def _ensure_schema(conn: sqlite3.Connection, key: str) -> None:
    """Opret/migrér index-schema — men kun når det faktisk mangler.

    Schema-DDL tager en skrive-lock på hele DB'en. Den billige læsning mod
    sqlite_master afgør om vi kan springe over. Filen kan være skiftet eller
    nulstillet under os (fx i tests), så vi verificerer at tabellen stadig
    findes og genskaber schemaet hvis ikke.
    """
    if key in _SCHEMA_READY:
        row = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='brain_index'"
        ).fetchone()
        if row:
            return
        _SCHEMA_READY.discard(key)
    with _SCHEMA_INIT_LOCK:
        if key in _SCHEMA_READY:
            return
        conn.executescript(_INDEX_SCHEMA)
        _ensure_index_schema_migrations(conn)
        conn.commit()
        _SCHEMA_READY.add(key)


def connect_index() -> sqlite3.Connection:
    p = index_db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    key = str(p)
    # timeout spejler busy_timeout: vent på låsen i stedet for at fejle straks.
    conn = sqlite3.connect(str(p), timeout=30.0)
    conn.execute("PRAGMA busy_timeout=30000")
    _ensure_wal(conn, key)
    _ensure_schema(conn, key)
    return conn


def _ensure_index_schema_migrations(conn: sqlite3.Connection) -> None:
    """Bring pre-existing brain_index tables up to the current schema.

    ``CREATE TABLE IF NOT EXISTS`` does not add columns to old SQLite tables.
    Keep this idempotent so daemon startup can safely repair schema drift.
    """
    cols = {
        str(row[1])
        for row in conn.execute("PRAGMA table_info(brain_index)").fetchall()
    }
    if "importance" not in cols:
        conn.execute(
            "ALTER TABLE brain_index ADD COLUMN importance REAL NOT NULL DEFAULT 0.5"
        )
    if "recall_count" not in cols:
        conn.execute(
            "ALTER TABLE brain_index ADD COLUMN recall_count INTEGER NOT NULL DEFAULT 0"
        )
    if "tags" not in cols:
        conn.execute(
            "ALTER TABLE brain_index ADD COLUMN tags TEXT NOT NULL DEFAULT '[]'"
        )
    if "related" not in cols:
        # 2026-06-09 (B4 schema repair, Claude): infer_temporal_edges()
        # SELECTs `related` directly from brain_index, but the column was
        # never added — every B4 catchup pass logged
        # "no such column: related" (~14 errors/hour). Add the column +
        # backfill from brain_relations so existing entries get their
        # links the next time the daemon runs.
        conn.execute(
            "ALTER TABLE brain_index ADD COLUMN related TEXT NOT NULL DEFAULT '[]'"
        )
        try:
            conn.execute(
                """UPDATE brain_index
                   SET related = COALESCE(
                       (SELECT json_group_array(to_id)
                        FROM brain_relations
                        WHERE from_id = brain_index.id),
                       '[]'
                   )"""
            )
        except sqlite3.OperationalError:
            # brain_relations may not exist yet on a fresh DB — leave
            # default '[]' and let write_entry populate it going forward.
            # Logget fordi de to aarsager ikke er ens: en manglende tabel er
            # harmloes, en laas betyder at backfill'en ikke skete og at
            # `related` staar tom for alle eksisterende poster.
            logger.warning(
                "brain: kunne ikke backfille related fra brain_relations "
                "(manglende tabel eller laas) — related staar '[]'",
                exc_info=True,
            )
    if "file_mtime_ns" not in cols:
        conn.execute("ALTER TABLE brain_index ADD COLUMN file_mtime_ns INTEGER")
    if "file_size" not in cols:
        conn.execute("ALTER TABLE brain_index ADD COLUMN file_size INTEGER")
    if "temporal_attempt_file_hash" not in cols:
        conn.execute(
            "ALTER TABLE brain_index ADD COLUMN temporal_attempt_file_hash TEXT"
        )

    # 2026-09-27: de to dækkende indeks på `brain_temporal_edges` fandtes KUN i
    # produktionen — de var lavet i hånden på CT105 og stod ingen steder i
    # repoet. Samtidig oprettede skemaet to præfiks-indeks som produktionen
    # ikke havde brug for. To sandheder om det samme skema, i hver sin retning.
    #
    # Målt 27/9-2026: tabellen fylder 74,6 MB og BAR 190 MB indeks, hvoraf
    # `idx_temporal_edges_from` (24,8 MB) og `idx_temporal_edges_to` (34,5 MB)
    # var strikte præfikser af de dækkende og derfor aldrig kunne vælges til
    # noget eget. Skemaet ovenfor ejer nu de dækkende; her fjernes de døde.
    for doedt_indeks in ("idx_temporal_edges_from", "idx_temporal_edges_to"):
        try:
            conn.execute(f"DROP INDEX IF EXISTS {doedt_indeks}")
        except sqlite3.OperationalError:
            # Et DROP der ikke kan tages nu (lås) er ikke værd at fejle på —
            # næste opstart tager den. Indekset koster plads, ikke korrekthed.
            # Men det er 59,3 MB der bliver liggende uden at nogen ved det,
            # saa faldet faar et spor.
            logger.warning(
                "brain: kunne ikke droppe doedt indeks %s — bliver liggende "
                "til naeste opstart", doedt_indeks, exc_info=True,
            )


def _slugify(s: str, max_len: int = 40) -> str:
    s = s.lower().strip()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    s = s.strip("-")
    return s[:max_len] or "untitled"


def _file_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write_entry(
    *,
    kind: str,
    title: str,
    content: str,
    visibility: str,
    domain: str,
    trigger: str = "spontaneous",
    related: list[str] | None = None,
    tags: list[str] | None = None,
    source_url: str | None = None,
    source_chronicle: str | None = None,
    importance: float | None = None,
    now: datetime | None = None,
    skip_temporal: bool = False,
    created_by: str | None = None,
) -> str:
    """Skriver en ny brain-entry til disk og indexerer den (uden embedding endnu).

    Returnerer den nye entry's id.
    """
    now = now or datetime.now(timezone.utc)
    new_id = new_brain_id()
    related = related or []
    tags = tags or []

    # Importance-gate: hvis ikke angivet, brug kind-baseret default
    if importance is None:
        importance = _IMPORTANCE_BY_KIND.get(kind, 0.5)
    importance = max(0.0, min(1.0, importance))

    # salience_base sættes fra importance — lavere importance = hurtigere glemsel
    salience_base = importance

    entry = BrainEntry(
        id=new_id, kind=kind, visibility=visibility, domain=domain,
        title=title, content=content,
        created_at=now, updated_at=now, last_used_at=None,
        salience_base=salience_base, salience_bumps=0,
        importance=importance, related=related, tags=tags,
        trigger=trigger, status="active", superseded_by=None,
        source_chronicle=source_chronicle, source_url=source_url,
        created_by=(str(created_by).strip() if created_by else "") or derive_created_by(),
    )

    md = render_entry_markdown(entry)
    date = now.strftime("%Y-%m-%d")
    slug = _slugify(title)
    id_short = new_id[-8:]
    fname = f"{date}-{slug}-{id_short}.md"
    fpath = brain_dir() / kind / fname
    _atomic_write(fpath, md)

    rel_path = str(fpath.relative_to(_workspace_root()))
    fhash = _file_hash(md)
    file_stat = fpath.stat()

    conn = connect_index()
    try:
        conn.execute(
            """INSERT INTO brain_index
               (id, path, kind, visibility, domain, title, created_at, updated_at,
                last_used_at, salience_base, salience_bumps, recall_count, importance,
                tags, related, status, superseded_by, file_hash,
                file_mtime_ns, file_size, embedding, embedding_dim, indexed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, 0, 0, ?, ?, ?,
                       'active', NULL, ?, ?, ?, NULL, NULL, ?)""",
            (new_id, rel_path, kind, visibility, domain, title,
             _iso(now), _iso(now), salience_base, importance,
             json.dumps(tags), json.dumps(related), fhash,
             file_stat.st_mtime_ns, file_stat.st_size, _iso(now)),
        )
        for to_id in related:
            conn.execute(
                "INSERT OR IGNORE INTO brain_relations(from_id, to_id) VALUES (?, ?)",
                (new_id, to_id),
            )
        conn.commit()
    finally:
        conn.close()

    # B4 — temporal linking: infer edges to existing entries (2026-06-09)
    if not skip_temporal:
        try:
            infer_temporal_edges(new_id, now=now)
        except Exception:
            # Never let inference failure block the write — men posten bliver
            # saa staaende uden kanter, og den staar i catch-up-saettet for
            # evigt (maalt 25/9-2026: 126 advarsler/dag, 9 pr. post). Uden et
            # spor her ser det ud som om inferensen aldrig var noedvendig.
            logger.warning(
                "brain: temporal-inferens fejlede for %s — posten skrevet, "
                "men uden kanter", new_id, exc_info=True,
            )

    # LivingNeuron HUKOMMELSE: Centralen ser nu at noget HUSKES (92k-rækkers private_brain, var 0 observe).
    # Egress-frit, kun metadata (kind + vigtighed — ALDRIG selve minde-teksten).
    try:
        from core.services.central_private_observe import observe_hub
        observe_hub("brain_write", meta={"kind": str(kind), "importance": round(float(importance), 2)},
                    cluster="memory")
    except Exception:
        # Egress-fri telemetri til Centralen. Et kast her betyder at skrivningen
        # ikke blev SET — og den slags tavshed goer «Centralen ser at noget
        # huskes» til en paastand ingen kan efterproeve.
        logger.warning(
            "brain: observe_hub('brain_write') kastede — skrivningen blev ikke "
            "observeret i Centralen", exc_info=True,
        )
    return new_id


def read_entry(entry_id: str) -> BrainEntry:
    """Read a BrainEntry by id (loads from disk via index lookup)."""
    conn = connect_index()
    try:
        row = conn.execute(
            "SELECT path FROM brain_index WHERE id = ?", (entry_id,)
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        raise KeyError(f"no brain entry with id {entry_id}")
    path = _workspace_root() / row[0]
    fm, body = parse_frontmatter(path)
    return entry_from_frontmatter(fm, body)


def verify_brain_entry(entry_id: str) -> dict[str, Any]:
    """Slå en brain-post op i BEGGE lag — indekset OG filen på disken.

    Målt 28/10-2026: en post kan være skrevet korrekt til filen og alligevel
    se tabt ud, fordi indekset (``state/jarvis_brain_index.sqlite``) og filerne
    (``shared/jarvis_brain/<kind>/``) er to lag. Et opslag der kun kender det
    ene melder «findes ikke» om noget der ligger der — og en korrekt skrivning
    bliver læst som en tavs fiasko.

    Skellet mellem tilstandene er med vilje, ikke kosmetik:

    * ``ok`` — både indeks og fil findes.
    * ``not_found`` — indekset kender ikke id'et. Posten blev ikke skrevet.
    * ``index_uden_fil`` — indekset peger på en fil der ikke er der. Skrivningen
      skete halvt, og det er en anden fejl end «ikke skrevet».
    * ``fil_ulaeselig`` — filen findes, men kunne ikke parses.
    * ``index_ulaeseligt`` — «ved ikke», aldrig «findes ikke».
    """
    eid = str(entry_id or "").strip()
    lager = {"index": str(index_db_path()), "filer": str(brain_dir())}
    if not eid:
        return {"status": "error", "error": "entry_id er tomt", "lager": lager}
    try:
        rel = _index_path_for(eid)
    except KeyError:  # indekset kender ikke id'et — det er et SVAR, ikke en fejl
        return {"status": "not_found", "id": eid, "lager": lager,
                "index_findes": False, "fil_findes": False}
    except Exception as exc:  # noqa: BLE001 — «ukendt» maa ikke laeses som «findes ikke»
        logger.warning("brain: kunne ikke laese indekset for %s: %s", eid, exc)
        return {"status": "error", "error": "index_ulaeseligt", "id": eid,
                "lager": lager, "details": str(exc)[:200]}
    fpath = _workspace_root() / rel
    fil_findes = fpath.exists()
    out: dict[str, Any] = {
        "status": "ok" if fil_findes else "index_uden_fil",
        "id": eid, "lager": lager, "index_findes": True,
        "fil": str(fpath), "fil_findes": fil_findes,
    }
    if fil_findes:
        try:
            fm, _body = parse_frontmatter(fpath)
            out["title"] = fm.get("title")
            out["kind"] = fm.get("kind")
            out["domain"] = fm.get("domain")
            out["visibility"] = fm.get("visibility")
        except Exception as exc:  # noqa: BLE001 — filen ER der; kun indholdet fejler
            logger.warning("brain: filen for %s kunne ikke parses: %s", eid, exc)
            out["status"] = "fil_ulaeselig"
            out["details"] = str(exc)[:200]
    return out


def _index_path_for(entry_id: str) -> str:
    """Returns the relative path stored in brain_index for entry_id."""
    conn = connect_index()
    try:
        row = conn.execute(
            "SELECT path FROM brain_index WHERE id = ?", (entry_id,)
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        raise KeyError(entry_id)
    return row[0]


# ---------------------------------------------------------------------------
# Decay + salience
# ---------------------------------------------------------------------------


_HALFLIFE_DAYS = {
    "observation": 14.0,
    "fakta": 180.0,
    "indsigt": 365.0,
    "reference": float("inf"),
}
_SALIENCE_FLOOR = 0.02

# Rangordens-vaegte (5/11-2026). Maalt mod det levende indeks: cosinus-spaendvidden
# (max - median) er 0,10-0,19 og p99-minus-median 0,06-0,07, fordi nomic har en
# hoej baseline-cosinus (median 0,52-0,58). Med 0.7/0.3 kunne salience give op til
# 0,30 — ca. 2,3x hele relevans-spaendvidden — og en topisk irrelevant men
# hoej-importance post vandt. Nu giver salience hoejst 0,05 (spaend mellem
# importance 0,3 og 0,95 = 0,03), altsaa UNDER spaendvidden: den afgoer kun poster
# der er naer-lige paa relevans. Vaegtene summer stadig til 1,0, saa scoren ligger
# paa omtrent samme skala som foer og `min_score` betyder det samme.
_COSINE_WEIGHT = 0.95
_SALIENCE_WEIGHT = 0.05

# Titel-led (målt 15/11-2026). Ren vektor kan ikke skelne et emne-ord fra en
# tilfaeldig naerhed: nomic giver ALT i et dansk faktasæt 0,68-0,75, så
# «Bjørn laver gærdej med mælk og smør» (0,685) slog «Bjørns køretøjer:
# Gogobest GF750+ cykel» (0,617) på spørgsmålet «hvilken cykle har jeg?» —
# ordet stod bogstaveligt i den rigtige titel og blev aldrig talt med.
# Leddet er derfor leksikalsk og lille: det kan løfte en titel-match over
# vektor-støjen, men ikke flytte poster hvis titel ikke matcher.
_TITLE_WEIGHT = 0.15

# Spørgeord og funktionsord der står i næsten enhver titel-kontekst uden at
# sige noget om emnet. Uden dem ville «hvilken» og «hvad» give hit hos alle.
_TITLE_STOPWORDS = frozenset({
    "hvad", "hvilken", "hvilket", "hvilke", "hvordan", "hvornaar", "hvornår",
    "hvorfor", "hvor", "hvem", "gerne", "ogsaa", "også", "meget", "mere",
    "bare", "altsaa", "altså", "faktisk", "egentlig", "sadan", "sådan",
    "noget", "nogle", "nogen", "dette", "denne", "disse", "mine", "dine",
    "siger", "sige", "sagde", "ved", "har", "have", "haft", "kan", "kunne",
    "skal", "skulle", "vil", "ville", "bliver", "blev", "vaere", "være",
    "vaeret", "været", "denne", "selv", "ogsaa", "igen", "lige", "siden",
})

_TITLE_WORD_RE = re.compile(r"[^\W\d_]+", re.UNICODE)

# Under denne lighed er ordene ikke i nærheden af hinanden. Uden gulvet gav
# «cykle» mod «michelle» stadig 0,375 (de deler bigrammet «le») og bidrog med
# 0,056 — nok til at flytte rangordenen i støj-båndet omkring cos 0,6.
_TITLE_MIN_SIM = 0.5


@lru_cache(maxsize=64)
def _title_tokens(query_text: str) -> tuple[str, ...]:
    """Emne-ordene i et spørgsmål. Cachet: samme streng spørges for hver kandidat."""
    return tuple(
        t for t in _TITLE_WORD_RE.findall((query_text or "").lower())
        if len(t) >= 4 and t not in _TITLE_STOPWORDS
    )


def _title_bigrams(word: str) -> set[str]:
    return {word[i:i + 2] for i in range(len(word) - 1)}


def _damerau_similarity(a: str, b: str) -> float:
    """1 - (Damerau-Levenshtein afstand / længste ord). 0.0-1.0.

    Damerau og ikke ren Levenshtein: «cykle» og «cykel» er ÉN ombytning fra
    hinanden (e/l), ikke to substitutioner. Målt 15/11-2026 var det præcis den
    ombytning der gjorde at spørgsmålet «hvilken cykle har jeg?» ikke fandt
    «Gogobest GF750+ cykel» — en simpel tegn-praefiks ramte slet ikke.
    """
    la, lb = len(a), len(b)
    if la == 0 or lb == 0:
        return 0.0
    prev2: list[int] = []
    prev = list(range(lb + 1))
    for i in range(1, la + 1):
        cur = [i] + [0] * lb
        for j in range(1, lb + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if (
                i > 1 and j > 1
                and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]
            ):
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        prev2, prev = prev, cur
    return max(0.0, 1.0 - prev[lb] / max(la, lb))


def _title_lexical_score(query_text: str, title: str) -> float:
    """Hvor meget af spørgsmålets emne-ord der faktisk står i titlen. 0.0-1.0.

    Bigram-overlap bruges som GRATIS forfilter (deler to ord ikke ét eneste
    bigram, er de ikke i nærheden af hinanden), og først derefter regnes
    Damerau-afstanden — den er dyrere og skal kun køres på reelle kandidater.
    """
    tokens = _title_tokens(query_text or "")
    if not tokens or not title:
        return 0.0
    words = [
        (w, _title_bigrams(w))
        for w in _TITLE_WORD_RE.findall(title.lower())
        if len(w) >= 3
    ]
    if not words:
        return 0.0

    total = 0.0
    for token in tokens:
        tb = _title_bigrams(token)
        if not tb:
            continue
        best = 0.0
        for word, wb in words:
            if not (tb & wb):
                continue
            sim = _damerau_similarity(token, word)
            if sim >= _TITLE_MIN_SIM and sim > best:
                best = sim
        total += best
    return total / len(tokens)


def compute_effective_salience(entry: BrainEntry, now: datetime) -> float:
    """Compute time-decayed salience with bump amplification + importance gate.

    Formula:
        effective = max(floor, importance * decay * (1 + 0.3*log2(1+bumps)))

    importance bliver den øvre grænse — en entry med importance=0.3 kan max
    have 0.3 i effektiv salience, uanset bumps. Det er importance-gaten.
    """
    last = entry.last_used_at or entry.created_at
    days = max(0.0, (now - last).total_seconds() / 86400.0)
    halflife = _HALFLIFE_DAYS[entry.kind]
    if math.isinf(halflife):
        decay = 1.0
    else:
        decay = math.exp(-days / halflife)
    bumps_factor = math.log2(1 + entry.salience_bumps) if entry.salience_bumps > 0 else 0.0
    raw = entry.salience_base * decay * (1.0 + 0.3 * bumps_factor)
    # Importance-ceiling: effektiv salience kan aldrig overstige importance
    effective = min(raw, entry.importance)
    return max(_SALIENCE_FLOOR, effective)


# ---------------------------------------------------------------------------
# Embedding + search
# ---------------------------------------------------------------------------


def _embed_text(text: str) -> np.ndarray:
    """Wrapper around eksisterende embedder. Override in tests via monkeypatch.

    Uses semantic_memory's nomic-embed-text via Ollama (768-dim float32).
    """
    from core.services.semantic_memory import _embed_ollama
    v = _embed_ollama(text)
    if v is None:
        # Fallback: zero vector (will sort to end of any cosine ranking)
        return np.zeros(768, dtype=np.float32)
    if not isinstance(v, np.ndarray):
        v = np.asarray(v, dtype=np.float32)
    return v.astype(np.float32, copy=False)


def _embed_texts(texts: list[str]) -> list[np.ndarray]:
    """Batch-variant af _embed_text: ÉT ollama round-trip for hele listen (via
    semantic_memory._embed_ollama_batch) i stedet for N serielle kald. Samme
    768-dim float32-kontrakt og zero-vektor-fallback pr. tekst som _embed_text,
    rækkefølge bevaret → resultater er identiske med [_embed_text(t) for t in texts]."""
    from core.services.semantic_memory import _embed_ollama_batch
    out: list[np.ndarray] = []
    for v in _embed_ollama_batch(list(texts)):
        if v is None:
            out.append(np.zeros(768, dtype=np.float32))
        elif not isinstance(v, np.ndarray):
            out.append(np.asarray(v, dtype=np.float32))
        else:
            out.append(v.astype(np.float32, copy=False))
    return out


def _embedding_to_blob(v: np.ndarray) -> bytes:
    return v.astype(np.float32, copy=False).tobytes()


def _embedding_from_blob(blob: bytes, dim: int) -> np.ndarray:
    return np.frombuffer(blob, dtype=np.float32).reshape(dim)


def embed_pending_entries() -> int:
    """Embed alle entries i index'et der mangler embedding. Returnerer antal."""
    conn = connect_index()
    count = 0
    try:
        rows = conn.execute(
            "SELECT id, title, path FROM brain_index "
            "WHERE embedding IS NULL AND status = 'active'"
        ).fetchall()
        for entry_id, title, rel_path in rows:
            full = _workspace_root() / rel_path
            try:
                _, body = parse_frontmatter(full)
            except Exception:
                # Posten bliver IKKE embeddet og bliver derfor liggende i
                # pending-saettet for evigt — den er usynlig for vektor-soegning
                # uden at nogen kan se hvorfor. Det er praecis samme form som
                # `verify_brain_entry` blev bygget til at afdaekke: «findes» og
                # «ulaeselig» maa ikke se ens ud.
                logger.warning(
                    "brain: kunne ikke laese %s for embedding — posten forbliver "
                    "upaaagtet i pending-saettet", rel_path, exc_info=True,
                )
                continue
            text = f"{title}\n\n{body}"
            v = _embed_text(text)
            conn.execute(
                "UPDATE brain_index SET embedding = ?, embedding_dim = ? WHERE id = ?",
                (_embedding_to_blob(v), len(v), entry_id),
            )
            count += 1
        conn.commit()
    finally:
        conn.close()
    return count


_VIS_LEVEL = {"public_safe": 0, "personal": 1, "intimate": 2}


def search_brain(
    *,
    query_text: str,
    kinds: list[str] | None = None,
    visibility_ceiling: str = "personal",
    limit: int = 5,
    domain: str | None = None,
    tags: list[str] | None = None,
    include_archived: bool = False,
    now: datetime | None = None,
    use_temporal_boost: bool = True,
    min_score: float = 0.0,
    min_cosine: float = 0.0,
) -> list[BrainEntry]:
    """Hybrid embedding search: 0.95*cosine + 0.05*effective_salience + temporal boost.

    Relevans dominerer; salience er tiebreaker (se _COSINE_WEIGHT).

    Visibility_ceiling filtrerer ud poster med højere visibility-niveau.
    Tags: hvis angivet, returnér kun entries der har ALLE de angivne tags (AND-match).
    Temporal boost (B4 Phase 2, 2026-06-09): entries with strong temporal edges
    to other entries get a lift of up to +0.15 on their final score.
    """
    scored = search_brain_scored(
        query_text=query_text, kinds=kinds, visibility_ceiling=visibility_ceiling,
        limit=limit, domain=domain, tags=tags, include_archived=include_archived,
        now=now, use_temporal_boost=use_temporal_boost, min_score=min_score,
        min_cosine=min_cosine,
    )
    return [read_entry(eid) for _, eid in scored]


def search_brain_scored(
    *,
    query_text: str,
    kinds: list[str] | None = None,
    visibility_ceiling: str = "personal",
    limit: int = 5,
    domain: str | None = None,
    tags: list[str] | None = None,
    include_archived: bool = False,
    now: datetime | None = None,
    use_temporal_boost: bool = True,
    min_score: float = 0.0,
    min_cosine: float = 0.0,
) -> list[tuple[float, str]]:
    """Som search_brain, men returnerer (score, entry_id) uden at læse filerne.

    2026-09-04 (memory repair, R1): den inline-beregnede salience manglede
    importance-loftet fra compute_effective_salience. En post med 17.794 bumps
    bidrog derfor 1,26 til scoren mens cosinus maksimalt bidrager 0,7 — de samme
    11 poster vandt uanset spørgsmål. Nu: eff = min(raw, importance), så
    salience-leddet kan højst give 0,3·importance.
    """
    now = now or datetime.now(timezone.utc)
    qv = _embed_text(query_text)
    ceiling_lvl = _VIS_LEVEL[visibility_ceiling]

    # Blob-kolonnen er IKKE med. Vektorerne kommer fra `brain_vector_cache`,
    # som holder dem som én matrix mellem søgninger. `indexed_at` er cachens
    # nøgle sammen med id'et — se modulets docstring for hvorfor det er nok.
    sql = """SELECT id, kind, visibility, salience_base, salience_bumps,
                    last_used_at, embedding_dim, created_at, tags,
                    importance, indexed_at, title
             FROM brain_index
             WHERE embedding IS NOT NULL"""
    params: list = []
    if not include_archived:
        sql += " AND status = 'active'"
    if kinds:
        ph = ",".join("?" * len(kinds))
        sql += f" AND kind IN ({ph})"
        params.extend(kinds)
    if domain:
        sql += " AND domain = ?"
        params.append(domain)

    conn = connect_index()
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()

    # FØRSTE PAS: de filtre der ikke kræver en vektor. Målt 27/9-2026 på CT105
    # kostede den gamle løkke 56,9 ms på at regne cosinus én række ad gangen
    # for 13.541 poster; den samme udregning som ÉN matmul tager 2,6 ms. Derfor
    # er rækkefølgen vendt om: filtrér først, regn så alle cosinusser på én gang.
    beholdt: list[tuple] = []
    noegler: list[tuple[str, str]] = []
    for row in rows:
        entry_id, kind, vis, sal_base, bumps, last_used, emb_dim, created_at = row[:8]
        entry_tags_raw = row[8] if len(row) > 8 else "[]"
        try:
            importance = float(row[9]) if len(row) > 9 and row[9] is not None else 1.0
        except (TypeError, ValueError):
            # En raekke med en ikke-numerisk importance faar 1.0 — det HOEJESTE
            # loft. En korrupt vaerdi loefter altsaa posten til maksimal vaegt
            # i stedet for at falde tilbage til kind-defaulten. Retningen er
            # bevaret (den er maalt), men den skal kunne ses.
            logger.warning(
                "brain: importance for %s er ikke numerisk (%r) — bruger 1.0",
                row[0], row[9] if len(row) > 9 else None,
            )
            importance = 1.0
        indexed_at = row[10] if len(row) > 10 else ""
        # Titel hentes fra indekset, ikke fra filen: den ligger allerede i
        # brain_index, så det leksikalske led koster ét felt mere i SELECT —
        # ingen fil-I/O, ingen ny tabel. (15/11-2026)
        entry_title = row[11] if len(row) > 11 and row[11] else ""
        if _VIS_LEVEL[vis] > ceiling_lvl:
            continue

        # Tags filter: AND-match — alle angivne tags skal være til stede
        if tags:
            try:
                entry_tags = json.loads(entry_tags_raw) if isinstance(entry_tags_raw, str) else (entry_tags_raw or [])
            except (json.JSONDecodeError, TypeError):
                # Uden et spor betyder en korrupt tags-kolonne «ingen tags», og
                # posten falder UD af ethvert tag-filter — den bliver usynlig
                # i praecis de soegninger hvor nogen bad om den.
                logger.warning(
                    "brain: tags for %s er ikke gyldig JSON (%r) — behandles "
                    "som tom", entry_id, entry_tags_raw,
                )
                entry_tags = []
            if not all(t in entry_tags for t in tags):
                continue

        beholdt.append(
            (entry_id, kind, sal_base, bumps, last_used, created_at, importance,
             entry_title)
        )
        noegler.append((entry_id, indexed_at or ""))

    cosinusser = brain_vector_cache.cosinus(noegler, qv)

    # ANDET PAS: relevans-filter og salience, nu hvor cosinus allerede er regnet.
    candidate_ids: list[str] = []
    scored: list[tuple[float, str]] = []
    for (entry_id, kind, sal_base, bumps, last_used, created_at, importance,
         entry_title), cos_np in zip(beholdt, cosinusser):
        cos = float(cos_np)

        # Relevans-floor på COS-komponenten (Jarvis-spec 2026-06-23 #3, runde 2):
        # min_score på den KOMBINEREDE score virkede ikke — 0.3*salience lod høj-salience
        # men irrelevante fakta (nyligt-committet Counterfactuals, cos=0.37) klatre op.
        # Filtrér på ren embedding-relevans i stedet, så salience ikke kan redde et
        # topisk irrelevant faktum. (nomic har høj baseline-cos → ~0.52 skærer halen.)
        if min_cosine > 0.0 and cos < min_cosine:
            continue

        # Effektiv salience uden at læse fil (genberegnet inline)
        last = _parse_iso(last_used) if last_used else _parse_iso(created_at)
        days = max(0.0, (now - last).total_seconds() / 86400.0)
        halflife = _HALFLIFE_DAYS[kind]
        decay = 1.0 if math.isinf(halflife) else math.exp(-days / halflife)
        bumps_factor = math.log2(1 + bumps) if bumps > 0 else 0.0
        raw_eff = sal_base * decay * (1.0 + 0.3 * bumps_factor)
        # Importance-loft — samme regel som compute_effective_salience. Uden
        # loftet var bumps en positiv feedback-loop (R1, 2026-09-04).
        eff = max(_SALIENCE_FLOOR, min(raw_eff, importance))

        lex = _title_lexical_score(query_text, entry_title)
        score = _COSINE_WEIGHT * cos + _SALIENCE_WEIGHT * eff + _TITLE_WEIGHT * lex
        scored.append((score, entry_id))
        candidate_ids.append(entry_id)

    # B4 Phase 2 — temporal boost: entries with strong edges get a lift
    #
    # AFSKÆRINGEN ER EKSAKT, IKKE EN TILNÆRMELSE (27/9-2026). Før blev boosten
    # slået op for ALLE kandidater — målt 13.534 — for at returnere fem. Det
    # gav en `IN (...)` med 13.534 pladsholdere, TO gange (from_id og to_id),
    # altså 27.068 parametre pr. søgning.
    #
    # Målt: `search_brain` tog 551 ms, hvoraf boosten var 426. Til
    # sammenligning er selve vektor-matmul'en 2,5 ms. 77 % af tiden gik til at
    # berige poster ingen nogensinde ser.
    #
    # Boosten kan kun HÆVE en score, og den er loftet: `boost_factor × max
    # confidence`. Målt i produktionen ligger confidence mellem 0,50 og 0,98,
    # så loftet er 0,147. En post hvis GRUNDSCORE ligger mere end loftet under
    # den `limit`-te bedste kan derfor aldrig overhale den — heller ikke hvis
    # den får fuld boost og den anden får nul. Rangeringen bliver identisk;
    # det er ikke et gæt, det er en ulighed.
    if use_temporal_boost and candidate_ids:
        scored.sort(reverse=True)
        if len(scored) > limit > 0:
            graense = scored[limit - 1][0] - _MAX_TEMPORAL_BOOST
            relevante = [eid for sc, eid in scored if sc >= graense]
        else:
            relevante = candidate_ids
        temporal_boosts = _compute_search_temporal_boost(relevante)
        scored = [
            (s + temporal_boosts.get(eid, 0.0), eid)
            for s, eid in scored
        ]

    scored.sort(reverse=True)
    # Relevans-cutoff (Jarvis-spec 2026-06-23 #3): FØR returneredes top-K uanset hvor
    # lav scoren var → 6 af 8 brain-fakta var irrelevante for samtalen. min_score skærer
    # støjen (score = 0.95*cos + 0.05*eff). Default 0.0 = bagudkompatibel (intet filter).
    if min_score > 0.0:
        scored = [(s, eid) for s, eid in scored if s >= min_score]
    return scored[:limit]


# Den ENESTE tærskel der bestemmer om en temporal edge nogensinde bliver LÆST.
# Oprydningen bruger samme konstant, så de to ikke kan glide fra hinanden —
# hvilket er præcis det der skete: prune slettede under 0.2, mens den laveste
# værdi i tabellen var 0.4, så den fjernede nul rækker i tre måneder mens
# tabellen voksede til 2,81 mio. rækker / 1,2 GB (målt 2026-08-30).
TEMPORAL_EDGE_READ_MIN_CONFIDENCE = 0.5

# Loft pr. node, pr. retning. Uden et loft vokser grafen kvadratisk med
# antallet af entries.
#
# 64 er IKKE valgt fordi halen er usynlig. Den ene læser
# (_compute_search_temporal_boost) ser kun MAX(confidence) og ville få samme
# svar med et loft på 1 — men den anden (temporal_boost_recall) bruger
# kanterne som naboskab og mister en svag nabo for hver kant der skæres.
# Loftet er derfor et kompromis, ikke en no-op: det beholder de 64 stærkeste
# naboer i hver retning og skærer resten.
TEMPORAL_EDGE_MAX_PER_NODE = 64


#: Loftet over hvad en temporal boost kan flytte en score. `boost_factor`
#: (0,15) gange den højeste confidence i basen. Målt 27/9-2026: confidence
#: ligger mellem 0,50 og 0,98 over alle 493.339 kanter, så 0,15 er et sikkert
#: loft — det holder selv hvis en fremtidig kant får confidence 1,0.
#:
#: Bruges til at afskære hvilke kandidater der overhovedet kan flytte sig ind
#: i top-K. Hæves `boost_factor`, skal dette tal følge med, ellers bliver
#: afskæringen for stram og rangeringen ændrer sig stille.
#:
#: 5/11-2026: sænket 0,15 -> 0,03. Boosten er uafhængig af relevans, og 0,15 var
#: større end hele cosinus-spændvidden (p99-minus-median 0,06-0,07) — efter at
#: salience var rettet løftede den stadig topisk irrelevante poster ind på
#: plads 2-3 ("hvad er el-cyklens watt"). 0,03 ligger under spændvidden, så den
#: kun afgør nær-lige poster, ligesom salience (_SALIENCE_WEIGHT).
_MAX_TEMPORAL_BOOST = 0.03


def _compute_search_temporal_boost(
    candidate_ids: list[str],
    *,
    boost_factor: float = _MAX_TEMPORAL_BOOST,
    min_confidence: float = TEMPORAL_EDGE_READ_MIN_CONFIDENCE,
) -> dict[str, float]:
    """Compute temporal boost for search candidates.

    For each candidate, looks up its combined temporal edges and returns
    a boost value: boost_factor × max(confidence) for edges ≥ min_confidence.
    Candidates with no qualifying edges get 0.0 boost.
    """
    if not candidate_ids:
        return {}
    n = len(candidate_ids)
    ph = ",".join("?" * n)
    sql = (
        f"SELECT entry_id, MAX(confidence) AS best_conf FROM ("
        f"  SELECT from_id AS entry_id, confidence FROM brain_temporal_edges "
        f"    WHERE from_id IN ({ph}) AND relation_type='combined' AND confidence >= ?"
        f"  UNION ALL "
        f"  SELECT to_id AS entry_id, confidence FROM brain_temporal_edges "
        f"    WHERE to_id IN ({ph}) AND relation_type='combined' AND confidence >= ?"
        f") GROUP BY entry_id"
    )
    params = (*candidate_ids, min_confidence, *candidate_ids, min_confidence)

    conn = connect_index()
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()

    boosts: dict[str, float] = {}
    for entry_id, best_conf in rows:
        boost = round(best_conf * boost_factor, 4)
        if boost > 0.0:
            boosts[entry_id] = boost
    return boosts


def bump_salience(
    entry_id: str,
    now: datetime | None = None,
    *,
    min_interval_hours: float = 24.0,
) -> None:
    """Increments salience_bumps + recall_count + opdaterer last_used_at i index OG fil.

    Filen er sandhed; index opdateres synkront. Hvis fil-update fejler,
    rejeses exception (caller-decides). Reindex-loop'et fanger evt. drift.

    2026-06-08 (Memory Fix Phase 1): adds recall_count increment alongside
    salience_bumps. recall_count tracks total reads (search hits + direct
    reads), while salience_bumps tracks search-surface frequency specifically.

    2026-09-04 (memory repair, R1): salience_bumps stiger højst én gang pr.
    ``min_interval_hours`` pr. post. recall_count og last_used_at opdateres
    altid. Før kunne én post samle 17.794 bumps ved at blive returneret hver tur.
    """
    now = now or datetime.now(timezone.utc)
    entry = read_entry(entry_id)
    _last = entry.last_used_at
    if _last is not None and _last.tzinfo is None:
        _last = _last.replace(tzinfo=timezone.utc)
    _recent = (
        _last is not None
        and (now - _last).total_seconds() < float(min_interval_hours) * 3600.0
    )
    if not _recent:
        entry.salience_bumps += 1
    entry.recall_count += 1
    entry.last_used_at = now
    entry.updated_at = now

    # Re-render fil med opdateret frontmatter
    md = render_entry_markdown(entry)
    fpath = _workspace_root() / _index_path_for(entry_id)
    _atomic_write(fpath, md)

    # Update index
    fhash = _file_hash(md)
    conn = connect_index()
    try:
        conn.execute(
            """UPDATE brain_index
               SET salience_bumps = ?, recall_count = ?, last_used_at = ?,
                   updated_at = ?, file_hash = ?, indexed_at = ?
               WHERE id = ?""",
            (entry.salience_bumps, entry.recall_count, _iso(now),
             _iso(now), fhash, _iso(now), entry_id),
        )
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Lifecycle: archive, supersede, rebuild_index
# ---------------------------------------------------------------------------


def archive_entry(
    entry_id: str, *, reason: str = "manual", now: datetime | None = None,
) -> None:
    """Mark entry as archived and move file to _archive/<kind>/."""
    now = now or datetime.now(timezone.utc)
    entry = read_entry(entry_id)
    entry.status = "archived"
    entry.updated_at = now

    old_path = _workspace_root() / _index_path_for(entry_id)
    new_dir = brain_dir() / "_archive" / entry.kind
    new_path = new_dir / old_path.name
    md = render_entry_markdown(entry)
    _atomic_write(new_path, md)
    if old_path.exists():
        old_path.unlink()

    rel = str(new_path.relative_to(_workspace_root()))
    fhash = _file_hash(md)
    conn = connect_index()
    try:
        conn.execute(
            "UPDATE brain_index SET status='archived', path=?, file_hash=?, "
            "updated_at=?, indexed_at=? WHERE id=?",
            (rel, fhash, _iso(now), _iso(now), entry_id),
        )
        conn.commit()
    finally:
        conn.close()


def supersede(
    *, old_ids: list[str], new_id: str, now: datetime | None = None,
) -> None:
    """Mark old entries as superseded by new_id (keeps files in place)."""
    now = now or datetime.now(timezone.utc)
    for old_id in old_ids:
        e = read_entry(old_id)
        e.status = "superseded"
        e.superseded_by = new_id
        e.updated_at = now
        md = render_entry_markdown(e)
        path = _workspace_root() / _index_path_for(old_id)
        _atomic_write(path, md)
        fhash = _file_hash(md)
        conn = connect_index()
        try:
            conn.execute(
                "UPDATE brain_index SET status='superseded', superseded_by=?, "
                "file_hash=?, updated_at=?, indexed_at=? WHERE id=?",
                (new_id, fhash, _iso(now), _iso(now), old_id),
            )
            conn.commit()
        finally:
            conn.close()


def prune_orphaned_index_rows(*, maks_andel: float = 0.10) -> dict[str, int]:
    """Fjern indeks-rækker hvis markdown-fil er væk. Den MODSATTE retning.

    `rebuild_index_from_files` går kun én vej: filer → indeks. Den kan tilføje
    og opdatere, og den kan strukturelt aldrig fjerne en række hvis fil er
    slettet — uanset hvor mange gange den kører. Derfor blev seks rækker
    liggende som `active` fra maj 2026 og blev prøvet som kandidater ved hvert
    inferens-pass, for evigt.

    En kommentar i inferens-løkken lovede at «the row will get cleaned up by
    the next consolidation pass». Den pass findes (`_run_theme_consolidation_pass`)
    og er en stub der returnerer 0, og der har aldrig været et eneste
    `DELETE FROM brain_index` i repoet. Løftet havde ingen mekanisme bag sig.

    **Indekset er afledt, filerne er sandheden.** `rebuild_index_from_files`
    kan genskabe enhver række fra sin fil, så en række uden fil taber intet
    ved at forsvinde — indholdet var allerede væk.

    ## Værnet, og hvorfor det er nødvendigt

    «Filen findes ikke» betyder normalt at én post blev slettet. Men det
    betyder det SAMME hvis hele mappen er utilgængelig — forkert `JARVIS_HOME`,
    en mount der ikke kom op, et fejlslagent deploy. Uden et værn ville den
    situation slette hele indekset, og den ville se ud som en vellykket
    oprydning.

    Derfor: er mappen væk, gøres intet. Og overstiger andelen af forældreløse
    `maks_andel`, afvises hele kørslen og siges højt — det er et symptom, ikke
    et oprydningsbehov.
    """
    root = brain_dir()
    if not root.exists():
        return {"fjernet": 0, "foraeldreloese": 0, "afvist": 1}

    ws = _workspace_root()
    conn = connect_index()
    try:
        raekker = conn.execute("SELECT id, path FROM brain_index").fetchall()
        i_alt = len(raekker)
        forsvundne = [str(r[0]) for r in raekker if not (ws / str(r[1])).exists()]
        antal = len(forsvundne)
        if not antal:
            return {"fjernet": 0, "foraeldreloese": 0, "afvist": 0}

        if i_alt and (antal / i_alt) > maks_andel:
            # SIG DET HOEJT og roer intet. Saa stor en andel er ikke seks
            # slettede poster; det er en mappe der ikke er der.
            try:
                import logging
                logging.getLogger(__name__).error(
                    "brain: %d af %d indeks-raekker peger paa filer der ikke findes "
                    "(%.0f%%) — oprydning AFVIST, det ligner en utilgaengelig mappe "
                    "snarere end slettede poster", antal, i_alt, 100 * antal / i_alt)
            except Exception:
                # Logningen selv fejlede. Saa forsvinder det ENESTE spor om at
                # oprydningen blev afvist — og afvisningen ser ud som en
                # vellykket oprydning med nul slettede poster.
                logger.warning(
                    "brain: kunne ikke logge den afviste oprydning (%d/%d "
                    "foraeldroese) — afvisningen skete stadig", antal, i_alt,
                    exc_info=True,
                )
            return {"fjernet": 0, "foraeldreloese": antal, "afvist": 1}

        conn.executemany("DELETE FROM brain_index WHERE id = ?",
                         [(i,) for i in forsvundne])
        conn.commit()
        return {"fjernet": antal, "foraeldreloese": antal, "afvist": 0}
    finally:
        conn.close()


def rebuild_index_from_files() -> int:
    """Scan brain_dir() for .md files; new/changed hash → update index.

    Returnerer antal rækker der blev tilføjet eller opdateret denne kørsel.
    Idempotent — anden kørsel uden ændringer returnerer 0.
    """
    root = brain_dir()
    if not root.exists():
        return 0
    changes = 0
    missing_frontmatter = 0
    now = datetime.now(timezone.utc)
    conn = connect_index()
    try:
        for kind_dir in root.iterdir():
            if not kind_dir.is_dir() or kind_dir.name.startswith("_"):
                continue
            kind = kind_dir.name
            if kind not in _VALID_KINDS:
                continue
            for md_path in kind_dir.glob("*.md"):
                rel = str(md_path.relative_to(_workspace_root()))
                try:
                    file_stat = md_path.stat()
                except OSError:  # Filen kan forsvinde mellem glob og stat; næste pass tager den.
                    continue
                row = conn.execute(
                    """SELECT id, file_hash, file_mtime_ns, file_size
                       FROM brain_index WHERE path = ?""",
                    (rel,),
                ).fetchone()
                if (
                    row is not None
                    and row[2] == file_stat.st_mtime_ns
                    and row[3] == file_stat.st_size
                ):
                    continue
                try:
                    fm, _body = parse_frontmatter(md_path)
                except MissingFrontmatterError:
                    missing_frontmatter += 1
                    continue
                except Exception:
                    # Filen findes men kan ikke parses. Uden et spor ser det ud
                    # som om den ikke var aendret — og indekset beholder en
                    # foraeldet raekke der peger paa et indhold der ikke findes.
                    logger.warning(
                        "brain: kunne ikke parses under reindex — springer over: %s",
                        md_path, exc_info=True,
                    )
                    continue
                text = md_path.read_text(encoding="utf-8")
                fhash = _file_hash(text)
                if row is None or row[0] != fm["id"]:
                    row = conn.execute(
                        """SELECT id, file_hash, file_mtime_ns, file_size
                           FROM brain_index WHERE id = ?""",
                        (fm["id"],),
                    ).fetchone()
                if row is None:
                    conn.execute(
                        """INSERT INTO brain_index
                           (id, path, kind, visibility, domain, title,
                            created_at, updated_at, last_used_at,
                            salience_base, salience_bumps, recall_count,
                            importance, tags, related, status, superseded_by,
                            file_hash, file_mtime_ns, file_size,
                            embedding, embedding_dim, indexed_at)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL,NULL,?)""",
                        (
                            fm["id"], rel, kind, fm["visibility"], fm["domain"],
                            fm["title"], fm["created_at"],
                            fm.get("updated_at", fm["created_at"]),
                            fm.get("last_used_at"),
                            fm.get("salience_base", 1.0),
                            fm.get("salience_bumps", 0),
                            int(fm.get("recall_count", 0)),
                            float(fm.get("importance", _IMPORTANCE_BY_KIND.get(kind, 0.5))),
                            json.dumps(fm.get("tags") or []),
                            json.dumps(fm.get("related") or []),
                            fm.get("status", "active"),
                            fm.get("superseded_by"),
                            fhash,
                            file_stat.st_mtime_ns,
                            file_stat.st_size,
                            _iso(now),
                        ),
                    )
                    changes += 1
                elif row[1] != fhash:
                    conn.execute(
                        """UPDATE brain_index
                           SET path=?, kind=?, visibility=?, domain=?, title=?,
                               updated_at=?, last_used_at=?, salience_base=?,
                               salience_bumps=?, recall_count=?, importance=?,
                               tags=?, related=?, status=?, superseded_by=?,
                               file_hash=?, file_mtime_ns=?, file_size=?,
                               embedding=NULL, embedding_dim=NULL,
                               indexed_at=?
                           WHERE id=?""",
                        (
                            rel, kind, fm["visibility"], fm["domain"], fm["title"],
                            # 11/10-2026: UPDATE-grenen sendte `fm.get("updated_at")`
                            # direkte. Kolonnen er NOT NULL, så en fil uden
                            # `updated_at` i frontmatter kastede
                            # "NOT NULL constraint failed: brain_index.updated_at"
                            # og HELE reindex-passet døde — ikke bare den ene fil.
                            # INSERT-grenen ovenfor faldt allerede tilbage til
                            # created_at; nu gør UPDATE det samme.
                            fm.get("updated_at") or fm["created_at"],
                            fm.get("last_used_at"),
                            fm.get("salience_base", 1.0),
                            fm.get("salience_bumps", 0),
                            int(fm.get("recall_count", 0)),
                            float(fm.get("importance", _IMPORTANCE_BY_KIND.get(kind, 0.5))),
                            json.dumps(fm.get("tags") or []),
                            json.dumps(fm.get("related") or []),
                            fm.get("status", "active"),
                            fm.get("superseded_by"),
                            fhash,
                            file_stat.st_mtime_ns,
                            file_stat.st_size,
                            _iso(now),
                            fm["id"],
                        ),
                    )
                    changes += 1
                else:
                    # Første pass efter migrationen udfylder kun stat-cachen.
                    # Det er ikke en indholdsændring og skal derfor ikke nulstille
                    # embedding eller tælle som en ændret brain-post.
                    conn.execute(
                        """UPDATE brain_index
                           SET file_mtime_ns = ?, file_size = ?
                           WHERE id = ?""",
                        (file_stat.st_mtime_ns, file_stat.st_size, fm["id"]),
                    )
        if missing_frontmatter:
            logger.warning(
                "brain: sprang over %d filer uden frontmatter under reindex; "
                "indekset er ufuldstaendigt",
                missing_frontmatter,
            )
        conn.commit()
    finally:
        conn.close()
    return changes


# ---------------------------------------------------------------------------
# B4 — Temporal linking (2026-06-09)
# ---------------------------------------------------------------------------


def _extract_text_for_entry(entry_id: str, *, rel_path: str | None = None,
                            title: str | None = None) -> str:
    """Read entry content from disk for entity/semantic analysis.

    ## Hvorfor den ikke kalder ``read_entry`` (målt 25/9-2026)

    ``infer_temporal_edges`` kalder denne for HVER aktiv kandidat — 13.225
    gange pr. udledning. Den gamle krop gik gennem ``read_entry`` →
    ``parse_frontmatter`` → ``yaml.safe_load``, og en profilering viste at
    YAML-parsingen alene stod for **38,7 af 46 sekunder** (13.225 kald til
    ``yaml.composer.compose_node``). Det var hele grunden til at
    ``central_brain_link`` overskred sit 75s-loft hvert andet minut og
    blokerede cadence-køen, så ``central_incident_retention`` aldrig nåede
    frem — Centralen stod gul af en langsom YAML-parser.

    Vi skal kun bruge titel + brødtekst. Titlen står allerede i kandidat-
    SELECT'et, og brødteksten er alt efter frontmatter-blokken. Derfor:
    læs filen, skær frontmatteren af på samme separator som
    ``parse_frontmatter`` (``\\n---\\n``), og rør ikke YAML.

    ## Hvorfor sti og titel kan komme udefra (målt 25/9-2026, anden runde)

    Efter YAML-fixen tog udledningen stadig 5,1s, og profilen viste hvorfor:
    **13.226 ``sqlite3.connect`` + 13.226 ``close``** — ét opslag pr. kandidat.
    Kalderen har allerede både sti og titel fra sit kandidat-SELECT, så den
    sender dem med. Uden dem slår vi op selv (bagudkompatibelt for andre
    kaldere og tests).

    Kontrakten er den samme — inklusive ``ValueError`` for manglende eller
    utermineret frontmatter, så regressions-testen fra 12/9 (én brækket fil
    må ikke dræbe hele løkken) stadig ser den samme fejl.
    """
    if rel_path is None or title is None:
        conn = connect_index()
        try:
            row = conn.execute(
                "SELECT path, title FROM brain_index WHERE id = ?", (entry_id,)
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            raise KeyError(f"no brain entry with id {entry_id}")
        rel_path, title = row
    path = _workspace_root() / rel_path
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise ValueError(f"missing frontmatter in {path}")
    parts = text.split("\n---\n", 1)
    if len(parts) != 2:
        raise ValueError(f"unterminated frontmatter in {path}")
    body = parts[1]
    return f"{title}\n\n{body.strip()}"


def _temporal_similarity_score(hours_apart: float) -> float:
    """Score 0.0–1.0 based on temporal proximity. 1.0 at ≤1h, decays to 0 at 24h."""
    if hours_apart <= 1.0:
        return 1.0
    if hours_apart >= 24.0:
        return 0.0
    # Exponential decay from 1→0 over the remaining 23h
    return max(0.0, 1.0 - (hours_apart - 1.0) / 23.0)


def _cosine_similarity(a_vec: np.ndarray, b_vec: np.ndarray) -> float:
    denom = float(np.linalg.norm(a_vec) * np.linalg.norm(b_vec))
    if denom < 1e-9:
        return 0.0
    return float(np.dot(a_vec, b_vec) / denom)


def _compute_temporal_confidence(
    *,
    temporal: float,
    semantic: float,
    entity: float,
    is_chain: bool,
    chain_score: float = 0.0,
) -> float:
    """Combine four signals into a single confidence score (0.0–1.0).

    Formula: 0.4×temporal + 0.4×semantic + 0.2×entity, +0.15×chain_score.
    Cap at 0.98 max.
    """
    confidence = 0.4 * temporal + 0.4 * semantic + 0.2 * entity
    chain_bonus = 0.15 * chain_score
    confidence += chain_bonus
    return min(confidence, 0.98)


def _compute_chain_score(
    *,
    new_entry: BrainEntry,
    cand_entry: BrainEntry,
    hours_apart: float,
    cand_related: list[str],
) -> float:
    """Compute chain signal score (0.0–1.0) between two entries.

    Three sub-signals fused with decreasing weight:
    1. **Sequence** (0.5): Same domain + close in time (≤2h) → strong chain
    2. **Topic thread** (0.3): Similar title stems (common prefix ≥4 chars) → moderate
    3. **Reference overlap** (0.2): Shared entries in ``related`` fields → weak

    Returns a score in [0.0, 1.0].
    """
    # --- 1. Sequence detection ---
    seq_score = 0.0
    if new_entry.domain == cand_entry.domain and hours_apart <= 2.0:
        seq_score = 1.0 - (hours_apart / 2.0)  # linear decay 1→0 over 2h

    # --- 2. Topic thread detection ---
    topic_score = 0.0
    new_title = new_entry.title.lower()
    cand_title = cand_entry.title.lower()
    # Find common prefix of non-empty words
    new_words = new_title.split()
    cand_words = cand_title.split()
    common_prefix_len = 0
    for a, b in zip(new_words, cand_words):
        if a == b and len(a) >= 4:
            common_prefix_len += len(a)
        else:
            break
    if common_prefix_len >= 4 and common_prefix_len >= len(new_title.replace(" ", "")) * 0.3:
        topic_score = min(1.0, common_prefix_len / 20.0)

    # --- 3. Reference overlap ---
    ref_score = 0.0
    new_related = set(new_entry.related or [])
    if cand_related:
        shared = new_related & set(cand_related)
        if shared and new_related:
            ref_score = len(shared) / max(len(new_related), 1)

    # Fuse with weights
    chain_score = 0.5 * seq_score + 0.3 * topic_score + 0.2 * ref_score
    return min(chain_score, 1.0)


def infer_temporal_edges(
    new_entry_id: str,
    now: datetime | None = None,
) -> int:
    """Run four-signal inference between a new entry and all existing active entries.

    For each candidate pair, computes temporal, semantic, entity and chain signals,
    combines into a confidence score (0.4×temporal + 0.4×semantic + 0.2×entity
    +0.15 if chain), and stores qualifying edges (confidence ≥ 0.4) in
    ``brain_temporal_edges``.

    Returns the number of edges created.
    """
    now = now or datetime.now(timezone.utc)
    from core.services.multi_signal_retrieval import entity_overlap_score

    # 2026-06-09 (Claude): if the new entry's markdown file is missing
    # (stale brain_index row), abort silently rather than crash. The
    # row will get cleaned up by the next consolidation pass.
    try:
        new_entry = read_entry(new_entry_id)
    except (FileNotFoundError, OSError, KeyError):
        return 0
    new_text = f"{new_entry.title}\n\n{new_entry.content}"
    new_created = new_entry.created_at

    # Embed the new entry inline (it was just written — no embedding yet)
    new_vec = _embed_text(new_text)

    conn = connect_index()
    try:
        candidates = conn.execute(
            """SELECT id, created_at, embedding, embedding_dim, title, domain,
                      related, kind, visibility, path
               FROM brain_index
               WHERE id != ? AND status = 'active'
                 AND embedding IS NOT NULL""",
            (new_entry_id,),
        ).fetchall()
    finally:
        conn.close()

    # 2026-09-25: kanterne samles op og skrives i ÉN transaktion bagefter.
    # Den gamle vej kaldte `_store_temporal_edge` pr. kant — 8.883
    # connect+commit+close for én post, målt 27s. Det spiste
    # cadence-budgettet, fik `central_brain_link` til at overskride 75s
    # hvert andet minut, og holdt `central_incident_retention` fra at nå
    # frem — så Centralen stod gul.
    pending_edges: list[tuple[str, str, float, str]] = []

    for (cand_id, cand_created_str, emb_blob, emb_dim, cand_title,
         cand_domain, cand_related_raw, cand_kind, cand_visibility,
         cand_path) in candidates:
        cand_created = _parse_iso(cand_created_str)
        if cand_created is None:
            continue

        # --- 1. Temporal signal ---
        hours_apart = abs((new_created - cand_created).total_seconds()) / 3600.0
        temporal_score = _temporal_similarity_score(hours_apart)

        # --- 2. Semantic signal ---
        if emb_blob is not None and emb_dim is not None:
            cand_vec = _embedding_from_blob(emb_blob, emb_dim)
            semantic_score = _cosine_similarity(new_vec, cand_vec)
        else:
            semantic_score = 0.0

        # --- 3. Entity signal ---
        # 2026-06-09 (Claude): also catch FileNotFoundError/OSError so
        # stale brain_index rows pointing at deleted markdown files
        # don't crash the inference loop — meanwhile we just skip the
        # candidate silently. (jarvis_brain.py has no module-level
        # logger; emitting one here would be a regression.)
        #
        # 2026-09-12: this comment used to promise that "the row will get
        # cleaned up by the next consolidation pass". It never was.
        # `_run_theme_consolidation_pass` is a stub returning 0, and the repo
        # had no `DELETE FROM brain_index` at all — so six rows sat `active`
        # from May and were retried on every pass. `prune_orphaned_index_rows`
        # is that cleanup, and `reindex_once` now calls it.
        #
        # 2026-09-12: `parse_frontmatter` also raises ValueError (missing or
        # unterminated frontmatter) and yaml.safe_load raises YAMLError (a
        # title containing ": " without quoting). Neither was caught, so ONE
        # malformed file aborted the whole candidate loop for every entry that
        # had it as a candidate — and the candidate set is ALL active entries,
        # not just related ones. Measured: 2 of 7954 files were malformed and
        # hung 14 entries permanently (126 warnings/day, 9 per entry, forever,
        # because an entry with no edges stays in the catch-up set).
        try:
            # 2026-09-25: sti og titel kommer fra kandidat-SELECT'et ovenfor.
            # Uden dem slog funktionen hver kandidat op i brain_index igen —
            # målt: 13.226 ``sqlite3.connect`` pr. udledning, 5,1s af turen.
            cand_text = _extract_text_for_entry(
                cand_id, rel_path=cand_path, title=cand_title
            )
        except (KeyError, FileNotFoundError, OSError, ValueError, yaml.YAMLError):
            # Kandidaten kan ikke laeses. Den springes over — men uden et spor
            # ser det ud som om den ikke havde noget tilfaelles med posten, og
            # kanten bliver aldrig udledt. Maalt 25/9-2026: 2 af 7954 filer var
            # misdannede og holdt 14 poster fast i catch-up-saettet for evigt.
            logger.warning(
                "brain: kunne ikke laese kandidat %s under temporal-inferens — "
                "springer over", cand_id, exc_info=True,
            )
            continue
        entity_score = entity_overlap_score(new_text, cand_text)

        # --- 4. Chain signal (B4 Phase 4, 2026-06-09) ---
        cand_related = []
        if cand_related_raw:
            try:
                cand_related = json.loads(cand_related_raw) if isinstance(cand_related_raw, str) else (cand_related_raw or [])
            except (json.JSONDecodeError, TypeError):
                # En korrupt related-kolonne betyder «ingen kanter» — kandidaten
                # faar derfor ingen chain-signal og kanten udledes aldrig.
                logger.warning(
                    "brain: related for kandidat %s er ikke gyldig JSON (%r) — "
                    "behandles som tom", cand_id, cand_related_raw,
                )
                cand_related = []
        # 2026-06-09 (Claude): kind/visibility were hardcoded to ""
        # which fails BrainEntry.__post_init__ validation. Pull the
        # actual values from the SELECT — they're cheap.
        cand_entry = BrainEntry(
            id=cand_id, kind=cand_kind or "indsigt",
            visibility=cand_visibility or "personal",
            domain=cand_domain or "",
            title=cand_title, content="",
            created_at=cand_created, updated_at=cand_created,
            last_used_at=None, salience_base=0.5, salience_bumps=0,
            importance=0.5, related=cand_related, tags=[],
            trigger="spontaneous", status="active",
        )
        chain_score = _compute_chain_score(
            new_entry=new_entry,
            cand_entry=cand_entry,
            hours_apart=hours_apart,
            cand_related=cand_related,
        )

        confidence = _compute_temporal_confidence(
            temporal=temporal_score,
            semantic=semantic_score,
            entity=entity_score,
            is_chain=chain_score >= 0.5,
            chain_score=chain_score,
        )

        # Samme tærskel som LÆSEREN. Skrivningen lå på 0,4 mens
        # `_compute_search_temporal_boost` kræver 0,5, så båndet 0,4–0,5 blev
        # skrevet ned, aldrig læst, og slettet igen af `prune_unreadable_edges`
        # ved næste pas. Ren rundgang (målt 17/9-2026: 966 saadanne raekker laa
        # og ventede paa at blive fjernet). Én konstant, så de to ikke kan
        # glide fra hinanden igen.
        if confidence < TEMPORAL_EDGE_READ_MIN_CONFIDENCE:
            continue

        # Reasoning string for audit trail
        reasoning = (
            f"t={temporal_score:.2f}/s={semantic_score:.2f}/"
            f"e={entity_score:.2f}/c={chain_score:.2f}"
        )

        pending_edges.append((new_entry_id, cand_id, confidence, reasoning))

    # LOFTET GÆLDER VED SKRIVNING, IKKE FØRST VED OPRYDNING (27/9-2026).
    #
    # `TEMPORAL_EDGE_MAX_PER_NODE` fandtes kun i `prune_dense_edges`, som kører
    # ÉN GANG I DØGNET. Skriveren havde intet loft: en ny post fik en kant til
    # hver eneste kandidat der kom over tærsklen.
    #
    # Gennemsnittet skjuler det. Målt over en uge på CT105 skriver en ny post
    # ~50 kanter — under loftet. Det er udskriderne der gør skaden: 27/9-2026
    # havde to poster fra samme formiddag 8.024 kanter HVER, 125 gange loftet,
    # og de to stod for 16.048 af dagens 18.304 kanter mens de øvrige 49 poster
    # tilsammen skrev omkring 256. Oprydningen ville have fjernet 15.945 rækker
    # næste gang den kørte — altså op til et døgn senere.
    #
    # Læseren (`_compute_search_temporal_boost`) tager MAX(confidence) pr.
    # kandidat. Af den nye posts egne kanter læses altså nøjagtig ÉN. Top-64 er
    # allerede 64 gange mere end nogen nogensinde ser, og det er præcis den
    # mængde den daglige oprydning ender med at efterlade. Forskellen er kun at
    # de 7.960 øvrige rækker aldrig bliver skrevet — i stedet for at blive
    # skrevet, indekseret to steder, og slettet igen inden for et døgn.
    #
    # Ingen node bliver forældreløs af det: den nye post beholder selv sine 64
    # stærkeste, og en eksisterende kandidat der ikke når med, mister intet den
    # havde i forvejen. Det er kun kanter der ALDRIG kom til at findes.
    if len(pending_edges) > TEMPORAL_EDGE_MAX_PER_NODE:
        pending_edges.sort(key=lambda kant: kant[2], reverse=True)
        del pending_edges[TEMPORAL_EDGE_MAX_PER_NODE:]
    edges_created = len(pending_edges)

    # 2026-09-25: skriv alle kanter i ÉN transaktion. Den gamle vej kaldte
    # `_store_temporal_edge` pr. kant — 8.883 connect+commit+close for én post,
    # målt 27s. Det spiste cadence-budgettet og holdt Centralen gul.
    _store_temporal_edges_batch(pending_edges, now=now)

    return edges_created


def _store_temporal_edge(
    from_id: str,
    to_id: str,
    confidence: float,
    reasoning: str,
    now: datetime,
) -> None:
    """Insert or update a temporal edge with combined confidence.

    Stores a single row per pair with ``relation_type='combined'``.
    Individual signal breakdown is captured in ``reasoning`` for audit
    (structure: ``t=0.xx/s=0.xx/e=0.xx/c=True|False``).

    ## Hvorfor der findes en batch-vej (målt 25/9-2026)

    Denne funktion åbner en forbindelse og committer pr. kald. Målt: 3 ms
    pr. kant — og ``infer_temporal_edges`` kvalificerer **8.883** kanter for
    én ny post. Det er 27 sekunder i commits alene, og med
    ``_MAX_WRITES_PER_TICK = 2`` spiste ``central_brain_link`` hele
    cadence-budgettet (75s-loftet) hvert andet minut, så
    ``central_incident_retention`` aldrig nåede frem — Centralen stod gul.

    ``_store_temporal_edges_batch`` skriver samme rækker i ÉN transaktion.
    Denne enkelt-funktion bevares for kaldere der kun har én kant.
    """
    _store_temporal_edges_batch(
        [(from_id, to_id, confidence, reasoning)], now=now
    )


def _store_temporal_edges_batch(
    edges: list[tuple[str, str, float, str]],
    *,
    now: datetime,
) -> None:
    """Skriv mange kanter i én transaktion (målt 25/9-2026).

    Samme rækker som ``_store_temporal_edge`` ville skrive én ad gangen, men
    med ét ``connect()`` og ét ``commit()`` i stedet for ét pr. kant. Målt:
    8.883 kanter gik fra ~27s til under 1s. Tom liste = ingen forbindelse åbnet.
    """
    if not edges:
        return
    conn = connect_index()
    try:
        conn.executemany(
            """INSERT OR REPLACE INTO brain_temporal_edges
               (from_id, to_id, relation_type, confidence, inferred_at)
               VALUES (?, ?, 'combined', ?, ?)""",
            [
                (from_id, to_id, round(confidence, 4), _iso(now))
                for from_id, to_id, confidence, _reasoning in edges
            ],
        )
        conn.commit()
    finally:
        conn.close()


def get_temporal_neighbors(
    entry_id: str,
    min_confidence: float = 0.4,
    limit: int = 10,
) -> list[tuple[str, float]]:
    """Get tidligere inferred temporal neighbors for an entry.

    Returns a list of (neighbor_id, combined_confidence) sorted descending.
    Combined confidence = max of individual relation_type confidences for
    that neighbor pair.
    """
    conn = connect_index()
    try:
        rows = conn.execute(
            """SELECT
                   CASE WHEN from_id = ? THEN to_id ELSE from_id END AS neighbor,
                   MAX(confidence) AS combined_conf
               FROM brain_temporal_edges
               WHERE (from_id = ? OR to_id = ?)
                 AND confidence >= ?
               GROUP BY neighbor
               ORDER BY combined_conf DESC
               LIMIT ?""",
            (entry_id, entry_id, entry_id, min_confidence, limit),
        ).fetchall()
    finally:
        conn.close()
    return [(row[0], row[1]) for row in rows]


def temporal_boost_recall(
    entry_ids: list[str],
    *,
    boost_factor: float = 0.15,
    min_confidence: float = 0.5,
) -> dict[str, float]:
    """Compute temporal boost scores for a set of entry IDs.

    For each entry in ``entry_ids``, finds its temporal neighbors and returns
    a map ``{neighbor_id: boost_score}`` where:
      boost_score = boost_factor × edge_confidence

    The boost is only applied if at least one of the queried entries has
    a temporal edge to the neighbor — this prevents stale/distant relations
    from artificially inflating scores.

    Returns:
        Dict mapping neighbor_id (NOT in entry_ids) to boost score.
    """
    if not entry_ids:
        return {}

    if not entry_ids:
        return {}

    n = len(entry_ids)
    ph = ",".join("?" * n)
    # SQL with 4× placeholders + 1× confidence = 4n + 1 params
    sql = (
        f"SELECT CASE WHEN from_id IN ({ph}) THEN to_id ELSE from_id END AS neighbor, "
        f"MAX(confidence) AS best_conf "
        f"FROM brain_temporal_edges "
        f"WHERE (from_id IN ({ph}) OR to_id IN ({ph})) "
        f"AND relation_type = 'combined' AND confidence >= ? "
        f"AND CASE WHEN from_id IN ({ph}) THEN to_id ELSE from_id END NOT IN ({ph}) "
        f"GROUP BY neighbor ORDER BY best_conf DESC"
    )
    params = (*entry_ids, *entry_ids, *entry_ids, min_confidence, *entry_ids, *entry_ids)
    # 4n + 1 = 6n... no. Let's verify: ph in {ph} = n params
    # SQL has 5× {ph}, each = n → 5n params + 1 confidence = 5n + 1
    # Params: entry_ids(1) + entry_ids(2) + entry_ids(3) + conf + entry_ids(4) + entry_ids(5) = 5n + 1 ✓

    conn = connect_index()
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()

    boosts: dict[str, float] = {}
    for neighbor_id, best_conf in rows:
        boost = best_conf * boost_factor
        if boost > 0.0:
            boosts[neighbor_id] = round(boost, 4)
    return boosts


def prune_stale_edges(
    *,
    max_age_days: int = 90,
    min_confidence: float = TEMPORAL_EDGE_READ_MIN_CONFIDENCE,
) -> int:
    """Remove stale temporal edges with low confidence.

    Retains edges where confidence ≥ min_confidence (even if old — high-confidence
    relations are valuable). Removes old + low-confidence noise.

    Returns number of deleted edges.
    """
    cutoff = datetime.now(timezone.utc).isoformat()
    conn = connect_index()
    try:
        result = conn.execute(
            """DELETE FROM brain_temporal_edges
               WHERE inferred_at < date('now', ? || ' days')
                 AND confidence < ?""",
            (f"-{max_age_days}", min_confidence),
        )
        conn.commit()
        return result.rowcount
    finally:
        conn.close()


def prune_unreadable_edges() -> int:
    """Fjern kanter der beviseligt ALDRIG læses — uanset alder.

    Der er TO læsere, ikke én — denne docstring påstod det modsatte indtil
    27/9-2026, og påstanden var selve begrundelsen for et DELETE:

    * ``_compute_search_temporal_boost`` (kaldt fra ``search_brain_scored``)
      tager ``MAX(confidence)`` pr. kandidat. Den ser kun kandidatens
      STÆRKESTE kant.
    * ``temporal_boost_recall`` (kaldt fra
      ``memory_recall_engine.multi_signal_recall``, som prompt-samlingen kører
      hver tur) bruger kanterne som NABOSKAB: den returnerer poster der IKKE
      var i resultatsættet, fundet via deres kanter til dem der var. Den læser
      altså grafen, ikke bare hvert knudepunkts bedste kant.

    ``get_temporal_neighbors`` har derimod ingen kaldere.

    Begge læsere filtrerer på ``confidence >= TEMPORAL_EDGE_READ_MIN_CONFIDENCE``,
    så alt under tærsklen er dødvægt for dem begge — det er dét denne funktion
    fjerner, og alderskriteriet i ``prune_stale_edges`` er irrelevant for dem.

    Målt 2026-08-30: 639.266 af 2.812.752 kanter (22,7 %) lå under tærsklen.

    **Den fjerner IKKE kanter til arkiverede poster.** 13.968 kanter havde
    27/9-2026 mindst ét arkiveret endepunkt, og det er fristende at kalde dem
    døde. Det er de ikke: 304 af de 306 arkiverede poster har stadig en
    embedding, og ``search_brain(include_archived=True)`` — som er et argument
    på Jarvis' eget brain-search-værktøj — gør dem til kandidater. Kanterne kan
    altså læses.
    """
    conn = connect_index()
    try:
        result = conn.execute(
            "DELETE FROM brain_temporal_edges WHERE confidence < ?",
            (TEMPORAL_EDGE_READ_MIN_CONFIDENCE,),
        )
        conn.commit()
        return result.rowcount
    finally:
        conn.close()


def prune_dense_edges(*, max_per_node: int = TEMPORAL_EDGE_MAX_PER_NODE) -> int:
    """Loft pr. node: behold kun de ``max_per_node`` stærkeste kanter pr. endepunkt.

    Uden dette vokser grafen kvadratisk med antallet af entries — 6.533 noder
    havde 2,81 mio. kanter, altså 6,6 % af alle mulige par. Læseren tager
    MAX(confidence) pr. kandidat, så en tæt hale bidrager ingenting.

    ## Hvorfor reglen blev strammet (17/9-2026)

    Første udgave var konservativ: en kant blev kun slettet når den lå uden for
    top-N i BEGGE retninger. Det lyder forsigtigt, men det gør loftet til en
    tom formulering — en kant overlever jo bare fordi den er stærk nok for det
    ANDET endepunkt. Målt: 4.415 noder lå over loftet, den tætteste havde 737
    kanter, og reglen ville have fjernet 2.824 af 684.193 rækker. Tabellen
    voksede videre til 653 MB.

    Nu er loftet et loft: en kant slettes når den er uden for top-N for ét af
    endepunkterne.

    Argumentet for at det er sikkert stod forkert her indtil 27/9-2026: «læseren
    tager MAX(confidence), så top-64 er 64 gange mere end nogen læser». Det
    gælder for `_compute_search_temporal_boost`, men der er en læser mere.
    `temporal_boost_recall` bruger kanterne som naboskab og mister en svag nabo
    for hver kant der skæres. Oprydningen er stadig forsvarlig — den skærer
    altid de SVAGESTE, og den læser sorterer selv efter styrke — men den er et
    kompromis, ikke gratis.

    ## Værnet mod forældreløse noder

    Den rene regel havde en fælde målingen fandt: 3.946 af de 387.180 kanter
    var en nodes ENESTE. Slettes de, står noden uden kanter — og så finder
    `b4_catchup_infer_once` den hver time og udleder dem igen (12 sekunders
    arbejde pr. post), hvorefter næste oprydning fjerner dem igen. En rundgang
    der aldrig stopper. Derfor beholdes altid den stærkeste kant i hver ende;
    det koster 3.946 rækker af 387.180 og fjerner løkken helt.
    """
    conn = connect_index()
    try:
        result = conn.execute(
            """DELETE FROM brain_temporal_edges WHERE rowid IN (
                   SELECT rowid FROM (
                       SELECT rowid,
                              ROW_NUMBER() OVER (
                                  PARTITION BY from_id ORDER BY confidence DESC
                              ) AS rank_from,
                              ROW_NUMBER() OVER (
                                  PARTITION BY to_id ORDER BY confidence DESC
                              ) AS rank_to
                       FROM brain_temporal_edges
                   ) WHERE (rank_from > ? OR rank_to > ?)
                       AND rank_from > 1 AND rank_to > 1
               )""",
            (int(max_per_node), int(max_per_node)),
        )
        conn.commit()
        return result.rowcount
    finally:
        conn.close()


def full_rebuild(
    *,
    batch_size: int = 20,
) -> dict:
    """Genberegn alle temporale edges fra bunden.

    Truncater ``brain_temporal_edges``, kører fuld inferens på tværs af alle
    aktive entries (dem med embeddings), og returnerer statistik.

    Bruges ved schema-migration, manuel repair, eller efter import af
    eksisterende entries.

    Idempotent: kørsel to gange producerer samme edges (samme confidence).
    """
    conn = connect_index()
    try:
        conn.execute("DELETE FROM brain_temporal_edges")
        conn.commit()
    finally:
        conn.close()

    # Hent alle aktive entries med embeddings, sorteret efter created_at
    conn = connect_index()
    try:
        rows = conn.execute(
            "SELECT id FROM brain_index "
            "WHERE status = 'active' AND embedding IS NOT NULL "
            "ORDER BY created_at ASC"
        ).fetchall()
    finally:
        conn.close()

    total = len(rows)
    if total == 0:
        return {"total_entries": 0, "edges_created": 0, "errors": []}

    edges_created = 0
    errors: list[str] = []
    processed = 0

    for row in rows:
        eid = row[0]
        try:
            n = infer_temporal_edges(eid)
            edges_created += n
        except Exception as exc:
            errors.append(f"{eid}: {exc}")
        processed += 1

    _emit_jarvis_brain_event("temporal_full_rebuild", {
        "total_entries": total,
        "edges_created": edges_created,
        "errors": len(errors),
    })

    return {
        "total_entries": total,
        "edges_created": edges_created,
        "errors": errors,
    }


def _emit_jarvis_brain_event(kind: str, payload: dict[str, object] | None = None) -> None:
    """Emit a scoped event — defensive, never blocks caller.
    Cartographer scans for event_bus.publish() text.
    """
    try:
        from core.eventbus.bus import event_bus
        event_bus.publish(
            f"jarvis_brain.{kind}",
            payload or {},
        )
    except Exception:
        pass

