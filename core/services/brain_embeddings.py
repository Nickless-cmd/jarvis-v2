"""Embedding generation and float32 serialization for Jarvis Brain."""

from __future__ import annotations

import logging
import threading
import time

import numpy as np

from core.services.brain_search import recall_timing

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


#: En enkelt tekst er en SOEGNING midt i en prompt-opbygning: den maa ikke vente 60 s paa en langsom udbyder.
#: Batches (indeksering) faar den lange grænse.
#: Over dette antal tekster er det indeksering, ikke en soegning, og cachen springes over.
_OPENAI_CACHE_MAX_BATCH = 32
_OPENAI_BATCH_ATTEMPTS = 5
_OPENAI_BATCH_PAUSE_S = 0.25
_OPENAI_QUERY_TIMEOUT_S = 8.0
_OPENAI_BATCH_TIMEOUT_S = 60.0
#: Efter saa mange fejl i traek holdes OpenAI-kald i ro i ``_OPENAI_BREAKER_OPEN_S`` sekunder, saa en udbyder der
#: er nede ikke staar og haenger hver eneste traad i prompt-opbygningen.
_OPENAI_BREAKER_FAILS = 3
_OPENAI_BREAKER_OPEN_S = 20.0
_openai_state = {"fails": 0, "open_until": 0.0}
_openai_state_lock = threading.Lock()
_openai_session = None
_openai_session_lock = threading.Lock()


def _http_session():
    """Genbrugt forbindelse (keep-alive): undgaar TLS-haandtryk (ca. 100 ms) ved hvert kald."""
    global _openai_session
    with _openai_session_lock:
        if _openai_session is None:
            import requests
            from requests.adapters import HTTPAdapter
            sess = requests.Session()
            sess.mount("https://", HTTPAdapter(pool_connections=2, pool_maxsize=8))
            _openai_session = sess
        return _openai_session


def _breaker_open() -> bool:
    import time
    with _openai_state_lock:
        return time.monotonic() < _openai_state["open_until"]


def _breaker_record(ok: bool) -> None:
    import time
    with _openai_state_lock:
        if ok:
            _openai_state["fails"] = 0
            return
        _openai_state["fails"] += 1
        if _openai_state["fails"] >= _OPENAI_BREAKER_FAILS:
            _openai_state["open_until"] = time.monotonic() + _OPENAI_BREAKER_OPEN_S
            _openai_state["fails"] = 0
            logger.warning(
                "brain_embeddings: OpenAI-embed fejlede %d gange i traek — holder kald i ro i %.0f s",
                _OPENAI_BREAKER_FAILS, _OPENAI_BREAKER_OPEN_S,
            )


def _retry_delay(resp: object, attempt: int) -> float:
    """Vent efter ``Retry-After`` hvis udbyderen sagde det, ellers 2^forsoeg sekunder — dog højst 30."""
    try:
        header = getattr(resp, "headers", None) or {}
        wait = float(header.get("retry-after") or header.get("Retry-After") or 0)
    except (TypeError, ValueError):
        wait = 0.0
    return min(30.0, wait if wait > 0 else float(2 ** attempt))


#: Nul-vektor-fallbacken er TAVS (kontrakten er «ingen exception»). Målt 23/12-2026: OpenAI-timeouts/429 gav
#: nul-vektorer kl. 04-05, 08 og 21, og intet tal fortalte hvor mange. Kumulative tællere pr. aarsag siden
#: procesopstart (et fald = genstart) + ét sample pr. fejlhaendelse til central_timeseries(memory, embed_nulvektor).
_NUL_LOCK = threading.Lock()
nulvektorer: dict[str, int] = {"nogle_mangler": 0, "afbryder_aaben": 0, "kald_fejlede": 0}


def _taell_nulvektorer(antal: int, aarsag: str) -> None:
    with _NUL_LOCK:
        nulvektorer[aarsag] = nulvektorer.get(aarsag, 0) + antal
        kum = dict(nulvektorer)
    try:
        from core.services.central_timeseries import record
        record("memory", "embed_nulvektor", value=float(antal),
               meta={"aarsag": aarsag, **{f"kum_{k}": v for k, v in kum.items()}, "kum_total": sum(kum.values())})
    except Exception:  # telemetri maa aldrig aendre embedderens kontrakt
        logger.debug("brain_embeddings: nulvektor-telemetri kunne ikke skrives", exc_info=True)


def _openai_embed_texts_checked(texts: list[str]) -> tuple[list[np.ndarray], list[bool]]:
    """Som ``_openai_embed_texts``, men siger ogsaa HVILKE vektorer der er aegte. En fejlet tekst faar en
    nul-vektor og ``False``, saa kalderen kan nægte at cache den."""
    if not texts:
        return [], []
    from core.runtime.secrets import read_runtime_key

    zero = lambda: np.zeros(_OPENAI_EMBED_DIM, dtype=np.float32)  # noqa: E731
    key = str(read_runtime_key("openai_api_key") or "").strip()
    if not key:
        logger.warning(
            "brain_embeddings: OpenAI-embedder valgt men openai_api_key mangler "
            "→ zero-vektorer (søgningen giver nul hits)"
        )
        _taell_nulvektorer(len(texts), "nogle_mangler")
        return [zero() for _ in texts], [False] * len(texts)
    if _breaker_open():
        _taell_nulvektorer(len(texts), "afbryder_aaben")
        return [zero() for _ in texts], [False] * len(texts)
    single = len(texts) == 1
    timeout = _OPENAI_QUERY_TIMEOUT_S if single else _OPENAI_BATCH_TIMEOUT_S
    # Indeksering (batch) prøver igen paa 429/5xx med backoff — et fuldt reindeks sender millioner af tokens og
    # rammer udbyderens graense. En SOEGNING proever kun én gang: den maa ikke vente.
    attempts = 1 if single else _OPENAI_BATCH_ATTEMPTS
    out: list[np.ndarray] = []
    ok: list[bool] = []
    for i in range(0, len(texts), _OPENAI_BATCH):
        chunk = texts[i:i + _OPENAI_BATCH]
        if i and not single:
            time.sleep(_OPENAI_BATCH_PAUSE_S)  # lad soege-trafikken faa luft mellem batches
        data = None
        last_exc: Exception | None = None
        for attempt in range(attempts):
            try:
                r = _http_session().post(
                    _OPENAI_EMBED_URL,
                    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                    json={"model": _OPENAI_EMBED_MODEL, "input": chunk},
                    timeout=(3.05, timeout),
                )
                status = int(getattr(r, "status_code", 200) or 200)
                if status in (429, 500, 502, 503, 504) and attempt < attempts - 1:
                    time.sleep(_retry_delay(r, attempt))
                    continue
                r.raise_for_status()
                data = r.json()["data"]
                break
            except Exception as exc:  # netvaerk/HTTP/parse: næste forsoeg, eller opgiv denne portion
                last_exc = exc
                if attempt < attempts - 1:
                    time.sleep(_retry_delay(None, attempt))
        if data is not None:
            data.sort(key=lambda d: d["index"])
            out.extend(np.asarray(d["embedding"], dtype=np.float32) for d in data)
            ok.extend([True] * len(chunk))
            if single:
                _breaker_record(True)
        else:
            logger.warning("brain_embeddings: OpenAI-embed fejlede (%s) → zero-vektorer", last_exc)
            out.extend(zero() for _ in chunk)
            ok.extend([False] * len(chunk))
            _taell_nulvektorer(len(chunk), "kald_fejlede")
            if single:
                _breaker_record(False)  # kun soegninger taeller: et mislykket reindeks maa ikke lukke for dem
    return out, ok


@recall_timing.measured("provider")
def _openai_embed_texts(texts: list[str]) -> list[np.ndarray]:
    """Embed via OpenAI `text-embedding-3-large` (3072-dim float32).

    Fejler kaldet, returneres zero-vektorer af samme dimension — samme kontrakt
    som `_embed_text` (sorterer sidst i cosinus-rangeringen, kaster ikke).
    """
    return _openai_embed_texts_checked(texts)[0]


def _persist_enabled() -> bool:
    from core.services import embed_cache_store
    return embed_cache_store.enabled()


@recall_timing.measured("embedding")
def _openai_embed_cached(texts: list[str]) -> list[np.ndarray]:
    """OpenAI-embedding med en proces-cache, som ALDRIG gemmer en fejlet (nul-)vektor.

    Recall embedder samme soegetekst for hjernen, den private hjerne og sansningen; uden en faelles cache er det
    tre OpenAI-kald pr. tur. Cachen er delt mellem alle flader, for modellen er den samme."""
    if not texts:
        return []
    if len(texts) > _OPENAI_CACHE_MAX_BATCH:
        # Indeksering: tusindvis af engangs-tekster maa ikke vaelte soegetekster ud af cachen.
        return _openai_embed_texts(texts)
    with _BRAIN_EMBED_CACHE_LOCK:
        cached: list[np.ndarray | None] = [_BRAIN_EMBED_CACHE.get(t) for t in texts]
    missing_idx = [i for i, v in enumerate(cached) if v is None]
    persist = bool(missing_idx) and _persist_enabled()
    if persist:
        # L2: den delte, vedvarende cache (api + runtime, overlever genstart) foer vi betaler et OpenAI-kald.
        from core.services import embed_cache_store
        found = embed_cache_store.get_many(_OPENAI_EMBED_MODEL, [texts[i] for i in missing_idx])
        if found:
            with _BRAIN_EMBED_CACHE_LOCK:
                for i in missing_idx:
                    v = found.get(texts[i])
                    if v is not None:
                        cached[i] = v
                        _BRAIN_EMBED_CACHE[texts[i]] = v
            missing_idx = [i for i, v in enumerate(cached) if v is None]
    if not missing_idx:
        return cached

    def fill_missing():
        fresh = _openai_embed_texts([texts[i] for i in missing_idx])
        if persist:
            embed_cache_store.put_many(_OPENAI_EMBED_MODEL, {texts[i]: v for i, v in zip(missing_idx, fresh)})
        with _BRAIN_EMBED_CACHE_LOCK:
            for i, v in zip(missing_idx, fresh):
                cached[i] = v
                if not v.any():
                    continue  # en fejlet embedding (nul-vektor) maa aldrig huskes
                if len(_BRAIN_EMBED_CACHE) >= _BRAIN_EMBED_CACHE_MAX:
                    for k in list(_BRAIN_EMBED_CACHE)[: _BRAIN_EMBED_CACHE_MAX // 2]:
                        _BRAIN_EMBED_CACHE.pop(k, None)
                _BRAIN_EMBED_CACHE[texts[i]] = v
        return cached

    if len(texts) == 1:
        from core.services.prompt_sections.central_prompt_recall import query_vector
        return [query_vector(texts[0], _OPENAI_EMBED_MODEL, lambda: fill_missing()[0])]
    return fill_missing()


def _brain_embed_texts(texts: list[str]) -> list[np.ndarray]:
    """Brain-fladens batch-embedder: OpenAI når `brain_embed_provider=openai`,
    ellers nomic via `_embed_texts` (uændret 768-dim)."""
    if not texts:
        return []
    if _brain_embed_provider() != "openai":
        return _embed_texts(texts)
    return _openai_embed_cached(texts)


def _brain_embed_text(text: str) -> np.ndarray:
    from core.services.prompt_sections import central_prompt_recall
    if central_prompt_recall.reading_facts():
        vector = central_prompt_recall.take_fact_vector(text)
        if vector is not None:
            return vector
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
