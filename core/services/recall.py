"""One recall path over every memory source (memory repair 2026-09-04, R5).

Before: ten tools over four vector indexes plus LIKE-scans, each seeing a
slice; ``unified_recall.py`` was dead on all three arms; the associative
path returned nothing in 73 % of calls. Now: ``recall()`` asks every source
for candidates with a native score in [0, 1], re-scores them together with
BM25 over the candidate texts, dedupes, and returns one ranked list.

Sources (default): workspace (MEMORY.md/USER.md/curated/daily via the
embedding index), brain (jarvis_brain, cosine floor 0.5), private_brain
(active/settling only, embeddings), session_summary (FTS5), chronicle
(keyword overlap). ``chat`` (FTS5 over chat_messages) is opt-in because it is
noisy. Every source is fail-soft: an exception in one source never hides the
others.
"""
from __future__ import annotations

import logging
import re
import contextvars
import time
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Any, Callable

from core.services.brain_search import recall_timing
from core.services.scoped_recall_policy import (
    disabled_result,
    recall_enabled,
    require_private_scope,
)

logger = logging.getLogger(__name__)

DEFAULT_SOURCES: tuple[str, ...] = ("workspace", "brain", "private_brain", "session_summary", "chronicle")
ALL_SOURCES: tuple[str, ...] = DEFAULT_SOURCES + ("chat", "sensory")

_NATIVE_WEIGHT = 0.45
_BM25_WEIGHT = 0.25
_LEXICAL_WEIGHT = 0.30
_DEDUPE_CHARS = 80
_TEXT_CAP = 500

_ACTIVE_PRIVATE_BRAIN = frozenset({"active", "settling", "fading", "completed"})
_CONTEXT_CUE_RE = re.compile(
    r"\b("
    r"hvad\s+(besluttede|sagde|lærte|aftalte)|"
    r"hvor(når|dan)\s+(blev|var|gjorde)|"
    r"vores|vi\s+(besluttede|aftalte|lærte|sagde)|"
    r"do\s+you\s+remember|what\s+did\s+we|when\s+did\s+we"
    r")\b",
    re.IGNORECASE,
)
_TERM_RE = re.compile(r"[0-9A-Za-zÆØÅæøå]+")
_STOP_TERMS = frozenset({
    "hvad", "hvor", "hvilken", "hvilket", "hvilke", "hvorfor", "hvornår",
    "hvordan", "blev", "var", "har", "havde", "det", "der", "den", "til",
    "fra", "med", "for", "som", "jeg", "mig", "du", "dig", "vores", "mine",
    "dine", "siger", "sagde", "besluttede", "aftalte", "lærte", "bruges", "om", "og",
    "the", "what", "when", "where", "why", "how", "did", "does", "was",
    "were", "about", "with", "from", "your", "ours",
})


def _clip(text: str, cap: int = _TEXT_CAP) -> str:
    t = " ".join(str(text or "").split())
    return t if len(t) <= cap else t[: cap - 1].rstrip() + "…"


def _dedupe_key(text: str) -> str:
    t = re.sub(r"[^0-9a-zæøå]+", " ", str(text or "").lower())
    return " ".join(t.split())[:_DEDUPE_CHARS]


def _terms(text: str) -> set[str]:
    terms: set[str] = set()
    for raw in _TERM_RE.findall(str(text or "").replace("-", " ")):
        term = raw.lower()
        if len(term) < 2 or term in _STOP_TERMS:
            continue
        terms.add(term)
        if len(term) > 4 and term.endswith("s"):
            terms.add(term[:-1])
    return terms


def _lexical_coverage(query: str, text: str) -> float:
    q_terms = _terms(query)
    if not q_terms:
        return 0.0
    overlap = len(q_terms & _terms(text))
    return min(1.0, overlap / max(1, min(len(q_terms), 5)))


def _default_sources_for_query(query: str) -> list[str]:
    sources = list(DEFAULT_SOURCES)
    if _CONTEXT_CUE_RE.search(str(query or "")):
        sources.append("chat")
    return sources


# ── sources ─────────────────────────────────────────────────────────────


def _source_workspace(query: str, limit: int) -> list[dict[str, Any]]:
    from core.services.memory_search import search_memory

    out = []
    for r in search_memory(query, limit=limit) or []:
        section = str(r.get("section") or "").strip()
        text = str(r.get("text") or "")
        out.append({
            "source": "workspace",
            "score": max(0.0, min(1.0, float(r.get("score") or 0.0))),
            "text": _clip(f"§ {section}: {text}" if section else text),
            "ref": str(r.get("source") or ""),
        })
    return out


def _source_brain(query: str, limit: int) -> list[dict[str, Any]]:
    from core.services import jarvis_brain
    from core.identity.owner_resolver import owner_user_id

    out = []
    principal = require_private_scope()
    visibility = "personal" if principal == owner_user_id() else "public_safe"
    scored = jarvis_brain.search_brain_scored(
        query_text=query, limit=limit, min_cosine=0.5,
        visibility_ceiling=visibility,
    )
    from core.services.prompt_sections.central_recall_candidates import brain_entries
    entries = brain_entries(jarvis_brain, scored, visibility)
    if principal != require_private_scope() or (visibility == "personal" and principal != owner_user_id()):
        return []
    for (score, eid), e in zip(scored, entries):
        if e is None:
            continue
        out.append({
            "source": "brain",
            "score": max(0.0, min(1.0, float(score))),
            "text": _clip(f"{e.title}: {e.content}"),
            "ref": eid,
        })
    return out


def _source_private_brain(query: str, limit: int) -> list[dict[str, Any]]:
    from core.services import semantic_memory

    out = []
    hits = semantic_memory.search(
        query, source_tables=["private_brain_records"], limit=limit * 2, min_score=0.35,
    )
    for h in hits:
        rec = h.get("record") or {}
        if str(rec.get("status") or "active") not in _ACTIVE_PRIVATE_BRAIN:
            continue
        text = str(rec.get("summary") or rec.get("detail") or "")
        if not text.strip():
            continue
        out.append({
            "source": "private_brain",
            "score": max(0.0, min(1.0, float(h.get("score") or 0.0))),
            "text": _clip(text),
            "ref": str(h.get("source_id") or ""),
        })
        if len(out) >= limit:
            break
    return out


def _source_sensory(query: str, limit: int) -> list[dict[str, Any]]:
    from core.services import semantic_memory

    out = []
    for h in semantic_memory.search(query, source_tables=["sensory_memories"], limit=limit, min_score=0.35):
        rec = h.get("record") or {}
        text = str(rec.get("content") or "")
        if not text.strip():
            continue
        out.append({
            "source": "sensory",
            "score": max(0.0, min(1.0, float(h.get("score") or 0.0))),
            "text": _clip(text),
            "ref": str(h.get("source_id") or ""),
        })
    return out


def _rank_score(index: int) -> float:
    """FTS5 bm25() giver 0,05-0,09 efter 1/(1+|rank|) — aldrig konkurrencedygtig
    mod cosinus 0,8. Rækkefølgen inden for kilden bærer meningen, men skalaen
    skal ligge paa cosinus-niveau: 1,0 for det oeverste FTS-hit slog enhver
    cosinus-score og lagde FTS-kilden oeverst i 48 af 60 top-3-pladser.
    Kalibreret 22/12-2026: rang → 0,60, 0,58, 0,56 … (gulv 0,40). Maalt paa
    20 spoergsmaal med verificeret facit: hit@1 6/20 → 9/20, hit@3 9/20 → 12/20."""
    return round(0.40 + 0.20 * max(0.0, 1.0 - 0.1 * int(index)), 4)


def _source_session_summary(query: str, limit: int) -> list[dict[str, Any]]:
    from core.runtime.db_fts import search_session_summaries
    from core.services.prompt_sections.central_prompt_recall import database_source

    out = []
    rows = database_source("session_summary", lambda: search_session_summaries(query, limit=limit),
                           inputs=(query, limit))
    for i, r in enumerate(rows):
        out.append({
            "source": "session_summary",
            "score": _rank_score(i),
            "text": _clip(f"[{str(r.get('created_at') or '')[:10]}] {r.get('summary') or ''}"),
            "ref": str(r.get("session_id") or ""),
        })
    return out


def _source_chat(query: str, limit: int) -> list[dict[str, Any]]:
    from core.runtime.db_fts import search_chat_messages

    out = []
    for i, r in enumerate(search_chat_messages(query, limit=limit)):
        out.append({
            "source": "chat",
            "score": _rank_score(i),
            "text": _clip(f"[{str(r.get('created_at') or '')[:10]} {r.get('role')}] {r.get('content') or ''}"),
            "ref": str(r.get("message_id") or ""),
            "source_role": str(r.get("role") or ""),
            "source_at": str(r.get("created_at") or ""),
        })
    return out


def _source_chronicle(query: str, limit: int) -> list[dict[str, Any]]:
    from core.services.memory_recall_engine import _gather_chronicle

    out = []
    for r in _gather_chronicle(query, limit) or []:
        if r.get("error"):
            continue
        out.append({
            "source": "chronicle",
            "score": max(0.0, min(1.0, float(r.get("score") or 0.0))),
            "text": _clip(str(r.get("text") or "")),
            "ref": str(r.get("subsource") or "chronicle"),
        })
    return out


SOURCE_FUNCS: dict[str, Callable[[str, int], list[dict[str, Any]]]] = {
    "workspace": _source_workspace,
    "brain": _source_brain,
    "private_brain": _source_private_brain,
    "session_summary": _source_session_summary,
    "chronicle": _source_chronicle,
    "chat": _source_chat,
    "sensory": _source_sensory,
}


# ── fusion ──────────────────────────────────────────────────────────────


def fuse(query: str, candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Re-score candidates: 0.6 × native + 0.4 × BM25 (over the candidate texts),
    dedupe by the first 80 normalized chars, sort descending."""
    if not candidates:
        return []
    bm25_norm: dict[int, float] = {}
    try:
        from core.services.multi_signal_retrieval import BM25Index

        idx = BM25Index(k1=1.2, b=0.5)
        idx.build([c["text"] for c in candidates])
        raw = {i: s for i, s in idx.search(query, top_k=0)}
        top = max(raw.values()) if raw else 0.0
        if top > 0:
            bm25_norm = {i: max(0.0, s) / top for i, s in raw.items()}
    except Exception as exc:
        logger.debug("recall.fuse: bm25 failed: %s", exc)

    fused: list[dict[str, Any]] = []
    seen: set[str] = set()
    for i, c in enumerate(candidates):
        key = _dedupe_key(c.get("text", ""))
        if not key or key in seen:
            continue
        seen.add(key)
        native = float(c.get("score") or 0.0)
        bm = bm25_norm.get(i, 0.0)
        item = dict(c)
        item["native_score"] = round(native, 4)
        item["bm25"] = round(bm, 4)
        lexical = _lexical_coverage(query, str(c.get("text") or ""))
        item["lexical"] = round(lexical, 4)
        item["score"] = round(
            _NATIVE_WEIGHT * native + _BM25_WEIGHT * bm + _LEXICAL_WEIGHT * lexical,
            4,
        )
        fused.append(item)
    fused.sort(key=lambda x: x["score"], reverse=True)
    return fused


# ── entry point ─────────────────────────────────────────────────────────


def empty_message(query: str) -> str:
    return f"Ingen hukommelse matchede: «{query}». Prøv færre eller andre ord."


def _run_source(source, query, limit, reusable=False):
    from core.runtime.db_core import close_pooled_connection, discard_busy_connection

    complete = False
    try:
        result = source(query, limit)
        complete = True
        return result
    finally:
        if reusable and complete:
            discard_busy_connection()
        else:
            close_pooled_connection()


def _timed_source(source, query, limit, times, slot, reusable=False):
    start = time.monotonic()
    try:
        name = ("brain" if source is _source_brain else
                "private_brain" if source is _source_private_brain else
                "workspace" if source is _source_workspace else None)
        with recall_timing.source(name):
            if reusable:
                return _run_source(source, query, limit, reusable=True)
            return _run_source(source, query, limit)
    finally:
        times[slot] = round((time.monotonic() - start) * 1000)


def _report_timings(futures, pending, times):
    try:
        from core.services.prompt_assembly_runtime import visible_prompt_assembly_active
        if visible_prompt_assembly_active():
            fields = [
                f"{name}={'timeout' if future in pending else times[i]}"
                for i, (future, name) in enumerate(futures.items()) if name in ALL_SOURCES
            ]
            logging.getLogger("uvicorn.error").info("prompt-recall-sources %s", " ".join(fields))
    except Exception as exc:
        logger.debug("recall timing skipped (%s)", type(exc).__name__)


def recall(
    query: str,
    *,
    limit: int = 8,
    sources: list[str] | tuple[str, ...] | None = None,
    session_id: str | None = None,
    min_score: float = 0.3,
    per_source: int | None = None,
    deadline_s: float = 3.5,
) -> dict[str, Any]:
    """Search every memory source with one fused ranking.

    Returns ``{"status": "ok", "query", "count", "results": [...], "sources",
    "text"}``. On zero hits ``text`` explains it and ``memory.recall_empty``
    is emitted (best-effort).
    """
    started = time.monotonic()
    if not recall_enabled():
        return disabled_result("recall")
    try:
        require_private_scope(str(session_id or ""))
    except Exception:  # Missing scope fails closed as an explicit recall error.
        return {
            "status": "error", "error": "private recall scope is unavailable",
            "results": [], "count": 0, "delivery_status": "error",
        }

    q = " ".join(str(query or "").split()).strip()
    if not q:
        return {"status": "error", "error": "query is required", "results": [], "count": 0}
    limit = max(1, min(50, int(limit or 8)))
    source_names = sources if sources is not None else _default_sources_for_query(q)
    wanted = [s for s in source_names if s in SOURCE_FUNCS]
    if not wanted:
        wanted = list(DEFAULT_SOURCES)
    # 2026-09-04 (samfundstjeneste-probe): kandidatpuljen pr. kilde var 3 ved
    # limit=3. nomic giver flade cosinus (0,87 for alt) paa sjaeldne danske ord,
    # saa den rigtige post kom aldrig ind i puljen og BM25/leksikalsk fusion
    # havde intet at loefte. Pulje = mindst 10 pr. kilde.
    k = per_source or max(10, limit * 3)

    candidates: list[dict[str, Any]] = []
    errors: dict[str, str] = {}
    from core.services.prompt_sections import recall_workers
    readers = recall_workers.acquire(wanted) if sources is None else None
    pool = None if readers else ThreadPoolExecutor(max_workers=min(len(wanted), 6))
    completed = False
    futures = {}
    pending = set()
    try:
        times = [None] * len(wanted)
        for i, name in enumerate(wanted):
            ctx = contextvars.copy_context()
            executor = readers.pools[name] if readers else pool
            future = executor.submit(ctx.run, _timed_source, SOURCE_FUNCS[name], q, k, times, i, bool(readers))
            futures[future] = name
        done, pending = wait(
            futures, timeout=max(0.01, min(float(deadline_s), 30.0))
        )
        # fuse keeps the first matching prefix. Use the requested source
        # order, never Future hashes or worker timing. Skip late results.
        for future, name in futures.items():
            if future not in done:
                continue
            try:
                candidates.extend(future.result())
            except Exception as exc:
                errors[name] = str(exc)[:160]
                logger.debug("recall: source %s failed: %s", name, exc)
        for future in pending:
            future.cancel()
        completed = not errors and not pending
    finally:
        if readers:
            readers.release(completed)
        else:
            pool.shutdown(wait=False, cancel_futures=True)

    _report_timings(futures, pending, times)
    missed_deadline = len(pending)
    completed_count = len(wanted) - missed_deadline
    if missed_deadline and completed_count == 0:
        delivery_status = "timeout"
    elif missed_deadline:
        delivery_status = "partial"
    elif errors and len(errors) == len(wanted):
        delivery_status = "error"
    else:
        delivery_status = "delivered"

    fused = [c for c in fuse(q, candidates) if c["score"] >= float(min_score)]
    results = fused[:limit]
    if not results and delivery_status == "delivered":
        delivery_status = "empty"

    try:
        from core.services.recall_observability import emit_recall_outcome
        emit_recall_outcome(
            path="recall",
            delivery_status=delivery_status,
            result_count=len(results),
            latency_ms=round((time.monotonic() - started) * 1000),
            top_score=float(results[0]["score"]) if results else 0.0,
            source_count=len(wanted),
        )
    except Exception:  # Scalar observability must not affect recall delivery.
        pass

    if not results:
        try:
            from core.services.memory_recall_telemetry import emit_recall_empty
            emit_recall_empty(tool="recall", query=q)
        except Exception:  # Empty-result telemetry is best-effort and content-free.
            pass
        return {
            "status": "ok", "query": q, "count": 0, "results": [],
            "sources": wanted, "errors": errors, "text": empty_message(q),
            "delivery_status": delivery_status,
        }

    lines = [f"Hukommelse for «{q}» — {len(results)} hit(s):"]
    for r in results:
        lines.append(f"- [{r['source']} {r['score']:.2f}] {r['text']}")
    return {
        "status": "ok", "query": q, "count": len(results), "results": results,
        "sources": wanted, "errors": errors, "text": "\n".join(lines),
        "delivery_status": delivery_status,
    }
