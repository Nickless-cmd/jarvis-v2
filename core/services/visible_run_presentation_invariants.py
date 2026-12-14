"""Presentation leak checks, kept separate from visible-run orchestration."""
from __future__ import annotations

import logging
import re

from core.services.provider_error_guard import looks_like_protocol_leak

logger = logging.getLogger(__name__)


class PresentationInvariantError(RuntimeError):
    """Raised when user-visible text contains internal runtime markers.

    Internal runtime artifacts — tool-result markers like ``[search_memory]:``,
    completion placeholders like ``[Completed: foo]`` — must never leak into
    the visible chat stream or persisted assistant messages. This exception
    exists so regressions fail loudly rather than silently polluting user UX.
    """


_PRESENTATION_INVARIANT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^\s*\[Completed(?:[:\]]|$)"),
    # [tool_name]: ... at start of message (bare or wrapped in (...))
    re.compile(r"^\s*[\(\[]?\s*\[[a-z_][a-z0-9_]*\]\s*:", re.IGNORECASE),
)

# Tool-call signature anywhere in the text — e.g. "([send_webchat_message]: {"
# or "[send_mail]: {". A literal `[name]: {` followed by JSON-ish payload is
# never legitimate user-visible content; it's the model emitting a tool call
# as prose instead of a structured tool_calls field.
_TOOL_CALL_LEAK_PATTERN = re.compile(
    r"\[[a-z_][a-z0-9_]*\]\s*:\s*\{",
    re.IGNORECASE,
)

#: Protokol-token-lækage (målt 3/11-2026, se `provider_error_guard`): en model
#: skrev sine værktøjskald som RÅ TEKST i sit eget token-format, og 536 tegn
#: token-skov gik direkte i chatten. `_TOOL_CALL_LEAK_PATTERN` ovenfor leder efter
#: `[navn]: {` og var blind for `<]minimax[>` og `[<tool_call>{`.
#:
#: Detektoren bor nu i `provider_error_guard.looks_like_protocol_leak`, fordi
#: failover-kæden skal bruge PRÆCIS samme dom — og den kan ikke importere denne
#: fil, som selv importerer fallback-modulet. Én definition, to brugere.


def _assert_presentation_invariant(text: str) -> None:
    stripped = (text or "").lstrip()
    if not stripped:
        return
    for pattern in _PRESENTATION_INVARIANT_PATTERNS:
        if pattern.match(stripped):
            logger.warning(
                "presentation-invariant-leak kind=marker preview=%r",
                stripped[:120],
            )
            raise PresentationInvariantError(
                f"internal runtime marker leaked into user-visible text: "
                f"{stripped[:80]!r}"
            )
    if _TOOL_CALL_LEAK_PATTERN.search(stripped):
        logger.warning(
            "presentation-invariant-leak kind=tool-call-as-prose preview=%r",
            stripped[:200],
        )
        raise PresentationInvariantError(
            f"tool-call emitted as prose instead of structured tool_calls: "
            f"{stripped[:120]!r}"
        )
    # Protokol-token-lækage (3/11-2026). Detektoren bor i provider_error_guard,
    # så failover-kæden bruger PRÆCIS samme dom uden at importere denne fil.
    if looks_like_protocol_leak(stripped):
        logger.warning(
            "presentation-invariant-leak kind=protokol-token preview=%r",
            stripped[:200],
        )
        raise PresentationInvariantError(
            f"model protocol tokens leaked into user-visible text: "
            f"{stripped[:120]!r}"
        )
