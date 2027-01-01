"""Semantic memory — unified embedding + cosine search across memory surfaces.

Covers:
- sensory_memories (visual, audio, atmosphere, mixed)
- private_brain_records (inner-voice, chronicle, reflections, dreams, etc.)

Extensible: new surfaces just register a resolver that maps source_id back
to the content row. All rows are embedded via Ollama nomic-embed-text
(resolved through provider_router) and stored in memory_embeddings.

Public entry points:
- index_memory(source_table, source_id, content, modality) — embed + store
- search(query, modalities=None, source_tables=None, limit=20) — top-k
- backfill_all() — embed anything not yet indexed
- get_stats() — overview for MC
"""
from __future__ import annotations

import hashlib
import itertools
import logging
import sqlite3
import time
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Callable

import numpy as np

from core.runtime.db_embeddings import (
    count_embeddings,
    get_embedding,
    iter_embedding_batches,
    list_embeddings,  # noqa: F401 — bevaret til kaldere/tests der patcher semantic_memory.list_embeddings
    list_indexed_source_ids,
    upsert_embedding,
)
from core.services import semantic_vector_index as _vector_index
from core.services.scoped_recall_policy import require_private_scope

logger = logging.getLogger(__name__)

_EMBED_MODEL = "nomic-embed-text"
_MODEL_VERSION = f"ollama/{_EMBED_MODEL}/v1"
#: 2026-12-22: memory_embeddings-fladen kan skifte til OpenAI `text-embedding-3-large`
#: (3072-dim) via runtime-key `memory_embed_provider=openai`. Uden nøglen er alt
#: uændret nomic (768-dim). `_embed_ollama`/`_embed_ollama_batch` er delt med
#: experience_episodes' chroma-collection og MEMORY.md-linjecachen, som begge
#: forudsætter 768-dim — derfor skifter kun denne flades egne kald.
_MEMORY_OPENAI_MODEL = "text-embedding-3-large"
_MEMORY_OPENAI_VERSION = f"openai/{_MEMORY_OPENAI_MODEL}/v1"


def _memory_embed_provider() -> str:
    """Hvilken embedder memory_embeddings-fladen bruger. Tom → nomic."""
    try:
        from core.runtime.secrets import read_runtime_key
        return str(read_runtime_key("memory_embed_provider") or "").strip().lower()
    except Exception as exc:
        logger.debug(
            "semantic_memory: kunne ikke laese memory_embed_provider (%s) → nomic", exc
        )
        return ""


def _memory_model_version() -> str:
    return _MEMORY_OPENAI_VERSION if _memory_embed_provider() == "openai" else _MODEL_VERSION


def _memory_embed_text(text: str) -> np.ndarray | None:
    """Embed til memory_embeddings-fladen. OpenAI når provider=openai, ellers nomic."""
    if _memory_embed_provider() != "openai":
        return _embed_ollama(text)
    from core.services.brain_embeddings import _openai_embed_cached
    v = _openai_embed_cached([text])[0]
    if float(np.linalg.norm(v)) <= 0.0:
        return None  # zero-vektor = fejlet kald; gem den ikke som en gyldig vektor
    return v
#: Raekker pr. blok i search(). 2048 x 768 x 4 B = 6 MB pr. blok i stedet for en matrix paa
#: hele tabellen (109.549 raekker = 336 MB, MAALT 21/12-2026).
_SEARCH_BATCH_ROWS = 2048
_MAX_CONTENT_CHARS = 4000  # clip anything longer to keep embeddings stable

# fastembed = SAMME model (nomic-embed-text-v1.5, 768-dim) men in-process ONNX i stedet
# for HTTP→ollama. Målt cosine 1.0000 mod det eksisterende ollama-indeks på tværs af
# dansk/engelsk/teknisk tekst → DROP-IN, ingen reindex, samme _MODEL_VERSION. Latens
# 17-21ms vs 1411ms (~70-80x) OG intet netværk → recall kan ALDRIG mere droppes af
# assembly-timeout'et (kerneårsagen til "kan ikke huske hvem han er"). Kill-switch:
# runtime-key `embed_backend`="ollama" tvinger den gamle HTTP-sti.
_FASTEMBED_MODEL = "nomic-ai/nomic-embed-text-v1.5"
_PROMPT_ASSEMBLY_LOCAL_ONLY: ContextVar[bool] = ContextVar(
    "semantic_memory_prompt_assembly_local_only", default=False
)


@contextmanager
def prompt_assembly_local_only():
    """Prevent prompt composition from downloading or calling embedding services.

    Prompt assembly may use a cached vector or an already-loaded local model. A
    cold local model and remote fallback both return unknown for this turn; the
    request path must never perform network I/O just to compose context.
    """
    token = _PROMPT_ASSEMBLY_LOCAL_ONLY.set(True)
    try:
        yield
    finally:
        _PROMPT_ASSEMBLY_LOCAL_ONLY.reset(token)


# ---------------------------------------------------------------------------
# Resolvers — how we fetch full records back after a vector hit
# ---------------------------------------------------------------------------

_RESOLVERS: dict[str, Callable[[str], dict[str, Any] | None]] = {}
_LISTERS: dict[str, Callable[[], list[dict[str, Any]]]] = {}


def register_source(
    table: str,
    *,
    resolver: Callable[[str], dict[str, Any] | None],
    lister: Callable[[], list[dict[str, Any]]],
) -> None:
    """Register a source table so backfill + search can map IDs to rows."""
    _RESOLVERS[table] = resolver
    _LISTERS[table] = lister


def _default_sources_registered() -> None:
    """Register sensory_memories + private_brain_records if not already."""
    if "sensory_memories" not in _RESOLVERS:
        from core.runtime.db_sensory import (
            get_sensory_memory,
            list_sensory_memories,
        )

        register_source(
            "sensory_memories",
            resolver=lambda sid: get_sensory_memory(sid),
            lister=lambda: list_sensory_memories(limit=10000),
        )

    if "private_brain_records" not in _RESOLVERS:
        from core.runtime.db import (
            get_private_brain_record,
            list_private_brain_records,
        )

        register_source(
            "private_brain_records",
            resolver=get_private_brain_record,
            lister=lambda: list_private_brain_records(limit=5000),
        )


# ---------------------------------------------------------------------------
# Ollama access
# ---------------------------------------------------------------------------

def embed_base_url() -> str:
    """Hvor embeddings skal hen. ÉN sandhed for alle embedding-kald.

    Var privat (`_ollama_base_url`) og blev derfor kun brugt her. Tre andre
    embedding-veje havde deres egen hardkodede adresse mod `localhost:11434`
    og ramte dermed det GPU Jarvis' arbejdsmodel koerer paa:

        memory_search.py:23      _OLLAMA_BASE = "http://localhost:11434"
        tool_embeddings.py:61    os.getenv("OLLAMA_BASE_URL", "…11434")
        core/tools/session_search.py:152   hardkodet i kaldet

    Maalt 24/9-2026: `qwen3:4b` (4916 MiB) og `nomic-embed-text` laa begge paa
    GTX 1070, mens GTX 1050 Ti stod tom. Under belastning gik embed-kaldet fra
    0,14 s til 26 s. En dedikeret instans paa det tomme kort loeser det — men
    kun for de kaldere der spoerger hvor de skal hen.
    """
    return _ollama_base_url()


def _ollama_base_url() -> str:
    # DEDIKERET embed-host: recall/brain-embeds må IKKE konkurrere med det synlige svar
    # om GPU-ollama'en (localhost). Embed-kaldet kø'ede 28-91s bag svaret → assembly-
    # budgettet (~12s) droppede recall → "Jarvis kan ikke huske hvem han er". Peg
    # embeddings mod den dedikerede CPU-ollama (llm-gateway 10.0.0.45) via runtime-key
    # `embed_ollama_base_url`. SAMME model (nomic-embed-text) → samme vektor-rum → ingen
    # reindex nødvendig for host-skiftet. Faldback: generel ollama-provider (GPU).
    try:
        from core.runtime.secrets import read_runtime_key
        _embed_url = str(read_runtime_key("embed_ollama_base_url") or "").strip()
        if _embed_url:
            return _embed_url.rstrip("/")
    except Exception:
        pass
    try:
        from core.runtime.provider_router import load_provider_router_registry
        registry = load_provider_router_registry()
        for p in registry.get("providers", []):
            if str(p.get("provider", "")).lower() == "ollama" and p.get("enabled"):
                url = str(p.get("base_url") or "").strip()
                if url:
                    return url.rstrip("/")
    except Exception:
        pass
    return "http://127.0.0.1:11434"


# Proces-lokal embed-cache (text -> vektor). Embeddings er DETERMINISTISKE (samme
# tekst → cosine 1.0 identisk vektor), så caching er 100% sikkert — ingen staleness.
# Formål: den SAMME søgetekst embeddes 4-5× pr. prompt-assembly på tværs af recall-
# subsystemer (search_brain, search_memory, private_brain); cachen kollapser dem til
# ét ollama-kald. Bundet (FIFO-halvtøm ved loft), tråd-sikker. Ryddes ved genstart.
import threading as _threading
_EMBED_CACHE: dict[str, "np.ndarray"] = {}
_EMBED_CACHE_LOCK = _threading.Lock()
#: Loftet skal daekke ARBEJDSSAETTET, ikke bare gentagne soegetekster.
#:
#: Maalt 3/10-2026: MEMORY.md har 5.095 linjer, og `memory_recall._build`
#: indlejrer dem ALLE naar filens mtime aendrer sig. Med loftet paa 256 blev
#: halvdelen smidt ud for hver 256 linjer — cachen naaede aldrig at hjaelpe.
#: Journalen over to timer: 522 traeffere mod 59.574 forbi, altsaa 0,9 %.
#:
#: 8.192 gav hovedrum over de 5.095 — men det holdt ikke. Maalt 11/10-2026:
#: MEMORY.md er vokset til 16.642 linjer, hvoraf 10.102 embeddes. Loftet stod
#: stille mens filen blev dobbelt saa stor, saa arbejdssaettet var igen STOERRE
#: end cachen og FIFO-halvtoemningen kastede tusindvis af gyldige vektorer ud
#: ved hvert mtime-skift. Symptomet var ~2.000 embed-kald i minuttet i bursts.
#:
#: Et fast loft driver derfor igen naar filen vokser. Den varige halvdel af
#: fixet ligger i `memory_recall._build`: den genbruger nu vektorer for
#: UAENDREDE linjer (noeglen er linje-teksten, og en vektor er deterministisk
#: for sin tekst), saa en skrivning til MEMORY.md kun koster de 1-3 nye linjer.
#: Loftet er her som sikkerhedsnet for den FOERSTE bygning efter en genstart,
#: hvor cachen er kold og alle linjer skal embeddes.
#:
#: Prisen er hukommelse: 768 float32 pr. vektor = 3 kB, saa et fuldt loft er
#: ~98 MB. Maalt 11/10: containeren har 15 GB ledigt og intet cgroup-loft, og
#: de to uvicorn-processer bruger 3,6 GB hver — 98 MB er stoej.
_EMBED_CACHE_MAX = 32768


def _tt_embed(label: str, dur_ms: int) -> None:
    try:
        from core.services import turn_trace as _tt
        _tt.mark("embed", label, dur_ms)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# fastembed backend (in-process ONNX) — primær sti; ollama-HTTP er fallback
# ---------------------------------------------------------------------------

_FASTEMBED = None            # TextEmbedding-instans (lazy) el. False hvis utilgængelig
_FASTEMBED_LOCK = _threading.Lock()


def _fastembed_enabled() -> bool:
    """Kill-switch: runtime-key `embed_backend`="ollama" tvinger den gamle HTTP-sti."""
    try:
        from core.runtime.secrets import read_runtime_key
        return str(read_runtime_key("embed_backend") or "fastembed").strip().lower() != "ollama"
    except Exception:
        return True


def _get_fastembed():
    """Lazy singleton. Returnerer TextEmbedding el. None (aldrig raise) → kaldere
    falder rent tilbage til ollama-HTTP hvis import/load fejler eller er slået fra."""
    global _FASTEMBED
    if _FASTEMBED is not None:
        return _FASTEMBED or None
    if _PROMPT_ASSEMBLY_LOCAL_ONLY.get():
        return None
    if not _fastembed_enabled():
        return None
    with _FASTEMBED_LOCK:
        if _FASTEMBED is not None:
            return _FASTEMBED or None
        try:
            from fastembed import TextEmbedding
            # threads eksplicit: LXC-containeren blokerer CPU-affinity → onnxruntime
            # spammer pthread_setaffinity_np-fejl uden. Binder samtidig embed-CPU så
            # den ikke griber alle runtime-processens kerner. Konfigurerbar (default 4).
            _threads = 4
            try:
                from core.runtime.secrets import read_runtime_key
                _t = str(read_runtime_key("embed_fastembed_threads") or "").strip()
                if _t.isdigit() and int(_t) > 0:
                    _threads = int(_t)
            except Exception:
                pass
            _FASTEMBED = TextEmbedding(model_name=_FASTEMBED_MODEL, threads=_threads)
            logger.info("semantic_memory: fastembed backend aktiv (%s, in-process, threads=%d)",
                        _FASTEMBED_MODEL, _threads)
        except Exception as exc:
            logger.warning("semantic_memory: fastembed utilgængelig (%s) → falder til ollama-HTTP", exc)
            _FASTEMBED = False
        return _FASTEMBED or None


def _embed_fastembed(texts: list[str]) -> list["np.ndarray | None"] | None:
    """Embed hele listen in-process. Returnerer None (ikke en liste) hvis backenden
    er utilgængelig, så kaldere kan falde til ollama; ellers en liste parallel med
    `texts` af float32-vektorer. Diskriminativt målt cosine 1.0000 ≡ ollama-indeks."""
    emb = _get_fastembed()
    if emb is None or not texts:
        return None if emb is None else []
    try:
        vecs = list(emb.embed(list(texts)))
        if len(vecs) != len(texts):
            return None
        return [np.asarray(v, dtype=np.float32) for v in vecs]
    except Exception as exc:
        logger.debug("semantic_memory: fastembed embed fejlede (%s) → ollama-fallback", exc)
        return None


def _embed_ollama(text: str) -> np.ndarray | None:
    with _EMBED_CACHE_LOCK:
        cached = _EMBED_CACHE.get(text)
    if cached is not None:
        _tt_embed("single cached", 0)
        return cached
    import time as _t_e
    _t0_e = _t_e.monotonic()

    # Primær: fastembed in-process (~17ms, intet netværk, kan ikke droppes af timeout).
    fe = _embed_fastembed([text])
    if fe and fe[0] is not None:
        v = fe[0]
        with _EMBED_CACHE_LOCK:
            if len(_EMBED_CACHE) >= _EMBED_CACHE_MAX:
                for _k in list(_EMBED_CACHE)[: _EMBED_CACHE_MAX // 2]:
                    _EMBED_CACHE.pop(_k, None)
            _EMBED_CACHE[text] = v
        _tt_embed("single fastembed", int((_t_e.monotonic() - _t0_e) * 1000))
        return v

    if _PROMPT_ASSEMBLY_LOCAL_ONLY.get():
        _tt_embed("prompt local-only miss", int((_t_e.monotonic() - _t0_e) * 1000))
        return None

    # Fallback: ollama-HTTP (samme vektor-rum).
    try:
        import httpx
        resp = httpx.post(
            f"{_ollama_base_url()}/api/embeddings",
            json={"model": _EMBED_MODEL, "prompt": text},
            timeout=30,
        )
        if resp.status_code != 200:
            logger.debug("semantic_memory: embed HTTP %s", resp.status_code)
            return None
        emb = resp.json().get("embedding")
        if not emb:
            return None
        v = np.array(emb, dtype=np.float32)
        with _EMBED_CACHE_LOCK:
            if len(_EMBED_CACHE) >= _EMBED_CACHE_MAX:
                for _k in list(_EMBED_CACHE)[: _EMBED_CACHE_MAX // 2]:
                    _EMBED_CACHE.pop(_k, None)
            _EMBED_CACHE[text] = v
        _tt_embed("single ollama", int((_t_e.monotonic() - _t0_e) * 1000))
        return v
    except Exception as exc:
        logger.debug("semantic_memory: embed failed: %s", exc)
        return None


def _cache_hent(tekster: list[str]) -> tuple[list, list[int]]:
    """(resultater_med_huller, indeks_der_mangler) — slår hver tekst op i cachen.

    Embedding er deterministisk (samme tekst → samme vektor), så et cache-hit
    er altid korrekt. Se kommentaren over `_EMBED_CACHE`.
    """
    ud: list = [None] * len(tekster)
    mangler: list[int] = []
    with _EMBED_CACHE_LOCK:
        for i, t in enumerate(tekster):
            v = _EMBED_CACHE.get(t)
            if v is not None:
                ud[i] = v
            else:
                mangler.append(i)
    return ud, mangler


def _cache_gem(par: list[tuple[str, "np.ndarray"]]) -> None:
    """Læg nye vektorer i cachen. FIFO-halvtøm ved loft, som i `_embed_ollama`."""
    if not par:
        return
    with _EMBED_CACHE_LOCK:
        for t, v in par:
            if v is None:
                continue
            if len(_EMBED_CACHE) >= _EMBED_CACHE_MAX:
                for _k in list(_EMBED_CACHE)[: _EMBED_CACHE_MAX // 2]:
                    _EMBED_CACHE.pop(_k, None)
            _EMBED_CACHE[t] = v


#: Tekster pr. HTTP-kald mod embed-værten.
#:
#: Målt 3/10-2026: hele MEMORY.md er 5.376 linjer, og ét kald med dem alle timer
#: ud efter 30 s (`ReadTimeout`). Den globale fallback kostede da 5.376 serielle
#: kald — 219 sekunder, hvor hvert kald holder GIL'en under sin SSL-opsætning, så
#: den synlige streams tråd blev sultet. 256 × ~27 ms ≈ 7 s pr. bid, altså god
#: margin under timeouten selv når embed-værten er belastet.
_EMBED_BID = 256


def _embed_ollama_http(bid: list[str]) -> list["np.ndarray | None"] | None:
    """ÉT HTTP-kald til ollamas batch-endpoint. `None` = fejlede → kalderen falder
    tilbage til per-tekst for netop disse tekster."""
    try:
        import httpx
        resp = httpx.post(
            f"{_ollama_base_url()}/api/embed",
            json={"model": _EMBED_MODEL, "input": bid},
            timeout=30,
        )
        if resp.status_code == 200:
            embs = resp.json().get("embeddings")
            if isinstance(embs, list) and len(embs) == len(bid):
                return [np.array(e, dtype=np.float32) if e else None for e in embs]
            logger.warning("semantic_memory: batch embed gav %s vektorer for %s "
                           "tekster — falder til per-tekst",
                           len(embs or []), len(bid))
        else:
            logger.warning("semantic_memory: batch embed HTTP %s — falder til "
                           "per-tekst for %s tekster", resp.status_code, len(bid))
    except Exception as exc:
        # WARNING, ikke debug: det var tavsheden her der lod 59.574 serielle
        # kald paa to timer passere uset. En fallback der er 100x langsommere
        # skal kunne ses i journalen.
        logger.warning("semantic_memory: batch embed fejlede for %s tekster "
                       "(%s: %s) — falder til per-tekst, det er ~%.0fx dyrere",
                       len(bid), type(exc).__name__, str(exc)[:80], 43 / 27)
    return None


def _embed_ollama_batch(texts: list[str]) -> list["np.ndarray | None"]:
    """Batch-embed. Returnerer en liste PARALLEL med `texts` (None pr. fejlet tekst).

    ## Hvorfor cachen slås op FØRST (3/10-2026)

    Bjørn: «stortset alle mine beskeder kolder starter». Målt endte sporet her.

    `memory_recall._build` indlejrer HVER linje i MEMORY.md når filens mtime
    ændrer sig — 5.095 linjer, 763.000 tegn. Batch-kaldet med dem alle timer ud
    efter 30,1 s (målt), og så faldt den tilbage til 5.095 serielle HTTP-kald á
    43 ms = **219 sekunder**. Hvert kald holder GIL'en under sin SSL-opsætning,
    så den synlige streams tråd blev sultet: 228 sekunder af en 463-sekunders
    tur gik hverken med at vente på nettet eller med at regne.

    Fejlen var usynlig fordi fallbacken LYKKES — resultatet er korrekt, bare
    hundrede gange langsommere, og den loggede kun på `debug`.

    Rettelsen er at arbejdet skal følge ÆNDRINGEN og ikke filens størrelse. Med
    cache-opslaget først bliver ét nyt memory til en håndfuld kald i stedet for
    5.095.

    Bidderne (`_EMBED_BID`) løser et ANDET hul: den kolde start. Cache-opslaget
    hjælper kun når teksten er set før — efter en genstart (eller ved et helt nyt
    arbejdssæt) skal hele filen indlejres, og ét kald med 5.376 tekster timer ud
    efter 30 s. Bidderne er ikke en hastigheds-optimering (batch er 27 ms/tekst
    mod 43 ms serielt, altså under det dobbelte); de findes fordi en fejl skal
    ramme sit eget bid i stedet for hele arbejdssættet.

    Falder stadig tilbage til per-tekst hvis batch-vejen svigter — korrektheden
    må ikke afhænge af batch-supporten — men nu HØJLYDT, så det ikke kan køre
    i timevis uset igen.
    """
    if not texts:
        return []
    import time as _t_e
    _t0_e = _t_e.monotonic()

    ud, mangler = _cache_hent(list(texts))
    if not mangler:
        _tt_embed(f"batch cached n={len(texts)}", 0)
        return ud
    rest = [texts[i] for i in mangler]

    def _flet(vektorer: list) -> list:
        for i, v in zip(mangler, vektorer):
            ud[i] = v
        _cache_gem([(texts[i], ud[i]) for i in mangler if ud[i] is not None])
        return ud

    # Primær: fastembed in-process — ét ONNX-kald for hele listen, intet netværk.
    fe = _embed_fastembed(rest)
    if fe is not None and len(fe) == len(rest):
        _tt_embed(f"batch fastembed n={len(rest)}/{len(texts)}",
                  int((_t_e.monotonic() - _t0_e) * 1000))
        return _flet(fe)

    if _PROMPT_ASSEMBLY_LOCAL_ONLY.get():
        _tt_embed(f"prompt local-only batch miss n={len(rest)}/{len(texts)}",
                  int((_t_e.monotonic() - _t0_e) * 1000))
        return ud

    # Fallback: ollamas batch-endpoint (samme vektor-rum) — i BIDDER.
    #
    # Hvorfor bidder (3/10-2026): ét kald med hele arbejdssættet timer ud efter
    # 30 s (målt `ReadTimeout` for 5.376 tekster), og den daværende GLOBALE
    # fallback kostede da 5.376 serielle kald = 219 s, hvor hvert kald holder
    # GIL'en under sin SSL-opsætning → den synlige streams tråd blev sultet.
    # Et bid ad gangen holder hvert kald under timeouten, og en fejlet bid
    # falder kun tilbage for SINE EGNE tekster i stedet for for hele sættet.
    vektorer: list = []
    faldt_tilbage = False
    for _start in range(0, len(rest), _EMBED_BID):
        _bid = rest[_start:_start + _EMBED_BID]
        _v = _embed_ollama_http(_bid)
        if _v is None:
            faldt_tilbage = True
            _v = [_embed_ollama(t) for t in _bid]
        vektorer.extend(_v)
    if faldt_tilbage:
        _tt_embed(f"batch->seriel n={len(rest)}/{len(texts)}",
                  int((_t_e.monotonic() - _t0_e) * 1000))
    else:
        _tt_embed(f"batch n={len(rest)}/{len(texts)}",
                  int((_t_e.monotonic() - _t0_e) * 1000))
    return _flet(vektorer)


# ---------------------------------------------------------------------------
# Encoding helpers
# ---------------------------------------------------------------------------

def _encode_vector(vec: np.ndarray) -> bytes:
    return vec.astype(np.float32).tobytes()


def _decode_vector(data: bytes) -> np.ndarray:
    return np.frombuffer(data, dtype=np.float32)


def _hash_content(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()[:32]


def _prepare_text(text: str) -> str:
    cleaned = str(text or "").strip()
    return cleaned[:_MAX_CONTENT_CHARS]


# ---------------------------------------------------------------------------
# Public: index + search
# ---------------------------------------------------------------------------

def index_memory(
    *,
    source_table: str,
    source_id: str,
    content: str,
    modality: str,
) -> bool:
    """Embed content and upsert. Returns True on success, False if embed fails
    or content is empty. Skips re-embedding when content_hash is unchanged.
    """
    text = _prepare_text(content)
    if not text:
        return False
    content_hash = _hash_content(text)

    existing = get_embedding(source_table, source_id)
    if existing and existing.get("content_hash") == content_hash \
            and existing.get("model_version") == _memory_model_version():
        return True

    vec = _memory_embed_text(text)
    if vec is None:
        return False

    upsert_embedding(
        source_table=source_table,
        source_id=source_id,
        modality=modality,
        content_hash=content_hash,
        embedding_bytes=_encode_vector(vec),
        model_version=_memory_model_version(),
    )
    return True


#: Statusser en privat hjerne-post skal have for at blive fundet (samme som SQL-filteret i den gamle skanning).
_PRIVATE_STATUSES = ("active", "settling", "fading", "completed")


def _authorized_private_ids(table: str, ids: list[str], scope_ids: tuple[str, ...]) -> set[str]:
    """De af ``ids`` som den aktuelle bruger STADIG maa faa: posten findes, tilhoerer en af ``scope_ids`` og har en
    tilladt status — alt slaaet op i databasen ved SOEGETIDSPUNKTET.

    Indekset er kun en kandidat-generator. Det er bygget fra et oejebliksbillede og kan vaere forældet: en post kan
    vaere slettet, have skiftet ejer, vaere arkiveret eller have skiftet status siden. Et forældet indeks maa gerne
    vaere ufuldstaendigt, men det maa aldrig give en post tilbage som ikke laengere er autoriseret — derfor er
    databasen autoriteten og ejeren tjekkes HER, ikke kun ud fra den ejer indekset husker. Samme slags opslag som
    SQL-filteret i den gamle skanning (``db_embeddings._embedding_filter``)."""
    if not ids or not scope_ids:
        return set()
    from core.runtime.db import connect

    placeholders = ",".join("?" for _ in ids)
    scope_ph = ",".join("?" for _ in scope_ids)
    if table == "private_brain_records":
        statuses = ",".join("?" for _ in _PRIVATE_STATUSES)
        # Keep SQLite from flattening this into a scan of all active records
        # for large candidate lists. No rows are truncated. Access and status
        # are still checked in the same live statement for every lookup.
        sql = ("SELECT record_id AS k FROM ("
               "SELECT record_id, user_id, status FROM private_brain_records "
               f"WHERE record_id IN ({placeholders}) LIMIT -1 OFFSET 0"
               f") WHERE user_id IN ({scope_ph}) AND status IN ({statuses})")
        params = [*ids, *scope_ids, *_PRIVATE_STATUSES]
    elif table == "sensory_memories":
        sql = f"SELECT id AS k FROM sensory_memories WHERE id IN ({placeholders}) AND user_id IN ({scope_ph})"
        params = [*ids, *scope_ids]
    else:
        return set()  # ukendt privat tabel: aldrig frigivet
    with connect() as conn:
        try:
            return {str(r["k"]) for r in conn.execute(sql, params).fetchall()}
        except sqlite3.OperationalError:  # tabellen findes ikke i denne base: intet er autoriseret
            logger.warning("semantic_memory: autorisationsopslag paa %s fejlede", table, exc_info=True)
            return set()


def _search_via_index(
    q: str, *, modalities: list[str] | None, source_tables: list[str] | None,
    user_id: str | None, limit: int, min_score: float,
) -> list[dict[str, Any]] | None:
    """Soeg i vektorindekset. ``None`` = indekset er ikke klar (eller fejlede): kalderen skanner som foer."""
    _default_sources_registered()  # resolverne skal findes FOER hits slaas op (ellers er `record` tom)
    try:
        idx = _vector_index.get(_memory_model_version())
        if idx is None:
            return None
        q_vec = _memory_embed_text(q)
        if q_vec is None:
            return []
        from core.runtime.db_embeddings import _scope_ids

        owner_ids = _scope_ids(user_id) if user_id else None
        keep = max(1, limit)
        # Statusfilteret kendes foerst naar posten er slaaet op, saa der hentes flere kandidater.
        from core.services.prompt_sections.central_recall_candidates import private_candidates, live_records
        raw = private_candidates(idx, q_vec, source_tables=source_tables, modalities=modalities,
                                 owner_ids=owner_ids, keep=keep * 3 + 10)
    except Exception:
        logger.warning("semantic_memory.search: vektorindekset fejlede — skanner i stedet", exc_info=True)
        return None
    raw = [h for h in raw if h[0] >= min_score]  # sorteret faldende
    # AUTORISATION VED SOEGETIDSPUNKTET (se _authorized_private_ids). Private rækker uden en bruger-scope frigives
    # aldrig, og alle private kandidater genprøves mod databasen — uanset hvad indekset husker om ejer og status.
    allowed: dict[str, set[str]] = {}
    for tabel in {t for _s, t, *_ in raw if t in _vector_index.PRIVATE_TABLES}:
        allowed[tabel] = _authorized_private_ids(
            tabel, [sid for _s, t, sid, *_ in raw if t == tabel], tuple(owner_ids or ())) if user_id else set()
    records = live_records(raw, allowed, keep, _RESOLVERS)
    out: list[dict[str, Any]] = []
    for score, source_table, source_id, modality, indexed_at in raw:
        if source_table in allowed and source_id not in allowed[source_table]:
            continue  # slettet, skiftet ejer eller arkiveret siden indekseringen — eller ingen bruger-scope
        resolver = _RESOLVERS.get(source_table)
        record = records.get(source_id) if records is not None else (resolver(source_id) if resolver else None)
        out.append({
            "score": round(float(score), 4), "source_table": source_table, "source_id": source_id,
            "modality": modality, "indexed_at": indexed_at, "record": record,
        })
        if len(out) >= keep:
            break
    return out


def search(
    query: str,
    *,
    modalities: list[str] | None = None,
    source_tables: list[str] | None = None,
    limit: int = 20,
    min_score: float = 0.35,
) -> list[dict[str, Any]]:
    """Return top-k memories by cosine similarity.

    Each hit includes: score, source_table, source_id, modality, indexed_at,
    plus 'record' containing the resolved source row (content, timestamp,
    summary, etc.) when a resolver is available.
    """
    q = str(query or "").strip()
    if not q:
        return []

    _default_sources_registered()

    private_sources = {"private_brain_records", "sensory_memories"}
    requested = set(source_tables or ())
    user_id = require_private_scope() if requested & private_sources else None
    if _vector_index.enabled():
        _t0 = time.perf_counter()
        indexed = _search_via_index(
            q, modalities=modalities, source_tables=source_tables, user_id=user_id,
            limit=limit, min_score=min_score,
        )
        _ms = (time.perf_counter() - _t0) * 1000.0
        if indexed is not None:
            logger.info(
                "semantic_memory.search: vektorindeks brugt — %d hits paa %.1f ms",
                len(indexed), _ms,
            )
            return indexed
        logger.info(
            "semantic_memory.search: vektorindeks ikke klar — skanner (%.1f ms)", _ms,
        )
    batches = iter_embedding_batches(
        modalities=modalities,
        source_tables=source_tables,
        user_id=user_id,
        private_statuses=("active", "settling", "fading", "completed"),
        batch_size=_SEARCH_BATCH_ROWS,
    )
    try:
        first = next(batches, None)
        if not first:
            return []

        q_vec = _memory_embed_text(q)
        if q_vec is None:
            return []
        dim = int(q_vec.shape[0])
        q_norm = q_vec / (np.linalg.norm(q_vec) + 1e-10)
        keep = max(1, limit)

        # Blok for blok: kun top-k og deres metadata beholdes. MAALT 21/12-2026: den gamle
        # sti hentede alle 109.549 raekker, byggede en 336 MB matrix + en normaliseret kopi
        # (>1 GB spids pr. kald) og lod arenaerne i api'et blive store.
        best_scores = np.empty(0, dtype=np.float32)
        best_meta: list[dict[str, Any]] = []
        skipped = 0
        for batch in itertools.chain([first], batches):
            vecs: list[np.ndarray] = []
            metas: list[dict[str, Any]] = []
            for row in batch:
                vec = _decode_vector(row["embedding"])
                if vec.ndim != 1 or vec.shape[0] != dim:
                    skipped += 1  # en raekke fra en anden model/dimension kan ikke scores
                    continue
                vecs.append(vec)
                metas.append({
                    "source_table": row["source_table"], "source_id": row["source_id"],
                    "modality": row.get("modality"), "indexed_at": row.get("indexed_at"),
                })
            if not vecs:
                continue
            matrix = np.stack(vecs)
            norms = np.linalg.norm(matrix, axis=1, keepdims=True) + 1e-10
            scores = ((matrix / norms) @ q_norm).astype(np.float32)
            all_scores = np.concatenate([best_scores, scores])
            all_meta = best_meta + metas
            if len(all_scores) > keep:
                top = np.argpartition(-all_scores, keep - 1)[:keep]
                all_scores = all_scores[top]
                all_meta = [all_meta[int(i)] for i in top]
            best_scores, best_meta = all_scores, all_meta
    finally:
        batches.close()  # slip forbindelsen ogsaa ved tidlig return/fejl

    if skipped:
        logger.warning(
            "semantic_memory.search: %d raekker sprunget over (dimension != %d)", skipped, dim
        )

    order = np.argsort(best_scores)[::-1]
    out: list[dict[str, Any]] = []
    for idx in order:
        score = float(best_scores[idx])
        if score < min_score:
            continue
        row = best_meta[int(idx)]
        source_table = str(row["source_table"])
        source_id = str(row["source_id"])
        resolver = _RESOLVERS.get(source_table)
        record = resolver(source_id) if resolver else None
        out.append(
            {
                "score": round(score, 4),
                "source_table": source_table,
                "source_id": source_id,
                "modality": row.get("modality"),
                "indexed_at": row.get("indexed_at"),
                "record": record,
            }
        )
    return out


# ---------------------------------------------------------------------------
# Backfill + stats
# ---------------------------------------------------------------------------

def _extract_content_for_row(table: str, row: dict[str, Any]) -> tuple[str, str]:
    """Return (content_text, modality) for a raw row from a known table."""
    if table == "sensory_memories":
        return str(row.get("content") or ""), str(row.get("modality") or "mixed")
    if table == "private_brain_records":
        summary = str(row.get("summary") or "").strip()
        detail = str(row.get("detail") or "").strip()
        text = summary
        if detail and detail != summary:
            text = f"{summary}\n{detail}" if summary else detail
        modality = str(row.get("record_type") or row.get("layer") or "inner")
        return text, modality
    return "", "unknown"


def _row_id(table: str, row: dict[str, Any]) -> str:
    if table == "sensory_memories":
        return str(row.get("id") or "")
    if table == "private_brain_records":
        return str(row.get("record_id") or row.get("id") or "")
    return str(row.get("id") or row.get("record_id") or "")


def backfill_all(*, max_per_table: int | None = None) -> dict[str, Any]:
    """Embed every unindexed row across registered source tables.

    Queries the DB directly for rows not yet in memory_embeddings, so this
    scales past any lister's internal cap. Safe to run repeatedly.
    """
    _default_sources_registered()
    from core.runtime.db import connect

    tables_plan = {
        "sensory_memories": (
            "SELECT id FROM sensory_memories ORDER BY timestamp DESC",
            "id",
        ),
        "private_brain_records": (
            # 2026-09-04 (memory repair, R5): kun aktive/settling poster.
            "SELECT record_id FROM private_brain_records "
            "WHERE status NOT IN ('released', 'archived', 'superseded', 'deleted') "
            "ORDER BY created_at DESC",
            "record_id",
        ),
    }

    summary: dict[str, Any] = {"tables": {}, "total_indexed": 0, "total_failed": 0}
    for table, (query, id_col) in tables_plan.items():
        resolver = _RESOLVERS.get(table)
        if not resolver:
            continue
        try:
            with connect() as conn:
                rows = conn.execute(query).fetchall()
            all_ids = [str(r[id_col]) for r in rows if r[id_col]]
        except Exception as exc:
            logger.warning("semantic_memory: list ids %s failed: %s", table, exc)
            summary["tables"][table] = {"error": str(exc)}
            continue

        already = list_indexed_source_ids(table)
        missing = [sid for sid in all_ids if sid not in already]
        if max_per_table is not None:
            missing = missing[: int(max_per_table)]

        indexed = 0
        failed = 0
        skipped = 0
        for sid in missing:
            record = resolver(sid)
            if not record:
                skipped += 1
                continue
            content, modality = _extract_content_for_row(table, record)
            if not content.strip():
                skipped += 1
                continue
            ok = index_memory(
                source_table=table,
                source_id=sid,
                content=content,
                modality=modality,
            )
            if ok:
                indexed += 1
            else:
                failed += 1

        summary["tables"][table] = {
            "indexed": indexed,
            "failed": failed,
            "skipped": skipped,
            "total_rows": len(all_ids),
            "already_indexed": len(already),
        }
        summary["total_indexed"] += indexed
        summary["total_failed"] += failed
    return summary


def _content_hash_unchanged(
    table: str, source_id: str, new_content: str
) -> bool:
    existing = get_embedding(table, source_id)
    if not existing:
        return False
    return existing.get("content_hash") == _hash_content(_prepare_text(new_content))


def get_stats() -> dict[str, Any]:
    _default_sources_registered()
    total = count_embeddings()
    by_table = {}
    for table in _LISTERS.keys():
        by_table[table] = count_embeddings(source_table=table)
    return {
        "total_embeddings": total,
        "by_source_table": by_table,
        "model_version": _memory_model_version(),
    }


def build_semantic_memory_surface() -> dict[str, object]:
    """Mission Control surface — read-only meta-projection.

    Added during 2026-05-13 coverage push (system_cartographer dark-edge
    closure). Reports module presence so the cartographer registers it as
    observed. Specific state-readers added as the module evolves.
    """
    return {
        "active": True,
        "mode": "semantic_memory",
        "summary": "Module loaded; entry points available.",
        "authority": "derived-read-only",
    }

