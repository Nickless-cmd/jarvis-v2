"""Embedding-matricen for `jarvis_brain`, holdt i hukommelsen mellem søgninger.

## Hvorfor den findes

Målt 27/9-2026 på CT105 med 13.541 aktive poster. `search_brain_scored` tog
170 ms median, og den store post var ikke SQL'en — det var python-løkken der
regnede cosinus én række ad gangen:

    SELECT med blob-kolonnen         40,9 ms
    SELECT uden blob-kolonnen        33,8 ms
    cosinus: per-række python-løkke  56,9 ms
    cosinus: vektoriseret matmul      2,6 ms
    salience-løkke (python)          19,1 ms

To ting følger af det. Løkken skal være ÉN matmul — 54 ms. Og for at kunne
lave den matmul skal vektorerne allerede ligge som en matrix; bygger man den
pr. søgning koster `frombuffer`+`stack` 22-28 ms, altså næsten hele gevinsten.
Derfor cachen.

## Hvorfor den er sikker at cache

Nøglen er (id, indexed_at). Når en post bruges, opdaterer bump_salience
også indexed_at. Enhver ny nøgle får stadig en ny række med de aktuelle
bytes. Vi bevarer dermed også den præcise matrixform og flydende afrunding.
En ny databasefil eller dimension nulstiller hele matricen, også hvis
alle nøgler findes i forvejen.
"""

from __future__ import annotations

import logging
import threading
from typing import Sequence

import numpy as np

from core.services.brain_search import recall_timing

logger = logging.getLogger(__name__)

#: Nøgle -> række i `_M`. Nøglen er `(id, indexed_at)`; se modulets docstring.
_RAEKKE: dict[tuple[str, str], int] = {}

#: Kun den upublicerede hale må skrives, og kun under låsen. Eksisterende
#: læsere beholder deres uforanderlige udsnit med nøjagtig samme dimensioner.
_STORAGE: tuple[np.ndarray, np.ndarray] | None = None
_M: np.ndarray | None = None
_NORMER: np.ndarray | None = None

#: Cachen hører til ÉN database. Skifter stien (tests med et midlertidigt
#: JARVIS_HOME, eller en nulstillet fil), smides alt væk. Uden det ville
#: modul-niveau-tilstanden lække mellem tests med genbrugte id'er.
_DB: str | None = None
_DB_ID: tuple | None = None

_LAAS = threading.Lock()

#: Over dette antal rækker bygges cachen forfra i stedet for at vokse videre.
#: 100.000 poster à 768 float32 er ~300 MB. Indekset har 13.541 i dag, så
#: loftet rammes ikke — men cachen lever i en dæmon der kører i ugevis, og en
#: dict uden loft i sådan en er en lækage der venter.
_MAKS_RAEKKER = 100_000

#: Mangler flere end dette, hentes ALT i én forespørgsel. Grænsen findes for at
#: undgå en `IN (...)` med 13.000 pladsholdere ved koldstart — præcis den fælde
#: temporal-boosten sad i (`IN (...)` med 27.068 parametre, 426 ms pr. søgning).
_FULD_HENTNING_GRAENSE = 500

# A background read must never hold the live lookup lock while scanning blobs.
# Only the API process uses this one-shot handoff, before its first cold fill.
_PENDING = None
_GENERATION = 0
_PREPARING = threading.Lock()
_MAX_WARM_BYTES = 384 * 1024**2


def _identity(path):
    stat = path.stat()
    return path, stat.st_dev, stat.st_ino


def _stamp(conn, path):
    row = conn.execute("PRAGMA main.data_version").fetchone()
    if not row or type(row[0]) is not int:
        raise ValueError("unavailable index version")
    return _identity(path), row[0]


def _allocate(count, dim, *, preparing=False):
    """Allow up to 1024 appends without copying the published prefix."""
    extra = min(1024, max(0, _MAKS_RAEKKER - count), (16 * 1024**2) // (4 * max(1, dim)))
    if preparing:
        extra = min(extra, max(0, _MAX_WARM_BYTES // (4 * dim) - count))
    return np.empty((count + extra, dim), np.float32), np.empty(count + extra, np.float32)


def _publish(storage, count):
    """Expose exactly the old row count, order and layout, never spare capacity."""
    global _M, _NORMER, _STORAGE
    matrix, norms = storage
    data = np.frombuffer(memoryview(matrix[:count]).toreadonly(), dtype=np.float32)
    values = np.frombuffer(memoryview(norms[:count]).toreadonly(), dtype=np.float32)
    _M, _NORMER, _STORAGE = data.reshape(count, matrix.shape[1]), values, storage


def _read_base(conn, generation):
    """Build the same row order as the cold full scan, in bounded chunks."""
    count, dim, largest = conn.execute(
        "SELECT count(*), min(embedding_dim), max(embedding_dim) FROM brain_index "
        "WHERE embedding IS NOT NULL"
    ).fetchone()
    if (not _FULD_HENTNING_GRAENSE < count <= _MAKS_RAEKKER or type(dim) is not int
            or not 0 < dim == largest or count * dim * 4 > _MAX_WARM_BYTES):
        return None
    matrix, norms = _allocate(count, dim, preparing=True)
    positions = {}
    cursor = conn.execute("SELECT id, indexed_at, embedding, embedding_dim FROM brain_index "
                          "WHERE embedding IS NOT NULL")
    while chunk := cursor.fetchmany(256):
        if generation != _GENERATION or _M is not None or _LAAS.locked():
            return None
        start = len(positions)
        if start + len(chunk) > count:
            return None
        for i, (eid, stamp, blob, size) in enumerate(chunk, start):
            if size != dim or len(blob) != dim * 4 or (eid, stamp) in positions:
                return None
            positions[eid, stamp] = i
            matrix[i] = np.frombuffer(blob, dtype=np.float32)
        norms[start:len(positions)] = np.linalg.norm(matrix[start:len(positions)], axis=1)
    if len(positions) == count:
        return positions, matrix, norms
    return None


def prepare_base() -> bool:
    """Stage only numeric index data. Never load a model, prompt, or conversation."""
    global _PENDING
    import sqlite3
    from core.services import central_injection_registry as central, jarvis_brain

    if not _PREPARING.acquire(False):
        return False
    conn = None
    try:
        if _M is not None or _PENDING is not None:
            return False
        generation = _GENERATION
        binding = central._owner_binding(reader=False)
        if not binding:
            return False
        path = jarvis_brain.index_db_path().resolve(strict=True)
        identity = _identity(path)
        conn = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0, check_same_thread=False)
        before = _stamp(conn, path)
        if identity != before[0]:
            return False
        base = _read_base(conn, generation)
        if (base is None or before != _stamp(conn, path)
                or binding != central._owner_binding(reader=False)):
            return False
        with _LAAS:
            if _M is not None or generation != _GENERATION:
                return False
            _PENDING = conn, before, binding, base
            conn = None
            return True
    finally:
        _PREPARING.release()
        if conn is not None:
            conn.close()


def _take_prepared(dim, binding):
    """Adopt once under _LAAS, or fall back to the original database lookup."""
    global _PENDING, _M, _NORMER, _RAEKKE
    conn, before, owner, (positions, matrix, norms) = _PENDING
    _PENDING = None
    try:
        from pathlib import Path
        if (binding == owner and matrix.shape[1] == dim and _M is None
                and before == _stamp(conn, Path(_DB).resolve(strict=True))):
            _publish((matrix, norms), len(positions))
            _RAEKKE = positions
    except Exception as exc:
        logger.debug("Prepared brain index unavailable (%s)", type(exc).__name__)
    finally:
        conn.close()


def ryd() -> None:
    """Smid alt væk. Bruges af tests og af en eksplicit genopbygning."""
    global _M, _NORMER, _STORAGE, _DB, _DB_ID, _GENERATION, _PENDING
    with _LAAS:
        _GENERATION += 1
        if _PENDING is not None:
            _PENDING[0].close()
            _PENDING = None
        _RAEKKE.clear()
        _M = None
        _NORMER = None
        _STORAGE = None
        _DB = _DB_ID = None


def status() -> dict[str, object]:
    """Hvad ligger der lige nu. Til diagnostik — ikke en del af søgevejen."""
    with _LAAS:
        return {
            "raekker": len(_M) if _M is not None else 0,
            "dim": int(_M.shape[1]) if _M is not None and _M.size else 0,
            "bytes": int(_M.nbytes) if _M is not None else 0,
            "db": _DB,
        }


@recall_timing.measured("vectors")
def cosinus(
    noegler: Sequence[tuple[str, str]],
    qv: np.ndarray,
) -> np.ndarray:
    """Cosinus mellem `qv` og hver nøgle, i samme rækkefølge som `noegler`.

    `noegler` er `(id, indexed_at)` for de poster kalderen har tilbage efter
    sine billige filtre. Vektorer der ikke allerede er cachet, hentes i ÉN
    forespørgsel.

    En nøgle der ikke kan hentes — rækken blev slettet mellem kalderens SELECT
    og nu — får cosinus 0,0. Det er samme udfald som en tom vektor gav før, og
    det er at foretrække frem for at vælte en søgning på et kapløb.
    """
    n = len(noegler)
    if n == 0:
        return np.zeros(0, dtype=np.float32)

    dim = int(qv.shape[0])
    binding = None
    if _PENDING is not None and _FULD_HENTNING_GRAENSE < len(noegler) <= _MAKS_RAEKKER:
        try:
            from core.services import assembly_prewarm, central_injection_registry as central
            if assembly_prewarm.brain_index_prewarm_enabled():
                binding = central._owner_binding(reader=True)
        except Exception as exc:
            logger.debug("Index prewarm fallback (%s)", type(exc).__name__)
    with _LAAS:
        _nulstil_hvis_anden_db(dim)
        if _PENDING is not None:
            _take_prepared(dim, binding)
        mangler = [nk for nk in noegler if nk not in _RAEKKE]
        if mangler:
            _hent_ind(mangler, dim)
        M, normer = _M, _NORMER
        # -1 markerer "kunne ikke hentes"; se docstring.
        idx = np.fromiter(
            (_RAEKKE.get(nk, -1) for nk in noegler), dtype=np.int64, count=n
        )

    if M is None or M.size == 0:
        return np.zeros(n, dtype=np.float32)

    qn = float(np.linalg.norm(qv)) or 1e-9
    # Regn mod HELE matricen og hent resultatet bagefter. Alternativet — at
    # samle en delmatrix med `M[idx]` først — kopierer 42 MB pr. søgning for at
    # spare en matmul der tager 2,6 ms.
    naevner = normer * qn
    naevner = np.where(naevner == 0.0, 1e-9, naevner)
    from core.services.brain_search.index_rows import matrix_product
    alle = matrix_product("brain", M, len(M), qv) / naevner

    ud = np.where(idx >= 0, alle[np.clip(idx, 0, len(alle) - 1)], 0.0)
    return ud.astype(np.float32, copy=False)


def _nulstil_hvis_anden_db(dim: int) -> None:
    """Kontrollér også ved fuldt nøglehit. Kaldes under _LAAS."""
    global _M, _NORMER, _STORAGE, _DB, _DB_ID
    from core.services.jarvis_brain import index_db_path

    path = index_db_path()
    try:
        identity = _identity(path.resolve(strict=True))
    except OSError:
        identity = None  # Ny eller utilgængelig fil må aldrig arve en matrix.
    if (identity is None or identity != _DB_ID or str(path) != _DB
            or (_M is not None and _M.shape[1] != dim)):
        _RAEKKE.clear()
        _M = None
        _NORMER = None
        _STORAGE = None
    _DB, _DB_ID = str(path), identity


def _hent_ind(mangler: list[tuple[str, str]], dim: int) -> None:
    """Hent de manglende vektorer og udvid matricen. Kaldes under `_LAAS`."""
    global _M, _NORMER, _STORAGE

    if len(_RAEKKE) + len(mangler) > _MAKS_RAEKKER:
        logger.info(
            "brain_vector_cache: %s + %s rækker over loftet %s — bygger forfra",
            len(_RAEKKE), len(mangler), _MAKS_RAEKKER,
        )
        _RAEKKE.clear()
        _M = None
        _NORMER = None
        _STORAGE = None

    from core.services.jarvis_brain import connect_index

    conn = connect_index()
    try:
        if len(mangler) > _FULD_HENTNING_GRAENSE:
            raekker = conn.execute(
                "SELECT id, indexed_at, embedding, embedding_dim FROM brain_index "
                "WHERE embedding IS NOT NULL"
            ).fetchall()
        else:
            ider = sorted({eid for eid, _ in mangler})
            ph = ",".join("?" * len(ider))
            raekker = conn.execute(
                "SELECT id, indexed_at, embedding, embedding_dim FROM brain_index "
                f"WHERE id IN ({ph}) AND embedding IS NOT NULL",
                ider,
            ).fetchall()
    finally:
        conn.close()

    # ALT det der kom med i forespørgslen beholdes — også rækker kalderen ikke
    # spurgte om. Ved en fuld hentning er blob'en allerede læst; at smide den
    # væk ville betyde en ny fuld hentning næste gang nogen søger med et andet
    # `kind`-filter.
    nye_noegler: list[tuple[str, str]] = []
    nye_vektorer: list[np.ndarray] = []
    for eid, indexed_at, blob, emb_dim in raekker:
        nk = (eid, indexed_at)
        if nk in _RAEKKE:
            continue
        if blob is None or emb_dim is None or int(emb_dim) != dim:
            # Afvigende dimension er ikke noget cachen kan regne med i samme
            # matrix. Den udelades, og kalderen får cosinus 0,0 for posten —
            # frem for en ValueError midt i en søgning.
            continue
        nye_noegler.append(nk)
        nye_vektorer.append(
            np.frombuffer(blob, dtype=np.float32).reshape(int(emb_dim))
        )

    if not nye_noegler:
        return

    start = len(_M) if _M is not None else 0
    end = start + len(nye_vektorer)
    storage = _STORAGE
    if storage is None or end > len(storage[0]):
        storage = _allocate(end, dim)
        if start:
            storage[0][:start] = _M
            storage[1][:start] = _NORMER
    # Stack straight into unpublished space, avoiding a second cold-start matrix.
    ny = np.stack(nye_vektorer, out=storage[0][start:end])
    storage[1][start:end] = np.linalg.norm(ny, axis=1)
    _publish(storage, end)
    for i, nk in enumerate(nye_noegler):
        _RAEKKE[nk] = start + i
