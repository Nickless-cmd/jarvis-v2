"""Keep real mid-flight user steers distinct from runtime turn notices."""
from __future__ import annotations

from typing import Any

from core.services.visible_followup_events import ToolExchange


_STOP_WORDS = frozenset({"stop", "stop.", "cancel", "afbryd", "abort", "stop nu"})


def append_real_user_steers(
    exchanges: list[ToolExchange], steers: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], bool]:
    """Læg ægte klient-styringer i HISTORIKKEN — ikke i halen.

    Bjørn 7/10-2026: «den skal bar ikk sende den samme i alle runder.. kun til
    næste runde». Halen genopbygges hver runde, så en styring dér blev gensendt
    som en frisk brugerbesked i hver eneste runde — modellen svarede den 12
    gange for én besked.

    Historikken vokser append-only. Her staar styringen ÉN gang, i sin naturlige
    position mellem runderne, og bliver en del af det cachelagrede praefiks fra
    naeste runde. DeepSeek-praefiks-cachen roeres derfor ikke — i modsaetning til
    halen, som genopbygges hver runde og altid er et cache-miss.

    Stopper ved en afbrydelses-styring: resten maa ikke naa frem.
    """
    accepted: list[dict[str, Any]] = []
    for steer in steers:
        content = str(steer.get("content") or "").strip()
        if not content:
            continue
        exchanges.append(
            ToolExchange(text="", tool_calls=[], results=[], user_message=content)
        )
        accepted.append({**steer, "content": content})
        if content.lower() in _STOP_WORDS:
            return accepted, True
    return accepted, False


def deliver_steers(exchanges, steers, run_id, round_number):
    """Project accepted input once into history and once into the client stream."""
    import logging
    from core.services.visible_run_wire import _sse

    accepted, stop = append_real_user_steers(exchanges, steers)
    frames = []
    for steer in accepted:
        content = steer["content"]
        frames.append(_sse("steer_received", {
            "type": "steer_received", "run_id": run_id,
            "content": content, "at": steer.get("at"),
        }))
        logging.getLogger(__name__).info(
            "agentic-steer run_id=%s round=%d injected=%d_chars",
            run_id, round_number, len(content),
        )
    return frames, stop


WAIT_SECONDS = 120
POLL_SECONDS = 0.4


def pending_question(run, rows) -> str:
    """Only pause on the actual successful tool, never on a text lookalike."""
    if run.autonomous or not run.session_id:
        return ""
    for row in reversed(rows or []):
        if row.get("tool_name") != "pause_and_ask":
            continue
        result = row.get("result")
        if (row.get("status") in ("asked", "ok", "completed") and isinstance(result, dict)
                and result.get("status") == "asked" and result.get("kind") == "pause_and_ask"
                and isinstance(result.get("question"), str)):
            return result["question"].strip()
        break
    return ""


async def wait_for_answer(run, controller, exchanges, round_number):
    """Emit heartbeats until one atomic drain, cancellation or deadline."""
    import asyncio
    import time
    from core.runtime.process_lifecycle import lukker_ned
    from core.services.visible_run_wire import _sse
    from core.services.visible_runs_sections import run_control_state, steer_queue

    key = run_control_state._visible_run_control_key(run.run_id)
    start = time.monotonic()
    heartbeat = start + 5
    deadline = start + WAIT_SECONDS
    while True:
        if controller.is_cancelled():
            yield "cancelled", None
            return
        if lukker_ned():
            yield "shutdown", None
            return
        status, rows = await asyncio.to_thread(
            steer_queue.poll, key, session=run.session_id, expire=time.monotonic() >= deadline,
        )
        if status == "answered":
            frames, stop = deliver_steers(exchanges, rows, run.run_id, round_number)
            for frame in frames:
                yield "received", frame
            yield ("stop" if stop else "answered"), None
            return
        if status != "waiting":
            yield status, None
            return
        now = time.monotonic()
        if now >= heartbeat:
            run_control_state.touch_active_visible_run(run.run_id)
            yield "heartbeat", _sse("heartbeat", {
                "type": "heartbeat", "run_id": run.run_id,
                "phase": "pause_and_ask", "elapsed_s": int(now - start),
            })
            heartbeat = now + 5
        await asyncio.sleep(min(POLL_SECONDS, max(0, deadline - now)))
