"""Embedding generation and float32 serialization for Jarvis Brain."""

from __future__ import annotations

import logging
import threading

import numpy as np

logger = logging.getLogger(__name__)

#: Brain-fladens egen embedder (2026-12-22). `_embed_text`/`_embed_texts` er
#: delt med fem flader, hvoraf to forudsætter 768-dim (experience_episodes'
#: chroma-collection og MEMORY.md-linjecachen på disk). Brain-indexet kan
#: derfor ikke skifte model ved at ændre dem — det ville brække de to.
#: Derfor et separat par der vælger efter runtime-key `brain_embed_provider`.
_OPENAI_EMBED_MODEL = "text-embedding-3-large"
_OPENAI_EMBED_DIM = 3072
_OPENAI_EMBED_URL = "https://api.openai.com/v1/embeddings"
_OPENAI_BATCH = 256
_BRAIN_EMBED_CACHE: dict[str, np.ndarray] = {}
_BRAIN_EMBED_CACHE_LOCK = threading.Lock()
_BRAIN_EMBED_CACHE_MAX = 2048


def _brain_embed_provider() -> str:
    """Hvilken embedder brain-fladen bruger. Tom/ukendt → nomic (uændret)."""
    try:
        from core.runtime.secrets import read_runtime_key
        return str(read_runtime_key("brain_embed_provider") or "").strip().lower()
    except Exception as exc:
        logger.debug(
            "brain_embeddings: kunne ikke laese brain_embed_provider (%s) → nomic",
            exc,
        )
        return ""


def _brain_embed_model_name() -> str:
    """Navnet på den model brain-embedderen bruger lige nu — til cache-guards.

    MEMORY.md-linjecachen på disk må ikke genbruge vektorer fra en anden
    model; den sammenligner mod dette navn.
    """
    if _brain_embed_provider() == "openai":
        return _OPENAI_EMBED_MODEL
    from core.services.semantic_memory import _EMBED_MODEL
    return str(_EMBED_MODEL)


def _openai_embed_texts(texts: list[str]) -> list[np.ndarray]:
    """Embed via OpenAI `text-embedding-3-large` (3072-dim float32).

    Fejler kaldet, returneres zero-vektorer af samme dimension — samme kontrakt
    som `_embed_text` (sorterer sidst i cosinus-rangeringen, kaster ikke).
    """
    if not texts:
        return []
    import requests
    from core.runtime.secrets import read_runtime_key

    key = str(read_runtime_key("openai_api_key") or "").strip()
    if not key:
        logger.warning(
            "brain_embeddings: brain_embed_provider=openai men openai_api_key mangler "
            "→ zero-vektorer (søgningen giver nul hits)"
        )
        return [np.zeros(_OPENAI_EMBED_DIM, dtype=np.float32) for _ in texts]
    out: list[np.ndarray] = []
    for i in range(0, len(texts), _OPENAI_BATCH):
        chunk = texts[i:i + _OPENAI_BATCH]
        try:
            r = requests.post(
                _OPENAI_EMBED_URL,
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={"model": _OPENAI_EMBED_MODEL, "input": chunk},
                timeout=60,
            )
            r.raise_for_status()
            data = r.json()["data"]
            data.sort(key=lambda d: d["index"])
            out.extend(np.asarray(d["embedding"], dtype=np.float32) for d in data)
        except Exception as exc:
            logger.warning("brain_embeddings: OpenAI-embed fejlede (%s) → zero-vektorer", exc)
            out.extend(np.zeros(_OPENAI_EMBED_DIM, dtype=np.float32) for _ in chunk)
    return out


def _brain_embed_texts(texts: list[str]) -> list[np.ndarray]:
    """Brain-fladens batch-embedder: OpenAI når `brain_embed_provider=openai`,
    ellers nomic via `_embed_texts` (uændret 768-dim)."""
    if not texts:
        return []
    if _brain_embed_provider() != "openai":
        return _embed_texts(texts)
    with _BRAIN_EMBED_CACHE_LOCK:
        cached: list[np.ndarray | None] = [_BRAIN_EMBED_CACHE.get(t) for t in texts]
    missing_idx = [i for i, v in enumerate(cached) if v is None]
    if missing_idx:
        fresh = _openai_embed_texts([texts[i] for i in missing_idx])
        with _BRAIN_EMBED_CACHE_LOCK:
            for i, v in zip(missing_idx, fresh):
                if len(_BRAIN_EMBED_CACHE) >= _BRAIN_EMBED_CACHE_MAX:
                    for k in list(_BRAIN_EMBED_CACHE)[: _BRAIN_EMBED_CACHE_MAX // 2]:
                        _BRAIN_EMBED_CACHE.pop(k, None)
                _BRAIN_EMBED_CACHE[texts[i]] = v
                cached[i] = v
    return [v for v in cached]


def _brain_embed_text(text: str) -> np.ndarray:
    return _brain_embed_texts([text])[0]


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
