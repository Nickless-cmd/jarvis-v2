"""Tool description embedding cache.

Each tool gets one embedding (vector) of its name + description, computed
once via Ollama (configurable model) and persisted to sqlite. Used by
tool_router to find context-relevant tools.

Also provides `top_k_similar(query, k)` — embed the query, return the
k tool names most similar by cosine distance.
"""
from __future__ import annotations

import hashlib
import logging
import math
import os
import sqlite3
import struct
import time
from pathlib import Path

logger = logging.getLogger(__name__)

_DB_PATH = Path(
    os.getenv("JARVIS_STATE_DIR") or (Path.home() / ".jarvis-v2" / "state")
) / "tool_embeddings.sqlite"


def _tool_embed_provider() -> str:
    """Hvilken embedder værktøjs-routeren bruger. Tom → nomic via Ollama."""
    try:
        from core.runtime.secrets import read_runtime_key
        return str(read_runtime_key("tool_embed_provider") or "").strip().lower()
    except Exception as exc:
        logger.debug(
            "tool_embeddings: kunne ikke laese tool_embed_provider (%s) → ollama", exc
        )
        return ""


_OPENAI_EMBED_MODEL = "text-embedding-3-large"
_OPENAI_EMBED_URL = "https://api.openai.com/v1/embeddings"


def _embed_model_id() -> str:
    """Model-id i cache-nøglen — et modelskift skal invaliderer gamle vektorer."""
    if _tool_embed_provider() == "openai":
        return f"openai/{_OPENAI_EMBED_MODEL}"
    from core.runtime.settings import RuntimeSettings
    return f"ollama/{RuntimeSettings().tool_router_embedding_model}"


def _embed_base() -> str:
    try:
        from core.services.semantic_memory import embed_base_url
        return embed_base_url()
    except Exception:
        return "http://localhost:11434"   # samme grund som i memory_search


def _connect() -> sqlite3.Connection:
    """Egen database (tool_embeddings.sqlite) — IKKE poolen, som peger på jarvis.db.

    Rettet 12/10-2026: `with _connect() as c:` lukkede den aldrig, fordi
    `Connection.__exit__` committer men ikke kalder `close()`. Her kan poolen
    ikke bruges — den genbruger forbindelser til `jarvis.db`. `ClosingConnection`
    lukker rigtigt ved exit; det er samme wrapper db_core selv bruger i
    NOPOOL-stien.
    """
    from core.runtime.db_core import ClosingConnection

    _DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(_DB_PATH), factory=ClosingConnection)
    c.execute(
        "CREATE TABLE IF NOT EXISTS tool_embeddings ("
        "  name TEXT PRIMARY KEY, "
        "  description_hash TEXT, "
        "  embedding BLOB, "
        "  computed_at TEXT"
        ")"
    )
    return c


def _pack(vec: list[float]) -> bytes:
    return struct.pack(f"<{len(vec)}f", *vec)


def _unpack(blob: bytes) -> list[float]:
    n = len(blob) // 4
    return list(struct.unpack(f"<{n}f", blob))


def _hash_desc(desc: str) -> str:
    return hashlib.sha256(desc.encode("utf-8")).hexdigest()[:16]


#: Default-timeout paa ét embed-kald. Lang med vilje: `warmup_all` embedder
#: alle ~485 vaerktoejs-beskrivelser ved opstart, og en kold model dér maa
#: gerne tage tid. Den HOTTE sti sender sin egen, korte — se
#: `tool_router_embed_timeout_s`.
_DEFAULT_TIMEOUT_S = 15.0


def _openai_embedding(text: str, *, timeout_s: float = _DEFAULT_TIMEOUT_S) -> list[float]:
    """Ét OpenAI-embed-kald (text-embedding-3-large). Kaster ved fejl."""
    from core.runtime.secrets import read_runtime_key
    key = str(read_runtime_key("openai_api_key") or "").strip()
    if not key:
        raise RuntimeError("tool_embeddings: openai_api_key mangler")
    import requests
    r = requests.post(
        _OPENAI_EMBED_URL,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={"model": _OPENAI_EMBED_MODEL, "input": text},
        timeout=timeout_s,
    )
    r.raise_for_status()
    data = r.json().get("data") or []
    if not data:
        raise RuntimeError("tool_embeddings: tomt OpenAI-embed-svar")
    return list(data[0].get("embedding") or [])


def _compute_embedding(text: str, *, timeout_s: float = _DEFAULT_TIMEOUT_S) -> list[float]:
    """Call the configured embedding endpoint. Override in tests."""
    if _tool_embed_provider() == "openai":
        return _openai_embedding(text, timeout_s=timeout_s)
    from core.runtime.settings import RuntimeSettings
    s = RuntimeSettings()
    model = s.tool_router_embedding_model
    import requests
    # Samme embed-endpoint som resten (24/9-2026). Env-var vinder stadig, saa
    # en bevidst override virker; defaulten er ikke laengere det GPU Jarvis'
    # arbejdsmodel maetter.
    base_url = os.getenv("OLLAMA_BASE_URL") or _embed_base()
    r = requests.post(
        f"{base_url}/api/embeddings",
        json={"model": model, "prompt": text},
        timeout=timeout_s,
    )
    r.raise_for_status()
    return list(r.json().get("embedding") or [])


def get_embedding(name: str, description: str) -> list[float]:
    h = _hash_desc(f"{_embed_model_id()}:{description}")
    with _connect() as c:
        row = c.execute(
            "SELECT description_hash, embedding FROM tool_embeddings WHERE name = ?",
            (name,),
        ).fetchone()
        if row and row[0] == h:
            return _unpack(row[1])
    vec = _compute_embedding(f"{name}: {description}")
    with _connect() as c:
        c.execute(
            "INSERT OR REPLACE INTO tool_embeddings(name, description_hash, embedding, computed_at) "
            "VALUES (?, ?, ?, ?)",
            (name, h, _pack(vec), time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())),
        )
        c.commit()
    return vec


def invalidate(name: str) -> None:
    with _connect() as c:
        c.execute("DELETE FROM tool_embeddings WHERE name = ?", (name,))
        c.commit()


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def _ordered_scores(query, rows):
    """Same left-to-right binary64 products and sums as _cosine on CPython 3.11.

    A BLAS dot or pairwise reduction may move a tie or cross the router's
    threshold. Keep the final square roots and division in Python. Never
    retain a query, tool vector or score beyond this selection.
    """
    import sys

    if (sys.implementation.name != "cpython" or sys.version_info[:2] != (3, 11)
            or not query or not all(type(v) is float and math.isfinite(v) for v in query)):
        return None
    try:
        import numpy as np
    except ImportError:  # Keep the scalar path on installations without NumPy.
        return None
    q = np.asarray(query, dtype=np.float64)
    norm = math.sqrt(sum(x * x for x in query))
    out = []
    with np.errstate(over="ignore", invalid="ignore", under="ignore"):
        for name, blob in rows:
            if not isinstance(blob, bytes) or len(blob) % 4:
                return None  # Preserve the decoder's error behaviour.
            if len(blob) != 4 * len(query):
                continue
            v = np.frombuffer(blob, dtype="<f4")
            dot = float(np.add.accumulate(np.multiply(q, v, dtype=np.float64))[-1])
            square = float(np.add.accumulate(np.multiply(v, v, dtype=np.float64))[-1])
            length = math.sqrt(square)
            out.append((name, dot / (norm * length) if norm and length else 0.0))
    return out


def score_known_candidates(query: list[float], candidates: list[tuple[str, str]]):
    """Read an already complete skill catalogue once, in the caller's order.

    Any miss goes back to get_embedding, including its original full-precision
    return for the first observation of a changed description.
    """
    if not candidates or len(candidates) > 900 or not _DB_PATH.is_file():
        return None
    try:
        model = _embed_model_id()
        names = [name for name, _ in candidates]
        marks = ",".join("?" for _ in names)
        with _connect() as conn:
            rows = {name: (stamp, blob) for name, stamp, blob in conn.execute(
                f"SELECT name, description_hash, embedding FROM tool_embeddings WHERE name IN ({marks})",
                names,
            )}
        ordered = []
        for name, text in candidates:
            stamp, blob = rows.get(name, (None, None))
            if stamp != _hash_desc(f"{model}:{text}") or not blob or len(blob) != 4 * len(query):
                return None
            ordered.append((text, blob))
        if _embed_model_id() != model:
            return None
        scores = _ordered_scores(query, ordered)
        if scores is not None:
            return scores
        # Python 3.12+ has a different sum(). Use its original scalar
        # arithmetic on these already validated rows without reopening SQLite.
        return [(text, _cosine(query, _unpack(blob))) for text, blob in ordered]
    except (OSError, sqlite3.Error, TypeError, ValueError) as exc:
        logger.debug("Skill catalogue batch unavailable (%s)", type(exc).__name__)
        return None


def top_k_similar(query: str, k: int = 30, *,
                  timeout_s: float = _DEFAULT_TIMEOUT_S, prepared_query=None,
                  session_id=None, lane=None) -> list[tuple[str, float]]:
    """Return (tool_name, similarity) sorted desc by cosine similarity.

    `timeout_s` er kalderens deadline paa selve embed-kaldet. Ollama
    SERIALISERER pr. model, og `memory_search` bruger SAMME model paa SAMME
    vaert — saa en enkelt forespoergsel kan staa i koe bag en batch. Maalt
    6/10-2026: det raa embed er 28 ms naar det er alene, og 5-7 s naar det
    ikke er.
    """
    qv = (prepared_query.take(query, timeout_s, session_id, lane)
          if prepared_query is not None else None)
    if qv is None:
        qv = _compute_embedding(query, timeout_s=timeout_s)
    out: list[tuple[str, float]] = []
    with _connect() as c:
        rows = c.execute("SELECT name, embedding FROM tool_embeddings").fetchall()
    scored = _ordered_scores(qv, rows)
    if scored is not None:
        out = scored
    else:
        for name, blob in rows:
            vec = _unpack(blob)
            if len(vec) == len(qv):
                out.append((name, _cosine(qv, vec)))
    out.sort(key=lambda r: r[1], reverse=True)
    return out[:k]


def _openai_embed_batch(texts: list[str], *, timeout_s: float = 60.0) -> list[list[float]]:
    """Batch-embed til warmup: ét HTTP-kald pr. 256 beskrivelser."""
    from core.runtime.secrets import read_runtime_key
    key = str(read_runtime_key("openai_api_key") or "").strip()
    if not key:
        raise RuntimeError("tool_embeddings: openai_api_key mangler")
    import requests
    r = requests.post(
        _OPENAI_EMBED_URL,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={"model": _OPENAI_EMBED_MODEL, "input": texts},
        timeout=timeout_s,
    )
    r.raise_for_status()
    data = r.json().get("data") or []
    data.sort(key=lambda d: d.get("index", 0))
    return [list(d.get("embedding") or []) for d in data]


def warmup_all() -> int:
    """Compute embeddings for every registered tool. Returns count computed."""
    from core.tools.simple_tools import get_tool_definitions
    defs = get_tool_definitions() or []
    items: list[tuple[str, str]] = []
    for d in defs:
        fn = d.get("function") or d
        name = fn.get("name") or ""
        desc = str(fn.get("description") or "").strip()
        if name:
            items.append((name, desc))
    if not items:
        return 0
    if _tool_embed_provider() == "openai":
        return _warmup_all_openai(items)
    n = 0
    for name, desc in items:
        try:
            get_embedding(name, desc)
            n += 1
        except Exception as exc:
            logger.warning("tool_embeddings.warmup_all skipped %s: %s", name, exc)
    return n


def _warmup_all_openai(items: list[tuple[str, str]]) -> int:
    """Batch-warmup når provider=openai — 485 serielle kald ville tage minutter."""
    model_id = _embed_model_id()
    hashes = {name: _hash_desc(f"{model_id}:{desc}") for name, desc in items}
    with _connect() as c:
        have = {r[0]: r[1] for r in c.execute("SELECT name, description_hash FROM tool_embeddings")}
    missing = [(n, d) for n, d in items if have.get(n) != hashes[n]]
    if not missing:
        return 0
    n = 0
    now = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
    for i in range(0, len(missing), 256):
        chunk = missing[i:i + 256]
        try:
            vecs = _openai_embed_batch([f"{name}: {desc}" for name, desc in chunk])
        except Exception as exc:
            logger.warning("tool_embeddings.warmup_all batch fejlede: %s", exc)
            continue
        with _connect() as c:
            for (name, _desc), vec in zip(chunk, vecs):
                if not vec:
                    continue
                c.execute(
                    "INSERT OR REPLACE INTO tool_embeddings(name, description_hash, embedding, computed_at) "
                    "VALUES (?, ?, ?, ?)",
                    (name, hashes[name], _pack(vec), now),
                )
                n += 1
            c.commit()
    return n



def build_tool_embeddings_surface() -> dict:
    """Mission Control-surface: hvor mange vaerktoejer har en embedding, og hvor frisk er den?

    READ-ONLY: aabner databasen `mode=ro` og opretter den ALDRIG (`_connect`
    goer begge dele). Mangler filen, er svaret active=False — routeren falder
    da tilbage uden semantik, og det skal operatoeren kunne se.
    """
    base = {"mode": "tool-embeddings", "db_path": str(_DB_PATH)}
    if not _DB_PATH.exists():
        return {**base, "active": False, "reason": "tool_embeddings.sqlite findes ikke",
                "signals": {}, "summary": "ingen embedding-lager — semantisk vaerktoejsvalg har intet at slaa op i"}
    conn = None
    try:
        conn = sqlite3.connect(f"file:{_DB_PATH}?mode=ro", uri=True)
        count, newest, oldest = conn.execute(
            "SELECT COUNT(*), MAX(computed_at), MIN(computed_at) FROM tool_embeddings").fetchone()
        blob = conn.execute("SELECT embedding FROM tool_embeddings LIMIT 1").fetchone()
    except Exception as exc:  # surface skal melde aarsagen, ikke kaste ind i MC
        return {**base, "active": False,
                "reason": f"tool_embeddings kunne ikke laeses: {type(exc).__name__}: {exc}"[:300],
                "signals": {}, "summary": "embedding-lager ulaeseligt"}
    finally:
        if conn is not None:
            conn.close()
    dim = (len(blob[0]) // 4) if blob and blob[0] else 0
    return {
        **base, "active": int(count) > 0,
        **({} if count else {"reason": "tabellen er tom — warmup_all har ikke kørt"}),
        "signals": {"embedded_tools": int(count), "dimensions": dim,
                    "newest_computed_at": newest, "oldest_computed_at": oldest},
        "summary": f"{int(count)} vaerktoejer embeddet ({dim} dim); seneste {newest or 'aldrig'}",
    }
