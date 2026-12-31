"""Experiential Memory — not just facts, but lived experiences with emotion.

Each run creates a brief experiential memory:
narrative + user_mood + key_lesson + emotion_arc + topic.
Relevant memories are surfaced in future prompts.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from copy import deepcopy
from dataclasses import dataclass
from typing import Any
from urllib import request as urllib_request
from uuid import uuid4

from core.eventbus.bus import event_bus
from core.services.scoped_recall_policy import MissingRecallScope, require_private_scope
from core.runtime.db import (
    get_relevant_experiential_memories,
    insert_cognitive_experiential_memory,
    list_cognitive_experiential_memories,
)

logger = logging.getLogger(__name__)


def _resolve_memory_owner(
    *, user_id: str | None, session_id: str, run_id: str,
) -> str:
    """Resolve the owner before work crosses a thread boundary.

    Visible-run post-processing runs in a fresh thread, so request ContextVars
    are no longer present there.  Prefer an explicit principal, then the
    session's stamped owner, and finally the persisted visible-run owner for
    legacy callers that only pass ``run_id``.  If none exists, fail closed.
    """
    explicit = str(user_id or "").strip()
    if explicit:
        return explicit
    try:
        return str(require_private_scope(str(session_id or "")))
    except MissingRecallScope as scope_exc:
        if not str(run_id or "").strip():
            raise
        from core.runtime.db_core import connect

        with connect() as conn:
            row = conn.execute(
                "SELECT user_id FROM visible_runs WHERE run_id=?", (run_id,),
            ).fetchone()
        owner = str(row[0] or "").strip() if row else ""
        if not owner:
            raise scope_exc
        try:
            from core.services.routine_migration import resolve_canonical_identity

            return str(resolve_canonical_identity(owner) or owner)
        except Exception:  # Migration lookup is optional; the persisted owner remains authoritative.
            return owner


def create_experiential_memory_from_run(
    *,
    fence: "tuple[str, str, int] | None" = None,
    run_id: str,
    session_id: str = "",
    user_message: str,
    assistant_response: str,
    outcome_status: str,
    user_mood: str = "neutral",
    user_id: str | None = None,
) -> dict[str, object] | None:
    """Create an experiential memory from a visible run."""
    if not user_message.strip():
        return None

    # Extract topic from user message (first meaningful words)
    topic = _extract_topic(user_message)
    if not topic:
        return None

    # Build narrative
    narrative = _build_narrative(
        user_message=user_message,
        outcome_status=outcome_status,
        user_mood=user_mood,
        topic=topic,
    )

    # Determine emotion arc
    emotion_arc = _determine_emotion_arc(user_mood, outcome_status)

    # Key lesson (deterministic)
    key_lesson = _extract_lesson(outcome_status, user_mood, user_message)
    # 2026-09-04 (memory repair, R6): 37.586 rækker, 95 % uden lektie, narrativ
    # "Standard arbejdstilstand. Emne: X. Opgaven blev løst." — ikke en erfaring.
    if not key_lesson:
        return None

    # Importance: higher for corrections, failures, enthusiasm
    importance = _calculate_importance(user_mood, outcome_status)

    # Determine Jarvis mood from outcome
    jarvis_mood = "satisfied" if outcome_status in ("completed", "success") else "uncertain"
    if outcome_status in ("failed", "error"):
        jarvis_mood = "concerned"

    memory_id = f"exp-{uuid4().hex[:10]}"
    result = insert_cognitive_experiential_memory(
        fence=fence,
        memory_id=memory_id,
        session_id=session_id,
        run_id=run_id,
        narrative=narrative,
        user_mood=user_mood,
        jarvis_mood=jarvis_mood,
        key_lesson=key_lesson,
        emotion_arc=emotion_arc,
        topic=topic,
        importance=importance,
        user_id=_resolve_memory_owner(
            user_id=user_id,
            session_id=session_id,
            run_id=run_id,
        ),
    )

    event_bus.publish(
        "cognitive_experiential.memory_created",
        {
            "importance": importance,
            "owner_scoped": True,
        },
    )
    return result


def create_experiential_memory_async(**kwargs) -> threading.Thread:
    """Start oprettelsen i en tråd og returnér tråden.

    Tråden returneres (7/12-2026, GPT-review) så kalderen kan vente på
    EFFEKTEN i stedet for på trådstarten; ``fejl`` bæres af tråden via
    :func:`_safe`. Kaldere der ignorerer returværdien er upåvirkede.
    """
    captured = dict(kwargs)
    captured["user_id"] = _resolve_memory_owner(
        user_id=captured.get("user_id"),
        session_id=str(captured.get("session_id") or ""),
        run_id=str(captured.get("run_id") or ""),
    )
    thread = threading.Thread(
        target=lambda: _safe(create_experiential_memory_from_run, **captured),
        daemon=True,
    )
    thread.start()
    return thread


def find_relevant_memories(context: str, limit: int = 2) -> list[dict[str, object]]:
    """Find experiential memories relevant to current context."""
    return get_relevant_experiential_memories(context=context, limit=limit)


def recall_with_nostalgia(memory_id: str) -> str | None:
    """Recall an old experience with emotional coloring — nostalgia."""
    from core.runtime.db import reinforce_experiential_memory
    memories = list_cognitive_experiential_memories(limit=50)
    memory = next((m for m in memories if m.get("memory_id") == memory_id), None)
    if not memory:
        return None
    reinforce_experiential_memory(memory_id)
    narrative = str(memory.get("narrative") or "")
    emotion = str(memory.get("emotion_arc") or "")
    topic = str(memory.get("topic") or "")
    return (
        f"Jeg husker den gang vi arbejdede med {topic[:40]}... "
        f"{narrative[:80]}. "
        f"{'Følelsen: ' + emotion if emotion else 'Det var en god oplevelse.'}"
    )


def build_experiential_memory_surface() -> dict[str, object]:
    """MC surface for experiential memories."""
    from core.services.scoped_recall_policy import MissingRecallScope
    try:
        memories = list_cognitive_experiential_memories(limit=15)
    except MissingRecallScope:  # Fail closed: Mission Control must not cross private owners.
        return {
            "active": False,
            "status": "unscoped",
            "memories": [],
            "total_count": 0,
            "mood_distribution": {},
            "topics": [],
            "summary": "Experiential memory requires an authenticated user scope",
        }
    mood_counts: dict[str, int] = {}
    for m in memories:
        mood = m.get("user_mood", "neutral")
        mood_counts[mood] = mood_counts.get(mood, 0) + 1

    topics = list({m.get("topic", "") for m in memories if m.get("topic")})[:10]

    return {
        # Empty is a valid online state.  ``active = bool(memories)`` made
        # Mission Control label a healthy but not-yet-populated store offline.
        "active": True,
        "status": "ready" if memories else "empty",
        "memories": memories,
        "total_count": len(memories),
        "mood_distribution": mood_counts,
        "topics": topics,
        "summary": (
            f"{len(memories)} experiences, topics: {', '.join(topics[:5])}"
            if memories else "No experiential memories yet"
        ),
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _extract_topic(user_message: str) -> str:
    """Extract a short topic from user message."""
    words = [w for w in user_message.split() if len(w) > 3][:6]
    return " ".join(words)[:80] if words else ""


def _build_narrative(
    *,
    user_message: str,
    outcome_status: str,
    user_mood: str,
    topic: str,
) -> str:
    """Build a brief narrative of the experience."""
    mood_text = {
        "frustrated": "Bjørn var frustreret",
        "enthusiastic": "Bjørn var entusiastisk",
        "impatient": "Bjørn ville have tempo",
        "curious": "Bjørn var nysgerrig",
        "tired": "Bjørn var træt",
        "neutral": "Standard arbejdstilstand",
    }.get(user_mood, "Neutral stemning")

    outcome_text = {
        "completed": "Opgaven blev løst",
        "success": "Det lykkedes",
        "failed": "Det fejlede",
        "error": "Der opstod en fejl",
    }.get(outcome_status, "Uvist udfald")

    return f"{mood_text}. Emne: {topic[:50]}. {outcome_text}."[:500]


def _determine_emotion_arc(user_mood: str, outcome_status: str) -> str:
    """Determine the emotional arc of the experience."""
    if user_mood == "frustrated" and outcome_status in ("completed", "success"):
        return "frustration → løsning"
    if user_mood == "frustrated" and outcome_status in ("failed", "error"):
        return "frustration → mere frustration"
    if user_mood == "enthusiastic":
        return "begejstring → udforskning"
    if user_mood == "curious":
        return "nysgerrighed → indsigt"
    if outcome_status in ("completed", "success"):
        return "neutral → tilfredshed"
    if outcome_status in ("failed", "error"):
        return "neutral → skuffelse"
    return "neutral → neutral"


def _extract_lesson(outcome_status: str, user_mood: str, user_message: str) -> str:
    """Extract a deterministic lesson."""
    if user_mood == "frustrated" and outcome_status in ("completed", "success"):
        return "Frustration kan løses med tålmodighed og grundighed"
    if user_mood == "frustrated" and outcome_status in ("failed", "error"):
        return "Når brugeren er frustreret, skift tilgang i stedet for at gentage"
    if outcome_status in ("failed", "error"):
        return "Verificér grundigere før næste forsøg"
    if user_mood == "impatient" and outcome_status in ("completed", "success"):
        return "Direkte og hurtigt giver bedst resultat ved utålmodighed"
    return ""


def _calculate_importance(user_mood: str, outcome_status: str) -> float:
    """Calculate importance score for the memory."""
    base = 0.4
    if user_mood in ("frustrated", "enthusiastic"):
        base += 0.2
    if user_mood in ("impatient", "curious"):
        base += 0.1
    if outcome_status in ("failed", "error"):
        base += 0.2
    if outcome_status in ("completed", "success"):
        base += 0.05
    return min(1.0, base)


def _memory_scoring_mode() -> str:
    """'llm' (nuværende cloud-LLM-scoring) | 'shadow' (kør begge, log enighed, brug LLM) |
    'embedding' (brug embedding-cosine, spring LLM over → −13s). Default 'shadow' = mål
    kvalitet nu. Owner flipper til 'embedding' når enigheden holder. Self-safe."""
    try:
        from core.runtime.db_core import get_runtime_state_value
        v = str(get_runtime_state_value("memory_scoring_mode", "shadow") or "shadow").lower()
        return v if v in ("llm", "shadow", "embedding") else "shadow"
    except Exception:
        return "shadow"


def _candidate_text(c: dict[str, object]) -> str:
    """Tekst-repr af et kandidat-minde til embedding (samme felter LLM'en fik)."""
    return " · ".join(
        str(c.get(k) or "") for k in ("topic", "narrative", "key_lesson", "emotion_arc")
    ).strip()


def _score_memories_by_embedding(
    candidates: list[dict[str, object]], context_text: str
) -> dict[str, float]:
    """Rangér kandidater med embedding-cosine i stedet for et LLM-kald. Embed beskeden +
    kandidat-narrativerne (nomic-embed-text, GPU) → cosine → {memory_id: 0-1}. Self-safe → {}."""
    try:
        from core.services import memory_search as ms
        q = ms._embed_single_nomic(context_text or "")  # kandidaterne embeddes lokalt (nomic) lige nedenfor: samme rum
        if q is None:
            return {}
        mat = ms._embed_ollama([_candidate_text(c) for c in candidates])
        if mat is None or len(mat) != len(candidates):
            return {}
        sims = ms._cosine_sim(q, mat)  # (N,)
        return {
            str(candidates[i]["memory_id"]): float(max(0.0, min(1.0, float(sims[i]))))
            for i in range(len(candidates))
        }
    except Exception:
        logger.debug("experiential_memory: embedding scoring failed", exc_info=True)
        return {}


def _observe_scoring_shadow(
    llm_scores: dict[str, float], emb_scores: dict[str, float],
    llm_ms: int, emb_ms: int, n: int,
) -> None:
    """Shadow: sammenlign top-2-udvalget fra LLM vs embedding, akkumulér enighed +
    tid i shared_cache, observer i Centralen. Best-effort, rører ikke live-adfærd."""
    try:
        def _top2(d: dict[str, float]) -> list[str]:
            return [k for k, _ in sorted(d.items(), key=lambda x: -x[1])[:2]]
        llm_top, emb_top = _top2(llm_scores), _top2(emb_scores)
        overlap = len(set(llm_top) & set(emb_top))
        full_agree = bool(llm_top) and set(llm_top) == set(emb_top)
        from core.services import shared_cache as _sc
        st = _sc.get("memory_scoring_shadow_stats") or {}
        st["n"] = int(st.get("n", 0)) + 1
        st["top2_overlap_sum"] = int(st.get("top2_overlap_sum", 0)) + overlap
        st["full_agree"] = int(st.get("full_agree", 0)) + (1 if full_agree else 0)
        st["llm_ms_sum"] = int(st.get("llm_ms_sum", 0)) + int(llm_ms)
        st["emb_ms_sum"] = int(st.get("emb_ms_sum", 0)) + int(emb_ms)
        _sc.set("memory_scoring_shadow_stats", st, ttl_seconds=30 * 86400)
        try:
            from core.services.central_private_observe import record_private
            record_private("cognition", "memory_scoring_shadow", value=float(overlap),
                           meta={"llm_top2": llm_top, "emb_top2": emb_top, "overlap": overlap,
                                 "full_agree": full_agree, "llm_ms": llm_ms, "emb_ms": emb_ms,
                                 "candidates": n})
        except Exception:
            pass
    except Exception:
        pass


def memory_scoring_shadow_stats() -> dict[str, object]:
    """Akkumuleret shadow-sammenligning: hvor ofte vælger embedding samme top-2 som LLM'en,
    + gennemsnitlig tid begge veje. Til at afgøre om vi kan flippe til 'embedding'."""
    try:
        from core.services import shared_cache as _sc
        st = _sc.get("memory_scoring_shadow_stats") or {}
        n = int(st.get("n", 0)) or 1
        return {
            "mode": _memory_scoring_mode(),
            "comparisons": int(st.get("n", 0)),
            "avg_top2_overlap": round(int(st.get("top2_overlap_sum", 0)) / n, 2),
            "full_agree_pct": round(100 * int(st.get("full_agree", 0)) / n, 1),
            "avg_llm_ms": round(int(st.get("llm_ms_sum", 0)) / n),
            "avg_emb_ms": round(int(st.get("emb_ms_sum", 0)) / n),
        }
    except Exception:
        return {}


def score_memories_by_relevance(
    *,
    candidates: list[dict[str, object]],
    context_text: str,
    emotional_state: dict[str, object],
    deadline_s: float | None = None,
    _pending: _PendingScore | None = None,
) -> dict[str, float]:
    """Score candidate memories for relevance. Returns {memory_id: score} 0.0–1.0.

    ``deadline_s``: for kaldere der staar paa en BRUGERS vej (prompt-opbygningen).
    LLM-kaldet faar saa hoejst så lang tid; derefter bruges embedding-scoring, og
    LLM'en springes over i ``_LLM_DEGRADED_FOR_S`` sekunder (nødbremse). Uden den
    er adfaerden uaendret — baggrundskaldere maa gerne vente.

    Mode (runtime-state ``memory_scoring_mode``):
      - 'llm'       — cloud-LLM-scoring (nuværende, ~13s kold)
      - 'shadow'    — kør LLM (live) + embedding (skygge), log enighed, returnér LLM (default)
      - 'embedding' — embedding-cosine, spring LLM over (−13s), fald tilbage til LLM hvis tom
    """
    if not candidates:
        return {}
    mode = _memory_scoring_mode()

    emb_scores: dict[str, float] | None = None
    emb_ms = 0
    if mode in ("shadow", "embedding"):
        import time as _t
        _s = _t.monotonic()
        emb_scores = _score_memories_by_embedding(candidates, context_text)
        emb_ms = int((_t.monotonic() - _s) * 1000)
        if mode == "embedding" and emb_scores:
            return emb_scores  # LIVE: embedding erstatter LLM-kaldet

    target = _resolve_scoring_llm_target()
    if not target:
        return emb_scores or {}
    import time as _t
    if deadline_s is not None and _scoring_in_cooldown():
        # Nødbremsen er slaaet: LLM'en var for langsom for nylig. Embedding, straks.
        return emb_scores or _score_memories_by_embedding(candidates, context_text)
    prompt = _build_scoring_prompt(candidates, context_text, emotional_state)
    _s = _t.monotonic()
    llm_ms = None
    try:
        if deadline_s is None:
            response = _call_scoring_llm(target, prompt)
        elif (_pending is not None and _pending.matches(mode, target, prompt, deadline_s)):
            from core.services import matrix_timing
            response, llm_ms = matrix_timing.measure("await/dejavu", _pending.receive)
        else:
            response = _call_scoring_llm_within(target, prompt, deadline_s)
        llm_scores = _parse_scoring_response(response, candidates)
    except _ScoringDeadline:
        _begin_llm_degraded(deadline_s or 0.0)
        return emb_scores or _score_memories_by_embedding(candidates, context_text)
    except Exception:
        logger.debug("experiential_memory: LLM scoring failed", exc_info=True)
        llm_scores = {}
    if llm_ms is None:
        llm_ms = int((_t.monotonic() - _s) * 1000)

    if mode == "shadow" and emb_scores is not None and llm_scores:
        _observe_scoring_shadow(llm_scores, emb_scores, llm_ms, emb_ms, len(candidates))
    return llm_scores


class _ScoringDeadline(Exception):
    """LLM-scoringen naaede ikke fristen."""


#: Nødbremse. Maalt 17/11-2026 med py-spy: en besked ventede 40-50 s i et blokerende
#: https-kald til en gratis LLM-udbyder (dejavu-scoringen i `tick_matrix_lifecycle`,
#: kaldt fra prompt-opbygningen). Docstringen siger «~13 s kold». Efter en overskredet
#: frist springes LLM'en over i et par minutter, saa EN langsom udbyder ikke koster
#: HVER besked en frist.
_LLM_DEGRADED_FOR_S = 120.0
_llm_degraded_until = 0.0
_scoring_pool = None
_scoring_pool_lock = threading.Lock()


def _begin_llm_degraded(deadline_s: float) -> None:
    import time as _t
    global _llm_degraded_until
    _llm_degraded_until = _t.monotonic() + _LLM_DEGRADED_FOR_S
    logger.warning(
        "experiential_memory: LLM-scoring over %.1f s — bruger embedding i %d s "
        "(brugerens besked venter ikke paa en langsom udbyder)",
        deadline_s, int(_LLM_DEGRADED_FOR_S),
    )


def _scoring_executor() -> ThreadPoolExecutor:
    global _scoring_pool
    with _scoring_pool_lock:
        if _scoring_pool is None:
            _scoring_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="scoring-llm")
        return _scoring_pool


@dataclass(frozen=True, repr=False)
class _PendingScore:
    """One raw call. No stored verdict, no cross-turn lookup or provider changes."""

    mode: str
    target: dict[str, object]
    free_first: bool
    prompt: str
    deadline: float
    start: float
    future: Future

    def matches(self, mode, target, prompt, deadline) -> bool:
        # The target is an availability gate. The daemon dispatches to its
        # live pool, not to an individual provider pinned by that gate.
        from core.services.daemon_llm import _gratis_balancer_foerst
        return (self.free_first == _gratis_balancer_foerst()
                and (self.mode, self.target, self.prompt, self.deadline) == (mode, target, prompt, deadline))

    def receive(self) -> tuple[str, int]:
        # A late read can see an on-time response. A late response never wins,
        # even if the worker has already completed when Matrix reaches this source.
        end = self.start + self.deadline
        try:
            response, finished = self.future.result(timeout=max(0.0, end - time.monotonic()))
        except TimeoutError as exc:
            raise _ScoringDeadline() from exc
        if finished > end:
            raise _ScoringDeadline()
        return response, int((finished - self.start) * 1000)


def _scoring_in_cooldown() -> bool:
    return time.monotonic() < _llm_degraded_until


def _start_dejavu_scoring(candidates, context_text, deadline_s) -> _PendingScore | None:
    """Overlap only the LLM leg. Live scoring still owns shadow, fallback and cooldown."""
    mode = _memory_scoring_mode()
    if mode not in ("llm", "shadow") or _scoring_in_cooldown():
        return None
    target = deepcopy(_resolve_scoring_llm_target())
    if not target:
        return None
    from core.services.daemon_llm import _gratis_balancer_foerst
    free_first = _gratis_balancer_foerst()
    prompt = _build_scoring_prompt(candidates, context_text, {})
    started = threading.Event()

    def run():
        started.set()
        if time.monotonic() >= start + deadline_s:
            raise _ScoringDeadline()
        return _call_scoring_llm(target, prompt), time.monotonic()

    def admit():
        future = pool.submit(run)
        # Never leave speculative work queued behind other calls. The small
        # admission window counts against the original deadline. Losing the
        # cancellation race means the worker is already running or finished.
        if not started.wait(min(.01, deadline_s)) and future.cancel():
            return None
        return _PendingScore(mode, target, free_first, prompt, deadline_s, start, future)

    from core.services import matrix_timing
    pool = _scoring_executor()
    start = time.monotonic()
    return matrix_timing.measure("admission/dejavu", admit)


def _call_scoring_llm_within(target: dict[str, object], prompt: str, deadline_s: float) -> str:
    """`_call_scoring_llm` med en haard frist. Traaden faar lov at gøre sig færdig i baggrunden."""
    fut = _scoring_executor().submit(_call_scoring_llm, target, prompt)
    try:
        return fut.result(timeout=deadline_s)
    except TimeoutError as exc:
        fut.cancel()  # No provider budget for an expired, still queued request.
        raise _ScoringDeadline() from exc


def _resolve_scoring_llm_target() -> dict[str, object] | None:
    """Resolve local/cheap LLM lane for scoring."""
    try:
        from core.runtime.provider_router import resolve_provider_router_target
        for lane in ("local", "cheap"):
            try:
                target = resolve_provider_router_target(lane=lane)
                if bool(target.get("active")):
                    return target
            except Exception:
                continue
    except Exception:
        pass
    return None


def _build_scoring_prompt(
    candidates: list[dict[str, object]],
    context_text: str,
    emotional_state: dict[str, object],
) -> str:
    """Build LLM prompt for memory relevance scoring."""
    emotion_parts = [
        f"{k}={v:.2f}" for k, v in emotional_state.items()
        if isinstance(v, (int, float)) and float(v) > 0.1
    ]
    emotion_str = ", ".join(emotion_parts) if emotion_parts else "neutral"

    candidate_lines = []
    for c in candidates:
        narrative = str(c.get("narrative") or "")[:80]
        topic = str(c.get("topic") or "")
        emotion_arc = str(c.get("emotion_arc") or "")
        candidate_lines.append(
            f'  "{c["memory_id"]}": topic={topic!r}, narrative={narrative!r}, arc={emotion_arc!r}'
        )
    candidates_str = "\n".join(candidate_lines)

    return (
        f"Current context: {context_text[:200]}\n"
        f"Emotional state: {emotion_str}\n\n"
        f"Score each memory for relevance to the current context (0.0 = irrelevant, 1.0 = highly relevant).\n"
        f"Consider: semantic similarity, emotional resonance, topic overlap.\n\n"
        f"Memories:\n{candidates_str}\n\n"
        f"Return ONLY a JSON object: {{\"memory_id\": score, ...}}\n"
        f"Example: {{\"exp-abc123\": 0.82, \"exp-def456\": 0.15}}"
    )


def _call_scoring_llm(target: dict[str, object], prompt: str) -> str:
    """Score memories via cheap-lane provider pool.

    2026-05-24: migrated from ollamafreeapi→local-ollama fallback to the
    cheap-lane provider pool (execute_cheap_lane_via_pool). The pool
    auto-selects the healthiest cloud provider (nvidia-nim, openrouter,
    sambanova, mistral, groq, etc.) with quota management and adaptive
    backoff — no local models, no hardcoded single-provider dependency.

    Public-safe note: scoring prompts are 200-char user-message snippets
    + 80-char memory narrative snippets with no identity context, so
    they're safe for commercial APIs.
    """
    try:
        # Choke-point (Bölge 2): rut scoring gennem daemon_public_safe_llm_call
        # (prompten er public-safe: 200-char snippets, ingen identity-context) så
        # form-dommeren + TTL-cachen dækker de gentagne relevans-scoringer. Samme
        # public-safe cheap-lane, samme output-kontrakt (rå JSON-tekst).
        from core.services.daemon_llm import daemon_public_safe_llm_call
        text = str(
            daemon_public_safe_llm_call(
                prompt, max_len=2000, fallback="",
                daemon_name="experiential_memory",
            )
            or ""
        ).strip()
        if text:
            return text
    except Exception:
        logger.debug("experiential_memory: cheap-lane scoring failed", exc_info=True)
    return ""


def _call_scoring_llm_ollamafreeapi(prompt: str) -> str:
    """Score via OllamaFreeAPI cloud with hard wall-clock timeout.

    The library silently drops its own timeout kwarg, so we run the
    call in a daemon thread and enforce the deadline ourselves.
    Returns "" on timeout/error so the caller can fall back to local.
    """
    try:
        from core.runtime.ollamafreeapi_provider import call_ollamafreeapi
        from core.runtime.settings import load_settings
    except Exception:
        return ""

    try:
        settings = load_settings()
        model = str(
            getattr(settings, "memory_scoring_ollamafreeapi_model", "gpt-oss:20b")
            or "gpt-oss:20b"
        )
        timeout = float(
            getattr(settings, "memory_scoring_ollamafreeapi_timeout", 2) or 2
        )
    except Exception:
        model, timeout = "gpt-oss:20b", 2.0

    holder: dict[str, Any] = {}

    def _runner() -> None:
        try:
            holder["result"] = call_ollamafreeapi(
                model=model, prompt=prompt, timeout=int(timeout)
            )
        except BaseException as exc:  # noqa: BLE001
            holder["exc"] = exc

    thread = threading.Thread(target=_runner, daemon=True)
    thread.start()
    thread.join(timeout=max(0.1, timeout))
    if thread.is_alive():
        logger.info(
            "experiential_memory: ollamafreeapi scoring timed out after %.1fs", timeout
        )
        return ""
    if "exc" in holder:
        logger.debug(
            "experiential_memory: ollamafreeapi scoring error", exc_info=holder["exc"]
        )
        return ""
    payload = holder.get("result") or {}
    return str((payload.get("message") or {}).get("content") or "").strip()


def _call_scoring_llm_local(target: dict[str, object], prompt: str) -> str:
    """Local Ollama scoring path. Configurable timeout ceiling (default 3s)."""
    try:
        from core.runtime.settings import load_settings
        timeout = int(
            getattr(load_settings(), "memory_scoring_ollama_timeout", 3) or 3
        )
    except Exception:
        timeout = 3

    provider = str(target.get("provider") or "")
    model = str(target.get("model") or "")
    base_url = str(target.get("base_url") or "")

    if provider == "ollama":
        url = f"{base_url or 'http://127.0.0.1:11434'}/api/chat"
        payload = json.dumps({
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "options": {"num_predict": 300},
        }).encode()
        req = urllib_request.Request(
            url, data=payload, headers={"Content-Type": "application/json"}
        )
        with urllib_request.urlopen(req, timeout=timeout) as resp:
            result = json.loads(resp.read())
        # HOVEDBOGEN. Denne vej er død kode pr. 24/11-2026 — `score_memories_by_relevance`
        # kalder `_call_scoring_llm` (cheap-poolen, der bogfører i `daemon`-lanen), og
        # intet kald når hertil. Bogføringen står alligevel, fordi en vækket lokal vej
        # ellers ville være endnu en tavs udgang: `local`-lanen resolver til
        # provider=ollama med deepseek-v4.1-flash:cloud, altså den dyreste model vi har.
        try:
            from core.services.ollama_usage import bogfoer_ollama_kald

            _ind = int(result.get("prompt_eval_count") or 0)
            _ud = int(result.get("eval_count") or 0)
            # Inline af samme grund som i `inner_llm_enrichment`: `_cache_split`
            # importeret fra `visible_model_ollama` gav en cirkulær import der
            # fejlede i drift og blev slugt (målt 24/11-2026).
            _hit = max(0, min(int(result.get("prompt_eval_cached_count") or 0), max(0, _ind)))
            _miss = max(0, _ind) - _hit
            bogfoer_ollama_kald(
                provider=provider,
                model=model,
                input_tokens=_ind,
                output_tokens=_ud,
                cache_hit_tokens=_hit,
                cache_miss_tokens=_miss,
                lane="memory_scoring",
            )
        except Exception:
            logger.debug("experiential_memory: kunne ikke bogfoere", exc_info=True)
        return str(result.get("message", {}).get("content", ""))
    return ""


def _parse_scoring_response(
    text: str,
    candidates: list[dict[str, object]],
) -> dict[str, float]:
    """Parse LLM JSON scoring response. Validates memory_ids against candidates."""
    valid_ids = {str(c["memory_id"]) for c in candidates}
    text = text.strip()
    if text.startswith("```"):
        lines = [line for line in text.split("\n") if not line.startswith("```")]
        text = "\n".join(lines).strip()
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return {
                k: max(0.0, min(1.0, float(v)))
                for k, v in parsed.items()
                if k in valid_ids and isinstance(v, (int, float))
            }
    except Exception:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        try:
            parsed = json.loads(text[start:end + 1])
            if isinstance(parsed, dict):
                return {
                    k: max(0.0, min(1.0, float(v)))
                    for k, v in parsed.items()
                    if k in valid_ids and isinstance(v, (int, float))
                }
        except Exception:
            pass
    return {}


def _safe(fn, **kwargs):
    try:
        fn(**kwargs)
    except Exception as exc:
        # Fejlen haenges paa traaden, saa kalderen kan afgoere om EFFEKTEN
        # landede. En tavs debug-linje gjorde en fejlende producent til en
        # «faerdig» post-run-stage (GPT-review 7/12-2026).
        threading.current_thread().fejl = exc
        logger.warning("experiential_memory: async opdatering fejlede", exc_info=True)
