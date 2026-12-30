"""Cognitive-frame cache + attention-budget selection for prompts.

Udskilt fra core/services/prompt_contract.py (Boy Scout-split, ren
kode-flytning, 0 logik-ændring). Re-importeret i prompt_contract under de
oprindelige navne, så orchestratoren + eksterne call-sites
(invalidate_cognitive_frame_cache, get_last_attention_traces) + tests'
monkeypatch/direkte-mutation af prompt_contract.<navn> fortsat virker.

Modulet ejer den delte mutable state (_frame_cache*, _last_attention_traces).
Fordi navnene re-importeres i prompt_contract peger begge moduler på SAMME
objekter — dict-mutation (tests' pc._last_attention_traces[p]=..) rammer stadig
den dict get_last_attention_traces læser. Kun ren flytning.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from core.services import frame_timing

if TYPE_CHECKING:
    from core.services.attention_budget import AttentionTrace


_FRAME_CACHE_TTL = 180.0  # 3 min — matches rule_conclusions
_frame_cache: dict[tuple[str, str, str], tuple[float, str | None]] = {}
_frame_cache_at: float = 0.0
_frame_cache_lock = None  # threading.Lock, lazy init


def invalidate_cognitive_frame_cache() -> None:
    """Force next call to rebuild. For tests + heartbeat-driven refresh."""
    global _frame_cache_at
    _frame_cache.clear()
    _frame_cache_at = 0.0


@frame_timing.worker("full")
def _cognitive_frame_section() -> str | None:
    """Rammen til prompten. Chat B+: uden «Question gate»-linjen når ingen godkendelse venter.

    Selve (cachede) bygningen er uændret i ``_cognitive_frame_section_cached``;
    filteret er en no-op for alle scopes undtagen chat.
    """
    from core.services.chat_question_policy import filter_cognitive_frame

    return filter_cognitive_frame(_cognitive_frame_section_cached())


def _cognitive_frame_section_cached() -> str | None:
    """Build a compact cognitive frame section for prompt inclusion.

    Cached per explicit user/workspace for _FRAME_CACHE_TTL (180s).
    build_cognitive_frame() runs 30+
    sequential _safe_*() DB queries which contributes ~3-6s to assembly.
    Frame state changes slowly (mode, salience, affordances) — 3-min stale
    is acceptable in visible chat.

    Perf-fix 2026-05-12: identified via per-section instrumentation.
    """
    global _frame_cache_at, _frame_cache_lock
    from core.identity.workspace_context import current_user_id, current_workspace_name

    user_id = str(current_user_id() or "").strip()
    workspace = str(current_workspace_name() or "").strip()
    if not user_id or not workspace:
        return None  # Unknown principal cannot reuse or build a private frame.
    from core.services.prompt_owner_cache_epoch import owner_prompt_cache_epoch

    epoch = owner_prompt_cache_epoch(user_id)
    if epoch is None:
        return None  # An unreadable invalidation epoch cannot reuse a private frame.
    key = (user_id, workspace, epoch)
    import time as _t_mod
    if _frame_cache_lock is None:
        import threading
        _frame_cache_lock = threading.Lock()

    now = _t_mod.monotonic()
    entry = _frame_cache.get(key)
    if entry is not None and (now - entry[0]) < _FRAME_CACHE_TTL:
        frame_timing.outer("hit")
        return entry[1]

    lock_start = frame_timing.before_lock()
    with _frame_cache_lock:
        frame_timing.acquired(lock_start)
        now = _t_mod.monotonic()
        entry = _frame_cache.get(key)
        if entry is not None and (now - entry[0]) < _FRAME_CACHE_TTL:
            frame_timing.outer("hit_after_lock")
            return entry[1]
        frame_timing.outer("miss")
        try:
            from core.services.runtime_cognitive_conductor import (
                build_cognitive_frame_prompt_section,
            )
            value = build_cognitive_frame_prompt_section()
        except Exception:
            value = None
        if len(_frame_cache) >= 128 and key not in _frame_cache:
            oldest = min(_frame_cache, key=lambda item: _frame_cache[item][0])
            _frame_cache.pop(oldest, None)
        _frame_cache[key] = (now, value)
        _frame_cache_at = now
        return value


@frame_timing.worker("micro")
def _micro_cognitive_frame_section() -> str | None:
    """Build a micro cognitive frame for compact visible prompts (~150 chars)."""
    try:
        from core.services.attention_budget import (
            build_micro_cognitive_frame,
        )

        return build_micro_cognitive_frame()
    except Exception:
        return None


# Module-level store for latest attention traces (MC observability)
_last_attention_traces: dict[str, object] = {}


def get_last_attention_traces() -> dict[str, dict[str, object]]:
    """Return the last attention trace summaries for each prompt path.

    Used by Mission Control to expose the actual runtime selection truth.
    """
    result: dict[str, dict[str, object]] = {}
    for profile, trace in _last_attention_traces.items():
        try:
            result[profile] = trace.summary()
        except Exception:
            result[profile] = {"profile": profile, "error": "trace-unavailable"}
    return result


def _run_budget_selection(
    *,
    profile: str,
    sections: dict[str, str | None],
) -> tuple[dict[str, str | None], "AttentionTrace"]:
    """Run budget-controlled section selection.

    Returns (selected_sections, trace).
    Falls back to passthrough if budget module is unavailable.
    """
    try:
        from core.services.attention_budget import (
            get_attention_budget,
            select_sections_under_budget,
        )

        budget = get_attention_budget(profile)
        selected, trace = select_sections_under_budget(budget=budget, sections=sections)
        trace.authority_mode = "budgeted"
    except Exception as exc:
        # Fallback: include everything as-is, no budget enforcement
        from core.services.attention_budget import (
            AttentionTrace,
            SectionResult,
        )

        trace = AttentionTrace(
            profile=profile,
            total_char_target=0,
            authority_mode="fallback_passthrough",
            fallback_reason=f"{type(exc).__name__}: {exc}",
        )
        for name, content in sections.items():
            trace.sections.append(
                SectionResult(
                    name=name,
                    included=content is not None and bool(content),
                    chars_used=len(content) if content else 0,
                    omission_reason="budget-fallback" if not content else "",
                )
            )
            trace.total_chars_used += len(content) if content else 0
        selected = sections

    from core.services.prompt_sections.visible_prefix_budget import restore_prefix
    selected = restore_prefix(profile, sections, selected, trace)
    _last_attention_traces[profile] = trace
    return selected, trace
