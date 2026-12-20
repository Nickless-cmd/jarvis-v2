"""Keep real mid-flight user steers distinct from runtime turn notices."""
from __future__ import annotations

from typing import Any

from core.services.visible_followup_events import ToolExchange


_STOP_WORDS = frozenset({"stop", "stop.", "cancel", "afbryd", "abort", "stop nu"})


def append_real_user_steers(
    exchanges: list[ToolExchange], steers: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], bool]:
    """Gem ægte klient-styringer i historikken til den næste modelrunde.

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


def exchanges_for_model_step(exchanges: list[ToolExchange]) -> list[ToolExchange]:
    """Send kun styringer efter den seneste assistentrunde.

    Historikken og checkpoints bevarer alle styringer. Provider-requesten
    medtager de nye styringer, indtil modellen har produceret en ny exchange.
    """
    from dataclasses import replace

    pending_start = len(exchanges)
    while pending_start:
        exchange = exchanges[pending_start - 1]
        if not exchange.user_message or exchange.text or exchange.tool_calls or exchange.results:
            break
        pending_start -= 1
    history = []
    for exchange in exchanges[:pending_start]:
        if not exchange.user_message:
            history.append(exchange)
        elif exchange.text or exchange.tool_calls or exchange.results:
            history.append(replace(exchange, user_message=""))
    return history + exchanges[pending_start:]
