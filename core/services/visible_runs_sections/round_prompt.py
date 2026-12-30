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


async def _round_prompt(base_messages, run, round_index, *, approval_snapshot=False):
    """Refresh the selected inbox once and measure the final round input."""
    before = [] if run.autonomous else _inbox_slots(base_messages)
    if not before:
        return _lean_snapshot(base_messages, run, round_index)
    started = time.monotonic()
    updated = base_messages
    if round_index >= 1 or approval_snapshot:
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
