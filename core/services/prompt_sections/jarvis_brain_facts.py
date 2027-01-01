"""Auto-inject of relevant brain fakta into prompt awareness.

Embedding-search brain_index for top-K fakta matching the current user
message. Privacy-gated by session-derived visibility ceiling.

Spec: docs/superpowers/specs/2026-05-02-jarvis-brain-design.md sektion 5.2.
"""
from __future__ import annotations
import logging
import re
from datetime import datetime, timezone

from core.services.brain_search import recall_timing

logger = logging.getLogger("prompt_sections.jarvis_brain_facts")

# Indholdsløse hilsner/pleasantries (Jarvis-spec 2026-06-23 #3 runde 3): ved
# "godmorgen"/"hvordan har du det?" er der INTET at være relevant TIL — tom
# brain-sektion er bedre end 4 irrelevante fakta. Embeddings kan ikke skelne
# CheifOne fra Discord-Mikkel uden samtale-indhold, så vi skjuler hele sektionen.
_GREETING_PHRASES = (
    "hvordan har du det", "hvordan går det", "hvordan står det til", "hvordan kører det",
    "hvad så", "hvad nyt", "hvad laver du", "godmorgen", "god morgen", "godaften",
    "god aften", "godnat", "god nat", "goddag", "god dag", "good morning", "good evening",
    "how are you", "how is it going", "how's it going", "whats up", "what's up", "how do you do",
)
_GREETING_TOKENS = {
    "hej", "hejsa", "halløj", "halloj", "dav", "davs", "mojn", "yo", "hello", "hi", "hey",
    "heya", "jarvis", "du", "der", "min", "ven", "kammerat", "igen", "så", "godt", "tak",
    "og", "med", "dig", "om",
}


def _is_contentless_greeting(message: str) -> bool:
    """True hvis beskeden kun er hilsen/pleasantry uden noget emne at være relevant til."""
    m = re.sub(r"[^0-9a-zæøå ]", " ", str(message or "").lower())
    m = " ".join(m.split())
    if not m:
        return True
    for p in _GREETING_PHRASES:
        m = m.replace(p, " ")
    leftover = [w for w in m.split() if w not in _GREETING_TOKENS]
    return len(leftover) == 0


def _ceiling_from_session_id(session_id: str | None) -> str:
    """Map session_id → visibility ceiling.

    Conservative mapping based on session title channel-parsing:
    - jarvisx_native / webchat (single-user, owner) → intimate
    - discord_dm / telegram_dm (1:1 with owner) → intimate
    - discord_channel (multi-user) → public_safe
    - unknown / autonomous / no session → public_safe (default deny)

    For full participant-based visibility logic, callers can construct
    a richer Session-like object and call session_visibility_ceiling
    directly. This helper is the practical default for prompt assembly.
    """
    if not session_id:
        return "public_safe"

    try:
        from core.services.chat_sessions import parse_channel_from_session_title
        from core.services.session_header import get_session_title
        # Kun titlen: `get_chat_session` henter hele samtalen (300 ms pr. kald).
        raw_title = get_session_title(session_id)
        if raw_title is None:
            return "public_safe"
        title = str(raw_title or "")
        channel_type, _detail = parse_channel_from_session_title(title)
    except Exception:
        return "public_safe"

    # Owner-only single-user channels → intimate
    if channel_type in {"webchat", "jarvisx_native"}:
        return "intimate"
    # 1:1 DMs → intimate (we only know if it's a DM, not who's on the
    # other side — DMs are addressed by definition to one party so if
    # title says "DM" we assume owner)
    if channel_type in {"discord_dm", "telegram_dm"}:
        return "intimate"
    # Multi-user channels → public_safe (least-privileged-wins)
    if channel_type in {"discord_channel", "telegram_channel"}:
        return "public_safe"
    return "public_safe"


@recall_timing.source("prompt_facts")
def build_brain_facts_section(
    *,
    user_message: str,
    session_id: str | None,
    top_k: int = 3,
    threshold: float = 0.55,
) -> str:
    """Return markdown section with top-K relevant fakta, or "" if none.

    Bumper IKKE salience (2026-09-04) — se kommentar nederst.
    Fail-soft: any exception → return "" (recall must never block prompt).
    """
    from core.services.agentic_checkpoints import _classified_source_restricted
    if _classified_source_restricted():
        return ""
    # #3 runde 3: indholdsløs hilsen → ingen brain-sektion (intet at være relevant til).
    if _is_contentless_greeting(user_message):
        return ""

    try:
        from core.services import jarvis_brain
    except Exception:
        return ""

    ceiling = _ceiling_from_session_id(session_id)

    try:
        # min_score AKTIVERET (Jarvis-spec 2026-06-23 #3): search_brain dropper nu
        # entries under tærsklen i stedet for at returnere top-K uanset relevans —
        # 6 af 8 brain-fakta var irrelevante for samtalen (NOS X500-mik, skill_suggest,
        # Discord-routing for Mikkel...). Kun det samtale-relevante slipper igennem nu.
        from core.services.prompt_sections.central_prompt_recall import index_only
        with index_only(user_message, session_id, facts=True):
            results = jarvis_brain.search_brain(
                query_text=user_message,
                kinds=["fakta"],
                visibility_ceiling=ceiling,
                # Samme loft og relevansgulv på embedding-komponenten som før.
                limit=min(max(1, top_k), 4),
                min_cosine=max(0.5, float(threshold)),
            )
    except Exception as exc:
        logger.warning("brain auto-inject search failed: %s", exc)
        return ""

    if not results:
        return ""

    # 2026-09-04 (memory repair, R1): INGEN salience-bump her. Auto-inject er
    # ikke "brug" — den kørte hver tur og bumpede de samme poster til 17.794,
    # hvorefter de vandt enhver søgning. Bump sker kun når Jarvis selv kalder
    # search_jarvis_brain/read_brain_entry.

    # 2026-06-22 (Jarvis' review): this is now THE single brain section — the
    # generic "Hvad jeg ved nu" summary was dropped (it overlapped and wasn't
    # conversation-relevant). Header signals it's the relevance-ranked one.
    lines = ["## Min hjerne — mest relevant for denne samtale", ""]
    for e in results:
        snippet = e.content if len(e.content) <= 200 else e.content[:200] + "…"
        lines.append(f"- **{e.title}** [{e.id[-8:]}]: {snippet}")
    return "\n".join(lines)
