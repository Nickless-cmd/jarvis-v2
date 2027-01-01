"""Vektorindeks til ``semantic_memory.search`` — en soegning er en matmul, ikke en blob-skanning.

## Hvorfor

MAALT 22/12-2026 paa CT105 efter skiftet til OpenAI ``text-embedding-3-large``: hver recall laeste og
afkodede ALLE vektorer for brugeren (110.767 raekker, 1,36 GB blobs, 3,25 s i SQL alene), byggede en
matrix af dem og scorede. 250.172 raekker a 12.288 B ligger i ``memory_embeddings``. Under en prompt-
opbygning holdt det GIL'en, og API-workeren laa paa 85 % CPU, saa nye klienter kom ikke ind.

## Hvad

* Vektorerne afkortes til ``INDEX_DIM`` (1024) og renormaliseres. OpenAI's v3-modeller er trænet saa
  det er gyldigt (``dimensions``-parameteren goer det samme). MAALT paa 40.000 rigtige vektorer og 225
  queries: score-retention 0,9997, og alle top-10-hits ligger inden for 0,01 af den aegte 10.-score.
* De holdes som EN float32-matrix i en memmappet fil (``~/.jarvis-v2/cache/semantic_index``), som
  api- og runtime-processen deler via sidecachen. float16 blev fravalgt: numpy konverterer langsomt
  (0,3 s pr. 40.000 raekker), mens float32 er en ren BLAS-matmul.
* En soegning scorer HELE matricen og maskerer bagefter (kilde-tabel, modalitet, ejer). Det er hurtigere
  end at samle en delmaengde, og filtrene er boolske arrays, ikke SQL.
* Nye og aendrede raekker lander i et lille delta-segment; en aendret raekke goer den gamle position
  doed. Slettede raekker opdages ved at antallet ikke stemmer og udloeser en genopbygning.
* Indekset bygges i en baggrundstraad. Indtil det er klar returnerer ``search`` ``None``, og kalderen
  bruger den gamle skanning — som foer.

Slaaet fra som standard: runtime-keyen ``semantic_vector_index`` skal vaere ``on``.
"""
from __future__ import annotations

import fcntl
import json
import logging
import os
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

import numpy as np

logger = logging.getLogger(__name__)

INDEX_DIM = 1024
#: Hvor ofte en soegning maa udloese et tjek for nye raekker. Tjekket koerer i baggrunden.
REFRESH_EVERY_S = 30.0
#: Over dette antal delta-raekker komprimeres indekset (genopbygning + snapshot).
DELTA_MAX = 20000
_BATCH = 4096
_OWNER_BATCH = 500
#: Kilde-tabeller hvis raekker hoerer til en bestemt bruger. Alle andre er ikke ejer-afgraensede.
PRIVATE_TABLES = ("private_brain_records", "sensory_memories")
_OWNER_SQL = {
    "private_brain_records": "SELECT record_id AS k, user_id AS o FROM private_brain_records",
    "sensory_memories": "SELECT id AS k, user_id AS o FROM sensory_memories",
}
_OWNER_BY_IDS_SQL = {
    "private_brain_records": "SELECT record_id AS k, user_id AS o FROM private_brain_records WHERE record_id IN ({ph})",
    "sensory_memories": "SELECT id AS k, user_id AS o FROM sensory_memories WHERE id IN ({ph})",
}


def enabled() -> bool:
    try:
        from core.runtime.secrets import read_runtime_key
        return str(read_runtime_key("semantic_vector_index") or "").strip().lower() in ("on", "1", "true", "yes")
    except Exception:
        logger.debug("semantic_vector_index: kunne ikke laese runtime-key — slaaet fra", exc_info=True)
        return False


def _cache_dir() -> Path:
    from core.runtime.config import CACHE_DIR
    return Path(CACHE_DIR) / "semantic_index"


def _unit(m: np.ndarray) -> np.ndarray:
    """Raekkevis enhedsvektor. Nul-vektorer forbliver nul (score 0), de bliver aldrig NaN."""
    n = np.linalg.norm(m, axis=-1, keepdims=True)
    return m / np.maximum(n, 1e-10)


@dataclass
class _Segment:
    """En blok raekker. ``n`` er antal brugte pladser; resten er reserveret kapacitet."""
    vecs: np.ndarray
    keys: list[tuple[str, str]] = field(default_factory=list)
    table: np.ndarray = field(default_factory=lambda: np.empty(0, np.int16))
    owner: np.ndarray = field(default_factory=lambda: np.empty(0, np.int32))
    modality: np.ndarray = field(default_factory=lambda: np.empty(0, np.int16))
    indexed_at: list[str] = field(default_factory=list)
    dead: np.ndarray = field(default_factory=lambda: np.empty(0, np.bool_))
    n: int = 0


class SemanticVectorIndex:
    def __init__(self, *, version: str, dim: int) -> None:
        self.version = version
        self.dim = dim
        self.tables: dict[str, int] = {}
        self.owners: dict[str, int] = {}
        self.modalities: dict[str, int] = {}
        self.base = _Segment(vecs=np.empty((0, dim), np.float32))
        self.delta = _Segment(vecs=np.empty((0, dim), np.float32))
        self.where: dict[tuple[str, str], tuple[int, int]] = {}  # key -> (segment 0|1, position)
        self.max_indexed_at = ""
        self.built_at = time.time()
        self.lock = threading.Lock()
        self.generation = 0  # Changes under lock before every published index mutation.

    # -- koder ---------------------------------------------------------------------------------
    def _code(self, vocab: dict[str, int], value: str) -> int:
        if value not in vocab:
            vocab[value] = len(vocab)
        return vocab[value]

    def live_count(self) -> int:
        return (self.base.n - int(self.base.dead[: self.base.n].sum())
                + self.delta.n - int(self.delta.dead[: self.delta.n].sum()))

    # -- soegning ------------------------------------------------------------------------------
    def search(
        self, q_vec: np.ndarray, *, source_tables: Iterable[str] | None, modalities: Iterable[str] | None,
        owner_ids: Iterable[str] | None, keep: int,
    ) -> list[tuple[float, str, str, str, str]]:
        """(score, source_table, source_id, modality, indexed_at), bedste foerst."""
        q = _unit(np.asarray(q_vec, np.float32)[None, : self.dim])[0]
        tcodes = [self.tables[t] for t in (source_tables or ()) if t in self.tables]
        if source_tables and not tcodes:
            return []
        mcodes = [self.modalities[m] for m in (modalities or ()) if m in self.modalities]
        if modalities and not mcodes:
            return []
        private_codes = [self.tables[t] for t in PRIVATE_TABLES if t in self.tables]
        ocodes = None if owner_ids is None else [self.owners[o] for o in owner_ids if o in self.owners]
        cand: list[tuple[float, int, int]] = []
        for si, seg in enumerate((self.base, self.delta)):
            n = seg.n
            if n == 0:
                continue
            if si == 0:
                from core.services.brain_search.index_rows import matrix_product
                scores = matrix_product("semantic", seg.vecs, n, q)
            else:
                scores = seg.vecs[:n] @ q
            scores = scores.astype(np.float32, copy=False)
            ok = ~seg.dead[:n]
            if tcodes:
                ok &= np.isin(seg.table[:n], tcodes)
            if mcodes:
                ok &= np.isin(seg.modality[:n], mcodes)
            if ocodes is not None and private_codes:
                privat = np.isin(seg.table[:n], private_codes)
                ok &= ~privat | np.isin(seg.owner[:n], ocodes)
            masked = np.where(ok, scores, -np.inf)
            k = min(keep, n)
            top = np.argpartition(-masked, k - 1)[:k] if k < n else np.arange(n)
            for i in top:
                if np.isfinite(masked[i]):
                    cand.append((float(masked[i]), si, int(i)))
        cand.sort(key=lambda c: -c[0])
        out = []
        for score, si, i in cand[:keep]:
            seg = self.delta if si else self.base
            t, sid = seg.keys[i]
            out.append((score, t, sid, self._modality_name(int(seg.modality[i])), seg.indexed_at[i]))
        return out

    def _modality_name(self, code: int) -> str:
        for name, c in self.modalities.items():
            if c == code:
                return name
        return ""

    # -- opdatering ----------------------------------------------------------------------------
    def apply(self, rows: list[tuple[str, str, str, str, np.ndarray, str]]) -> None:
        """Tilfoej eller erstat raekker: (tabel, id, modalitet, indexed_at, vektor, ejer)."""
        if not rows:
            return
        with self.lock:
            self.generation += 1
            seg = self.delta
            need = seg.n + len(rows)
            if need > seg.vecs.shape[0]:
                cap = max(need, int(seg.vecs.shape[0] * 2), 1024)
                self._grow(seg, cap)
            for table, sid, modality, ts, vec, owner in rows:
                key = (table, sid)
                old = self.where.get(key)
                if old is not None:
                    (self.delta if old[0] else self.base).dead[old[1]] = True
                i = seg.n
                seg.vecs[i] = vec
                seg.keys.append(key)
                seg.table[i] = self._code(self.tables, table)
                seg.owner[i] = self._code(self.owners, owner) if owner else -1
                seg.modality[i] = self._code(self.modalities, modality or "")
                seg.indexed_at.append(ts)
                seg.dead[i] = False
                seg.n += 1
                self.where[key] = (1, i)
                if ts > self.max_indexed_at:
                    self.max_indexed_at = ts

    @staticmethod
    def _grow(seg: _Segment, cap: int) -> None:
        def grown(a: np.ndarray, shape: tuple[int, ...]) -> np.ndarray:
            b = np.zeros(shape, a.dtype)
            b[: seg.n] = a[: seg.n]
            return b
        seg.vecs = grown(seg.vecs, (cap, seg.vecs.shape[1]))
        seg.table = grown(seg.table, (cap,))
        seg.owner = grown(seg.owner, (cap,))
        seg.modality = grown(seg.modality, (cap,))
        seg.dead = grown(seg.dead, (cap,))


# ---- opbygning fra databasen ----------------------------------------------------------------------

def _decode_row(blob: bytes, dim: int) -> np.ndarray | None:
    arr = np.frombuffer(blob, dtype=np.float32)
    if arr.ndim != 1 or arr.shape[0] < dim:
        return None
    return arr[:dim]


def _owner_map(conn: Any) -> dict[tuple[str, str], str]:
    out: dict[tuple[str, str], str] = {}
    for table, sql in _OWNER_SQL.items():
        try:
            for k, o in conn.execute(sql):
                out[(table, str(k))] = str(o or "")
        except sqlite3.OperationalError:
            logger.debug("semantic_vector_index: %s findes ikke — ingen ejere derfra", table)
    return out


def build(version: str, *, dim: int | None = None, directory: Path | None = None) -> SemanticVectorIndex:
    """Fuld opbygning fra ``memory_embeddings``. Skriver en snapshot hvis ``directory`` er sat."""
    from core.runtime.db import connect

    dim = dim or INDEX_DIM
    t0 = time.time()
    with connect() as conn:
        owners = _owner_map(conn)
        total = conn.execute(
            "SELECT COUNT(*) FROM memory_embeddings WHERE model_version = ? AND length(embedding) >= ?",
            (version, dim * 4),
        ).fetchone()[0]
        idx = SemanticVectorIndex(version=version, dim=dim)
        seg = idx.base
        mm_path = None
        if directory is not None and total:
            _private_dir(directory)
            mm_path = directory / f"vectors.{os.getpid()}.tmp.npy"
            seg.vecs = np.lib.format.open_memmap(mm_path, mode="w+", dtype=np.float32, shape=(total, dim))
        else:
            seg.vecs = np.zeros((max(total, 1), dim), np.float32)
        seg.table = np.zeros(total, np.int16)
        seg.owner = np.full(total, -1, np.int32)
        seg.modality = np.zeros(total, np.int16)
        seg.dead = np.zeros(total, np.bool_)
        skipped = 0
        done = False
        # Fuld opbygning læser alle blobs i hidtidig rækkeorden, også ved pointlighed.
        cur = conn.execute(
            "SELECT source_table, source_id, modality, indexed_at, embedding FROM memory_embeddings NOT INDEXED "
            "WHERE model_version = ? AND length(embedding) >= ?", (version, dim * 4),
        )
        while not done:
            batch = cur.fetchmany(_BATCH)
            if not batch:
                break
            for r in batch:
                if seg.n >= total:
                    done = True  # raekker kom til under opbygningen: delta-opdateringen tager dem
                    break
                v = _decode_row(r["embedding"], dim)
                if v is None:
                    skipped += 1
                    continue
                i = seg.n
                seg.vecs[i] = _unit(v[None])[0]
                key = (str(r["source_table"]), str(r["source_id"]))
                seg.keys.append(key)
                seg.table[i] = idx._code(idx.tables, key[0])
                o = owners.get(key, "") if key[0] in PRIVATE_TABLES else ""
                seg.owner[i] = idx._code(idx.owners, o) if o else -1
                seg.modality[i] = idx._code(idx.modalities, str(r["modality"] or ""))
                ts = str(r["indexed_at"] or "")
                seg.indexed_at.append(ts)
                idx.where[key] = (0, i)
                if ts > idx.max_indexed_at:
                    idx.max_indexed_at = ts
                seg.n += 1
    # Pladser der blev sprunget over (forkert dimension) skal ikke tælle med i matricen.
    seg.table, seg.owner, seg.modality, seg.dead = (a[: seg.n] for a in (seg.table, seg.owner, seg.modality, seg.dead))
    if mm_path is not None:
        seg.vecs.flush()
        if seg.n < total:  # kort snapshot-filen til de brugte raekker (via en ny fil: den gamle er mappet)
            cut = directory / f"vectors.{os.getpid()}.cut.npy"
            np.save(cut, np.array(seg.vecs[: seg.n]))
            del seg.vecs
            os.replace(cut, mm_path)
        seg.vecs = np.load(mm_path, mmap_mode="r")
        _write_snapshot(idx, directory, mm_path)
    else:
        seg.vecs = seg.vecs[: seg.n]
    logger.info("semantic_vector_index: bygget %d raekker (dim %d, %d sprunget over) paa %.1f s",
                seg.n, dim, skipped, time.time() - t0)
    return idx


def _private_dir(directory: Path) -> None:
    """Snapshotten er afledt af private erindringer (vektorer + noegler + ejer-id'er): kun ejeren af processen."""
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(directory, 0o700)


def _write_snapshot(idx: SemanticVectorIndex, directory: Path, mm_path: Path) -> None:
    seg = idx.base
    meta = {
        "version": idx.version, "dim": idx.dim, "n": seg.n, "max_indexed_at": idx.max_indexed_at,
        "tables": idx.tables, "owners": idx.owners, "modalities": idx.modalities,
        "keys": seg.keys, "indexed_at": seg.indexed_at,
        "table": seg.table.tolist(), "owner": seg.owner.tolist(), "modality": seg.modality.tolist(),
    }
    tmp_meta = directory / f"meta.{os.getpid()}.tmp.json"
    tmp_meta.write_text(json.dumps(meta), encoding="utf-8")
    os.chmod(mm_path, 0o600)
    os.chmod(tmp_meta, 0o600)
    # Vektorerne foerst, saa en laeser der ser ny meta altid finder dens matrix.
    os.replace(mm_path, directory / "vectors.npy")
    os.replace(tmp_meta, directory / "meta.json")


def load_snapshot(version: str, *, dim: int | None = None, directory: Path) -> SemanticVectorIndex | None:
    dim = dim or INDEX_DIM
    meta_p, vec_p = directory / "meta.json", directory / "vectors.npy"
    if not (meta_p.is_file() and vec_p.is_file()):
        return None
    try:
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        if meta.get("version") != version or int(meta.get("dim", 0)) != dim:
            return None
        vecs = np.load(vec_p, mmap_mode="r")
        n = int(meta["n"])
        if vecs.shape != (n, dim):
            return None
        idx = SemanticVectorIndex(version=version, dim=dim)
        idx.tables, idx.owners, idx.modalities = meta["tables"], meta["owners"], meta["modalities"]
        seg = idx.base
        seg.vecs = vecs
        seg.keys = [(str(a), str(b)) for a, b in meta["keys"]]
        seg.indexed_at = [str(x) for x in meta["indexed_at"]]
        seg.table = np.asarray(meta["table"], np.int16)
        seg.owner = np.asarray(meta["owner"], np.int32)
        seg.modality = np.asarray(meta["modality"], np.int16)
        seg.dead = np.zeros(n, np.bool_)
        seg.n = n
        idx.where = {k: (0, i) for i, k in enumerate(seg.keys)}
        idx.max_indexed_at = str(meta["max_indexed_at"])
        return idx
    except Exception:
        logger.warning("semantic_vector_index: snapshot ulaeseligt — bygger forfra", exc_info=True)
        return None


#: Afviger indekset fra databasen med mere end denne andel af rækkerne, er afstemning ikke den rigtige vej.
RECONCILE_REBUILD_FRACTION = 0.20


def _fresh_rows(conn: sqlite3.Connection, idx: SemanticVectorIndex, rows: list) -> list[tuple]:
    """Rækker fra databasen -> (tabel, id, modalitet, indexed_at, enhedsvektor, ejer). Kendte uændrede springes over."""
    fresh: list[tuple] = []
    for r in rows:
        key = (str(r["source_table"]), str(r["source_id"]))
        ts = str(r["indexed_at"] or "")
        old = idx.where.get(key)
        if old is not None:
            seg = idx.delta if old[0] else idx.base
            if seg.indexed_at[old[1]] == ts and not seg.dead[old[1]]:
                continue  # allerede i indekset
        v = _decode_row(r["embedding"], idx.dim)
        if v is None:
            continue
        fresh.append((key[0], key[1], str(r["modality"] or ""), ts, _unit(v[None])[0], ""))
    # Ejere hentes for de nye private raekker i smaa portioner.
    by_table: dict[str, list[int]] = {}
    for i, row in enumerate(fresh):
        if row[0] in PRIVATE_TABLES:
            by_table.setdefault(row[0], []).append(i)
    for table, positions in by_table.items():
        for s0 in range(0, len(positions), _OWNER_BATCH):
            chunk = positions[s0 : s0 + _OWNER_BATCH]
            ids = [fresh[i][1] for i in chunk]
            try:
                found = {
                    str(k): str(o or "") for k, o in conn.execute(
                        _OWNER_BY_IDS_SQL[table].format(ph=",".join("?" for _ in ids)), ids)
                }
            except sqlite3.OperationalError:  # kilde-tabellen findes ikke: ingen ejere, saa ingen privat adgang
                found = {}
            for i in chunk:
                t, sid, mod, ts, vec, _ = fresh[i]
                fresh[i] = (t, sid, mod, ts, vec, found.get(sid, ""))
    return fresh


def _reconcile(conn: sqlite3.Connection, idx: SemanticVectorIndex) -> dict[str, int]:
    """Afstem indekset med databasen NØGLE FOR NØGLE: markér slettede døde, hent manglende.

    MAALT 22/12-2026 paa CT105: det foerste udkast sammenlignede kun ANTAL og byggede forfra naar de ikke stemte. Men
    Jarvis indekserer hele tiden nye rækker, og en række der kommer ind mellem de to forespørgsler gav «forkert
    antal» — to genopbygninger paa en time (20-42 s CPU i API-processen, og soegningen faldt tilbage til skanningen
    imens). Afstemning er præcis, tager under et sekund, og serverer hele tiden det eksisterende indeks."""
    db_keys = {
        (str(a), str(b)) for a, b in conn.execute(
            "SELECT source_table, source_id FROM memory_embeddings NOT INDEXED "
            "WHERE model_version = ? AND length(embedding) >= ?",
            (idx.version, idx.dim * 4))
    }
    live = {k for k, (si, i) in idx.where.items() if not (idx.delta if si else idx.base).dead[i]}
    borte, mangler = live - db_keys, db_keys - live
    with idx.lock:
        if borte:
            idx.generation += 1
        for k in borte:
            si, i = idx.where.pop(k)
            (idx.delta if si else idx.base).dead[i] = True
    by_table: dict[str, list[str]] = {}
    for t, sid in mangler:
        by_table.setdefault(t, []).append(sid)
    for t, ids in by_table.items():
        for s0 in range(0, len(ids), 300):
            chunk = ids[s0 : s0 + 300]
            rows = conn.execute(
                "SELECT source_table, source_id, modality, indexed_at, embedding FROM memory_embeddings "
                f"WHERE model_version = ? AND source_table = ? AND source_id IN ({','.join('?' for _ in chunk)})",
                (idx.version, t, *chunk)).fetchall()
            idx.apply(_fresh_rows(conn, idx, rows))
    return {"borte": len(borte), "manglede": len(mangler), "afvigelse": len(borte) + len(mangler)}


def refresh(idx: SemanticVectorIndex) -> bool:
    """Hent nye/aendrede raekker og afstem. Returnerer True KUN hvis indekset skal bygges forfra (stor afvigelse,
    eller deltaet er vokset forbi loftet) — ellers er det rettet paa stedet."""
    from core.runtime.db import connect

    with connect() as conn:
        # Find ændrede id'er i tidsindekset. Læs derefter i samme rækkefølge
        # som den gamle tabelskanning uden at sortere vektorerne i en temp-tabel.
        rows = conn.execute(
            "SELECT source_table, source_id, modality, indexed_at, embedding FROM memory_embeddings "
            "WHERE rowid IN (SELECT rowid FROM memory_embeddings WHERE model_version = ? AND indexed_at >= ?) "
            "ORDER BY rowid", (idx.version, idx.max_indexed_at),
        ).fetchall()
        idx.apply(_fresh_rows(conn, idx, rows))
        db_count = conn.execute(
            "SELECT COUNT(*) FROM memory_embeddings WHERE model_version = ? AND length(embedding) >= ?",
            (idx.version, idx.dim * 4),
        ).fetchone()[0]
        stor_afvigelse = False
        if db_count != idx.live_count():
            stats = _reconcile(conn, idx)
            if stats["afvigelse"]:
                logger.info("semantic_vector_index: afstemt %s", stats)
            stor_afvigelse = stats["afvigelse"] > RECONCILE_REBUILD_FRACTION * max(idx.live_count(), 1)
    idx.built_at = time.time()
    return stor_afvigelse or idx.delta.n > DELTA_MAX


# ---- proces-tilstand ------------------------------------------------------------------------------

_state_lock = threading.Lock()
_current: SemanticVectorIndex | None = None
_building = False
_last_refresh = 0.0
_refreshing = False
_last_rebuild = 0.0
#: Mindst saa lang mellem to genopbygninger, saa et tal der ikke kan stemme ikke giver en stoerm.
REBUILD_MIN_GAP_S = 300.0


def _background_build(version: str, *, fresh: bool = False) -> None:
    """Byg (eller indlaes) indekset og SKIFT det ind. ``fresh`` springer snapshotten over: den er ikke laengere rigtig.

    ``_current`` roeres ikke foer det nye indeks er faerdigt — et indeks der skal fornyes serveres hele vejen, saa
    soegningen aldrig falder tilbage til den langsomme skanning mens vi bygger."""
    global _current, _building
    directory = _cache_dir()
    try:
        _private_dir(directory)
        with open(directory / ".lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)  # den anden proces venter og indlaeser saa snapshotten
            idx = None if fresh else load_snapshot(version, directory=directory)
            if idx is None:
                idx = build(version, directory=directory)
            else:
                logger.info("semantic_vector_index: snapshot indlaest (%d raekker)", idx.base.n)
        with _state_lock:
            _current = idx
    except Exception:
        logger.warning("semantic_vector_index: opbygning fejlede — soegning bruger skanning", exc_info=True)
    finally:
        with _state_lock:
            _building = False


def _background_refresh(idx: SemanticVectorIndex) -> None:
    from core.runtime.db_core import closing_thread_target

    global _refreshing, _building, _last_rebuild
    try:
        if refresh(idx) and time.time() - _last_rebuild > REBUILD_MIN_GAP_S:
            with _state_lock:
                start = not _building
                _building = True
            if start:
                _last_rebuild = time.time()
                logger.info("semantic_vector_index: stor afvigelse / delta fuldt — bygger nyt indeks i baggrunden")
                threading.Thread(target=closing_thread_target(_background_build),
                                 args=(idx.version,), kwargs={"fresh": True},
                                 name="semantic-index-rebuild", daemon=True).start()
    except Exception:
        logger.warning("semantic_vector_index: opdatering fejlede", exc_info=True)
    finally:
        with _state_lock:
            _refreshing = False


def get(version: str) -> SemanticVectorIndex | None:
    """Det klare indeks, eller ``None`` mens det bygges (kalderen bruger saa skanningen)."""
    from core.runtime.db_core import closing_thread_target

    global _building, _refreshing, _last_refresh
    with _state_lock:
        idx = _current
        if idx is not None and idx.version != version:
            idx = None
        if idx is None:
            if not _building:
                _building = True
                threading.Thread(target=closing_thread_target(_background_build), args=(version,),
                                 name="semantic-index-build", daemon=True).start()
            return None
        if not _refreshing and time.time() - _last_refresh > REFRESH_EVERY_S:
            _refreshing = True
            _last_refresh = time.time()
            threading.Thread(target=closing_thread_target(_background_refresh), args=(idx,),
                             name="semantic-index-refresh", daemon=True).start()
        return idx


def reset_for_tests() -> None:
    global _current, _building, _last_refresh, _refreshing, _last_rebuild
    with _state_lock:
        _current, _building, _last_refresh, _refreshing, _last_rebuild = None, False, 0.0, False, 0.0
