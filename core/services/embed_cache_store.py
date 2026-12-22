"""Vedvarende cache for OpenAI-embeddings af SOEGETEKSTER — delt mellem api og runtime, overlever genstart.

L1 er en dict i hver proces (``brain_embeddings._BRAIN_EMBED_CACHE``). L2 er denne SQLite-fil, saa api og runtime
ikke embedder den samme tekst hver for sig, og saa en genstart ikke koster en kold start af alle soegninger.

* noegle = sha256(model + tekst): selve teksten gemmes ALDRIG, kun hashen og vektoren
* vektoren gemmes som float16 (6 KB mod 12 KB); en soegevektor taaler tabet, og tabet er langt under
  forskellen mellem to naerliggende hits
* loft paa ``MAX_ROWS``; de aeldst brugte slettes (10 % ad gangen)
* enhver SQLite-fejl er et cache-miss, aldrig en fejl: en cache maa ikke kunne vaelte en soegning
* kun naar runtime-keyen ``embed_cache_persist`` er ``on`` (default slaaet fra)
"""
from __future__ import annotations

import hashlib
import logging
import os
import sqlite3
import threading
import time
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)

MAX_ROWS = 20_000
#: Opdater ``used_at`` paa et hit hoejst saa ofte, saa hits ikke bliver til skrivetrafik mellem processerne.
_TOUCH_AFTER_S = 24 * 3600
_PRUNE_EVERY_PUTS = 200

_local = threading.local()
_puts = 0
_puts_lock = threading.Lock()


def enabled() -> bool:
    try:
        from core.runtime.secrets import read_runtime_key
        return str(read_runtime_key("embed_cache_persist") or "").strip().lower() in ("on", "1", "true", "yes")
    except Exception:  # ingen runtime.json/nøgle: slaaet fra
        logger.debug("embed_cache_store: kunne ikke laese embed_cache_persist", exc_info=True)
        return False


def _path() -> Path:
    from core.runtime.config import CACHE_DIR
    return Path(CACHE_DIR) / "embed_cache.db"


def _conn() -> sqlite3.Connection:
    path = _path()
    cur = getattr(_local, "conn", None)
    if cur is not None and cur[0] == str(path):
        return cur[1]
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=0.25)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS embed_cache (key TEXT PRIMARY KEY, model TEXT NOT NULL, dim INTEGER NOT NULL, "
        "vec BLOB NOT NULL, used_at REAL NOT NULL)"
    )
    conn.commit()
    # Soegevektorer af private tekster: kun processens ejer (inkl. WAL/SHM, som SQLite opretter med hoved-filens rettigheder).
    for suffix in ("", "-wal", "-shm"):
        try:
            os.chmod(f"{path}{suffix}", 0o600)
        except FileNotFoundError:  # WAL/SHM findes foerst naar der er skrevet
            pass
    _local.conn = (str(path), conn)
    return conn


def _key(model: str, text: str) -> str:
    return hashlib.sha256(f"{model}\0{text}".encode("utf-8", "replace")).hexdigest()


def get_many(model: str, texts: list[str]) -> dict[str, np.ndarray]:
    """Fundne vektorer (float32) for de af ``texts`` der er cachet."""
    if not texts:
        return {}
    try:
        conn = _conn()
        keys = {_key(model, t): t for t in texts}
        out: dict[str, np.ndarray] = {}
        stale: list[str] = []
        now = time.time()
        marks = ",".join("?" for _ in keys)
        for k, dim, blob, used in conn.execute(
            f"SELECT key, dim, vec, used_at FROM embed_cache WHERE key IN ({marks}) AND model = ?",
            [*keys, model],
        ):
            v = np.frombuffer(blob, dtype=np.float16)
            if v.shape[0] != dim:
                continue  # beskadiget raekke: behandles som et miss
            out[keys[k]] = v.astype(np.float32)
            if now - used > _TOUCH_AFTER_S:
                stale.append(k)
        if stale:
            conn.executemany("UPDATE embed_cache SET used_at=? WHERE key=?", [(now, k) for k in stale])
            conn.commit()
        return out
    except Exception as exc:
        logger.warning("embed_cache_store: opslag fejlede (%s) — behandles som miss", exc)
        return {}


def put_many(model: str, items: dict[str, np.ndarray]) -> None:
    """Gem ægte (ikke-nul) vektorer. Nul-vektorer — et fejlet kald — gemmes aldrig."""
    global _puts
    rows = [
        (_key(model, t), model, int(v.shape[0]), np.asarray(v, np.float16).tobytes(), time.time())
        for t, v in items.items() if v.any()
    ]
    if not rows:
        return
    try:
        conn = _conn()
        conn.executemany(
            "INSERT OR REPLACE INTO embed_cache (key, model, dim, vec, used_at) VALUES (?,?,?,?,?)", rows)
        conn.commit()
        with _puts_lock:
            _puts += len(rows)
            due = _puts >= _PRUNE_EVERY_PUTS
            if due:
                _puts = 0
        if due:
            prune(conn)
    except Exception as exc:
        logger.warning("embed_cache_store: skrivning fejlede (%s) — soegningen er upaavirket", exc)


def prune(conn: sqlite3.Connection | None = None, max_rows: int = MAX_ROWS) -> int:
    """Slet de aeldst brugte raekker hvis tabellen er over loftet. Returnerer antal slettede."""
    conn = conn or _conn()
    (n,) = conn.execute("SELECT COUNT(*) FROM embed_cache").fetchone()
    if n <= max_rows:
        return 0
    drop = n - max_rows + max_rows // 10
    conn.execute(
        "DELETE FROM embed_cache WHERE key IN (SELECT key FROM embed_cache ORDER BY used_at LIMIT ?)", (drop,))
    conn.commit()
    return drop
