"""Reversible prompt-layout policy for the visible chat and code lanes.

V2 moves stable, mode-specific contracts into the cacheable prefix and leaves
only current-turn material in the dynamic tail.  The switch is deliberately
centralised so an operator can restore the legacy layout without a code
rollback.
"""
from __future__ import annotations

import os


_ENV_NAME = "JARVIS_PROMPT_MODE_LAYOUT_V2"
_CONFIG_NAME = "prompt_mode_layout_v2_enabled"
_V3_ENV_NAME = "JARVIS_PROMPT_SCOPE_STABLE_BLOCKS_V3"
_V3_CONFIG_NAME = "prompt_scope_stable_blocks_v3_enabled"
_TRUTHY = frozenset(("1", "true", "yes", "on"))
_FALSY = frozenset(("0", "false", "no", "off"))


def mode_layout_v2_enabled() -> bool:
    """Return whether the cache-first mode layout is active.

    Environment wins over runtime config.  An unreadable config keeps the new
    default, while an explicitly malformed environment value falls through to
    config.  Setting either source to false is the operational kill switch.
    """
    raw = os.environ.get(_ENV_NAME)
    if raw is not None:
        value = raw.strip().lower()
        if value in _TRUTHY:
            return True
        if value in _FALSY:
            return False
    try:
        from core.runtime.settings import load_settings

        return bool(load_settings().extra.get(_CONFIG_NAME, True))
    except Exception:  # Config failure keeps the V2 default; the env kill switch still works.
        return True


def scope_stable_blocks_v3_enabled(*, scope: str | None = None) -> bool:
    """Route proven-stable blocks into the warmed chat/code prefix.

    V3 is independent and defaults off until an operator has measured and
    prewarmed both scope variants.  It cannot activate when V2 is disabled,
    so the existing kill switch still restores the complete legacy layout.
    """
    if not mode_layout_v2_enabled():
        return False
    if scope is None:
        try:
            from core.tools.tool_scoping import current_tool_scope

            scope = str(current_tool_scope() or "").strip().lower()
        except Exception:  # Unknown scope is never safe to move cache-late blocks from.
            return False
    if str(scope or "").strip().lower() not in {"chat", "code"}:
        return False
    raw = os.environ.get(_V3_ENV_NAME)
    if raw is not None:
        value = raw.strip().lower()
        if value in _TRUTHY:
            return True
        if value in _FALSY:
            return False
    try:
        from core.runtime.settings import load_settings

        return bool(load_settings().extra.get(_V3_CONFIG_NAME, False))
    except Exception:  # A new optimization stays off if its config cannot be proven.
        return False


# Chat Mode B+ (audit §6.2 D-klasse): værkstedsregler der er gyldige i Code men
# uden betydning i en samtale. Kun Chat-projektionen skjuler dem; kildefilen og
# Code-stien er uændrede. Genstart-reglen er bevidst IKKE med (genstart_vagt).
_CHAT_WORKSHOP_RULE_PREFIXES = (
    "**Desk + PWA er én kilde",
    "**Målefælder",
    "**Kilde-vagter:**",
    "**Logfiler:**",
    "**SQLite:**",
    "**Fejlretning:**",
    "**UI og frontend:**",
    "**To kopier:**",
    "**Delt flade:**",
    "**Søg før du skriver:**",
    "**Deploy:**",
    "**En række uden ÉN omkostnings-post",
    "**577 grønne tests",
    "**«Bare en visning»",
    "**`bash_session` og `operator_bash_session`",
    "**Mine proces-starter",
    "**`conda activate ai`**",
)


def _drop_workshop_rules_for_chat(text: str) -> str | None:
    def _workshop(line: str) -> bool:
        normalized = line.lstrip()
        if normalized.startswith("- "):
            normalized = normalized[2:].lstrip()
        return normalized.startswith(_CHAT_WORKSHOP_RULE_PREFIXES)

    kept = [line for line in text.splitlines() if not _workshop(line)]
    return "\n".join(kept).strip() or None


def filter_visible_rules(text: str | None, *, scope: str) -> str | None:
    """Keep universal rules in code mode and conversational rules in chat.

    This is routing, not deletion: the source file remains unchanged and the
    kill switch restores the exact legacy block.
    """
    if text and mode_layout_v2_enabled() and scope == "chat":
        return _drop_workshop_rules_for_chat(text)
    if not text or not mode_layout_v2_enabled() or scope != "code":
        return text
    chat_only_prefixes = (
        "**I don't end the conversation:**",
        "**Format:**",
        "**Silence and authenticity:**",
    )
    def _chat_only(line: str) -> bool:
        normalized = line.lstrip()
        if normalized.startswith("- "):
            normalized = normalized[2:].lstrip()
        return normalized.startswith(chat_only_prefixes)

    kept = [line for line in text.splitlines() if not _chat_only(line)]
    return "\n".join(kept).strip() or None


def recency_anchor(*, scope: str) -> str | None:
    """A short cache-late reminder; stable contracts live cache-first in V2."""
    if not mode_layout_v2_enabled():
        return None
    if scope == "chat":
        from core.services.code_answer_boundary import ANSWER_MARKER

        return (
            "[CHAT MODE — current turn] Read the user's intent and emotional "
            "temperature in this turn; apply the chat hierarchy and current style "
            "settings naturally without mentioning them.\n"
            f"[Answer presentation] Emit {ANSWER_MARKER} on its own line immediately "
            "before the first word of your answer, never before work commentary. "
            "This internal marker is stripped by the runtime. It marks answer start, "
            "not turn end; later tools and syntheses continue the same answer. "
            # 10/12-2026 (Bjørn): de fire kategorier skal holdes adskilt i BEGGE
            # modes. Kun chat-halen manglede dem, så den samme arbejdsplan blev
            # læst som et svar her men ikke i code mode.
            "Four things are not the same, and only the last opens the boundary: "
            "a WORK PLAN (what you intend to do), WORK STATUS (what you are doing "
            "now), a SYNTHESIS (a materially new finding), and the ANSWER "
            "(information that directly answers the user). A tool call is not a "
            "prerequisite for answering: the answer may begin before, during or "
            "after the work. "
            "A short conversational reply is also an answer; keep your natural voice. "
            # 22/12-2026: chat-ankeret manglede de tre klausuler code-ankeret har. Målt over 3 døgn havde 54 %
            # af chat-turene med værktøjer en eksplicit markør mod 63 % i code; uden markør kender runtimen først
            # svarets begyndelse ved `done`, og hovedet folder da sent. Samme ordlyd som `CODE_ANSWER_PRESENTATION`.
            "Emit the marker exactly once per turn. An opening acknowledgement, plan or "
            "promise to look something up is WORK, not the answer, and gets no marker. "
            "Do not postpone the marker to a final short summary after later tools; their "
            "syntheses continue the SAME answer. The marker is IRREVOCABLE: a second marker "
            "never corrects the first, so keep writing in the block you already opened."
        )
    if scope == "code":
        from core.services.prompt_sections.code_mode import CODE_ANSWER_PRESENTATION

        return (
            "[CODE MODE — current turn] Continue the requested work through a "
            "verified result; the cache-first code contract remains in force.\n"
            + CODE_ANSWER_PRESENTATION
        )
    return None


__all__ = [
    "filter_visible_rules",
    "mode_layout_v2_enabled",
    "recency_anchor",
    "scope_stable_blocks_v3_enabled",
]
