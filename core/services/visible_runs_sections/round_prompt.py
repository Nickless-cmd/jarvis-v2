"""Freeze one prompt per tool round. Retries reuse it unchanged."""
from __future__ import annotations

import asyncio
import hashlib
import logging
import time

from core.services import inbox_prompt_section as formatter

_log = logging.getLogger("uvicorn.error")


def _read_inbox(actor, session_id):
    from core.services.inbox_prompt_assembly import rebuilding_for, _inbox_session
    from core.services.prompt_assembly_runtime import _VISIBLE_ASSEMBLY_ACTIVE

    token = _VISIBLE_ASSEMBLY_ACTIVE.set(True)
    try:
        with rebuilding_for(actor, session_id), _inbox_session():
            return formatter.inbox_prompt_section()
    finally:
        _VISIBLE_ASSEMBLY_ACTIVE.reset(token)


def _inbox_slots(messages):
    # Only the typed dynamic system slot can carry this projection. Never
    # search history, user text, tool output, or a previous turn for a match.
    if (len(messages) < 3 or messages[-1].get("role") != "user"
            or messages[-2].get("role") != "system"):
        return []
    original = messages[-2].get("content")
    if not isinstance(original, str) or formatter._INBOX_HEADING not in original:
        return []
    return [(i, block) for i, block in enumerate(original.split("\n\n"))
            if formatter.is_inbox_block(block)]


async def _refresh_inbox(messages, run, slots):
    original = messages[-2]["content"]
    blocks = original.split("\n\n")
    try:
        current = await asyncio.to_thread(_read_inbox, run.user_id, run.session_id)
    except Exception:
        current = formatter._unknown_notice("indbakke-projektionen fejlede")
    # Replace even on failure or verified emptiness. Never fall back to a
    # previously visible item after a role, session or source change.
    slot = slots[0][0]
    header = "[AWARENESS]\n" if blocks[slot].startswith("[AWARENESS]\n") else ""
    for i, _ in reversed(slots):
        del blocks[i]
    if current:
        blocks.insert(slot, header + current)
    updated = "\n\n".join(blocks)
    if updated == original:
        return messages
    result = messages.copy()
    if updated.strip():
        result[-2] = dict(messages[-2], content=updated)
    else:
        del result[-2]
    return result


def _read_guard(run, target):
    from core.services import hallucination_guard, visible_model
    from core.services.visible_runs_sections.prompt_scope import worker_scope, still_current

    with worker_scope(target, run.user_id, run.session_id, run.tool_scope) as valid:
        if not valid or visible_model._member_context_user_id():
            return None, "unverified"
        guard, reason, _, _ = hallucination_guard._build_guard(
            run.user_message, workspace=target.scope.workspace)
        if guard is not None and not still_current():
            return None, "revoked"
        return guard, reason


async def _guarded_messages(messages, run, target, *, round_number=0):
    """Read fresh evidence only for the original Desk owner. Keep the tool-free base untouched."""
    from core.services.visible_runs_sections.desk_timing import interactive_desk

    if (target is None or target.role != "owner" or not interactive_desk(run)
            or target.run_id != run.run_id or target.origin != run.origin
            or not messages or messages[0].get("role") != "system"
            or messages[-1].get("role") != "user"):
        return messages
    from core.services.cheap_provider_runtime import _OPENAI_COMPATIBLE_PROVIDERS
    if run.provider not in _OPENAI_COMPATIBLE_PROVIDERS and run.provider not in ("github-copilot", "openai-codex"):
        return messages

    started = time.monotonic()
    try:
        guard, reason = await asyncio.to_thread(_read_guard, run, target)
    except Exception:  # Fail closed for memory. Never reuse the previous evidence.
        guard, reason = None, "unavailable"
    result = messages
    if guard:
        # Keep the dynamic system tail adjacent to the current user, just as on the first pass.
        slot = len(messages) - 1
        if slot > 1 and messages[slot - 1].get("role") == "system":
            slot -= 1
        result = messages.copy()
        result.insert(slot, guard)
    try:
        _log.info("prompt-guard-round run_hash=%s round=%d ms=%.1f status=%s chars=%d",
                  hashlib.sha256(run.run_id.encode()).hexdigest()[:16], round_number,
                  (time.monotonic() - started) * 1000, reason, len(guard["content"]) if guard else 0)
    except Exception:  # No prompt content or error detail in telemetry.
        _log.debug("guard timing unavailable")
    return result


async def _round_prompt(base_messages, run, round_index, *, approval_snapshot=False, prompt_target=None):
    """Guard the final snapshot after inbox refresh and lean selection, once per round."""
    snapshot = await _inbox_snapshot(base_messages, run, round_index, approval_snapshot)
    return await _guarded_messages(snapshot, run, prompt_target, round_number=round_index + 1)


async def _inbox_snapshot(base_messages, run, round_index, approval_snapshot):
    """Refresh the selected inbox once and measure the final round input."""
    before = [] if run.autonomous else _inbox_slots(base_messages)
    if not before:
        return _lean_snapshot(base_messages, run, round_index)
    started = time.monotonic()
    updated = base_messages
    if round_index >= 1 or approval_snapshot:
        from core.services import inbox_timing
        with inbox_timing.refresh(run, round_index + 1):
            updated = await _refresh_inbox(base_messages, run, before)
    elapsed = (time.monotonic() - started) * 1000
    result = _lean_snapshot(updated, run, round_index)
    try:
        selected = _inbox_slots(updated) if updated is not base_messages else before
        expected = [block for _, block in selected]
        final = [block for _, block in _inbox_slots(result)]
        _log.info("prompt-inbox-round run_hash=%s round=%d ms=%.1f chars=%d changed=%d selected=%d retained=%d",
                  hashlib.sha256(run.run_id.encode()).hexdigest()[:16], round_index + 1,
                  elapsed, sum(map(len, final)), updated is not base_messages,
                  len(expected), bool(expected) and final == expected)
    except Exception:  # Telemetry cannot affect delivery.
        _log.debug("inbox round timing unavailable")
    return result


def _lean_snapshot(base_messages, run, _agentic_round):
    from core.services import visible_followup as _vf

    _round_base_messages = base_messages
    try:
        if _agentic_round >= 1 and _vf.agentic_lean_prompt_enabled():
            _lean_msgs, _lean_metrics = _vf.build_lean_base_messages(
                base_messages)
            _round_base_messages = _lean_msgs
            try:
                from core.services import followup_observer as _fu_lean
                _fu_lean.note_lean_prompt(
                    run.run_id, _agentic_round + 1,
                    provider=run.provider, model=run.model,
                    before_chars=int(_lean_metrics.get("before_chars") or 0),
                    after_chars=int(_lean_metrics.get("after_chars") or 0),
                    saved_tokens=int(_lean_metrics.get("saved_tokens") or 0),
                    applied=bool(_lean_metrics.get("changed")))
            except Exception:  # Observer failures must not roll back a completed prompt.
                pass
            # ... OG et VARIGT spor. `note_lean_prompt` gaar til
            # Centralens trace-sink, som er en ring-buffer i
            # hukommelsen med SSE-abonnenter. Den viser det live
            # og husker intet: da slankningen holdt op med at
            # virke midt i et run 28/9-2026 og kostede 120.704
            # tokens paa én runde, fandtes der bagefter INTET
            # spor af at den ikke havde skaaret. Aarsagen maatte
            # udledes af hale-laengden i cache-telemetrien.
            try:
                from core.services import central_timeseries as _cts_lean
                _cts_lean.record(
                    "context", "lean_prompt",
                    float(_lean_metrics.get("saved_tokens") or 0),
                    meta={"run_id": run.run_id,
                          "round": _agentic_round + 1,
                          "applied": bool(_lean_metrics.get("changed")),
                          "before_chars": int(_lean_metrics.get("before_chars") or 0),
                          "after_chars": int(_lean_metrics.get("after_chars") or 0)})
            except Exception:  # telemetri maa aldrig vaelte en tur
                pass
    except Exception:
        # Fail-open mod bloat — fald til full prompt, aldrig et brud.
        _round_base_messages = base_messages
    return _round_base_messages


def observe_base_prefix(run, base_messages):
    """Record the static prefix without altering the follow-up input."""
    # ── Cache-boundary drift observer (harness Part B, Mechanism A) ──
    # Zero prompt mutation: hash the STATIC system message (base_messages[0])
    # and flag same-shape byte drift that would silently bust prefix-caching.
    try:
        if base_messages:
            _sys_content = str(base_messages[0].get("content") or "")
            from core.services.cache_boundary_observer import observe_static_prefix
            observe_static_prefix(
                provider=getattr(run, "provider", "") or "",
                model=getattr(run, "model", "") or "",
                section_shape=(_sys_content.count("\n\n"),),
                static_prefix_sha=hashlib.sha256(_sys_content.encode("utf-8")).hexdigest(),
            )
    except Exception:
        _log.debug("prefix observation unavailable")
