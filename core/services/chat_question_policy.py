"""Chat Mode B+: ÉT spørgeregelsæt.

Før B+ trak flere regler i hver sin retning (audit C3): «besvar klare ønsker
direkte» og «højst ét spørgsmål» mod «stil et oprigtigt opfølgende spørgsmål»
og en injiceret «Question gate … bounded inquiry mode»-ramme. Her står reglen
ÉN gang, og rammen fjernes i Chat medmindre en godkendelse faktisk venter.

Gælder kun Chat. Code Mode ser aldrig denne tekst og får sin ramme urørt.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

CHAT_QUESTION_POLICY = (
    "**Spørgsmål:** Besvar klare ønsker direkte og gør det oplagte, sikre skridt uden at "
    "bede om lov. Oprigtige samtalespørgsmål er velkomne; «skal jeg …?» kun når svaret "
    "ændrer handlingen. Højst ét spørgsmål pr. svar."
)

_QUESTION_GATE_PREFIX = "Cognitive frame [clarify]: Question gate or approval gate is active"


def approval_waiting() -> bool:
    """Venter en godkendelse faktisk? (approval_claims.state == 'pending', ikke udløbet.)"""
    try:
        from datetime import UTC, datetime

        from core.runtime.db_approval_bridge import PENDING, _ensure
        from core.runtime.db_core import connect

        with connect() as conn:
            _ensure(conn)
            row = conn.execute(
                "SELECT 1 FROM approval_claims WHERE state = ? AND "
                "(expires_at IS NULL OR expires_at = '' OR expires_at > ?) LIMIT 1",
                (PENDING, datetime.now(UTC).isoformat()),
            ).fetchone()
        return row is not None
    except Exception:
        # Kan det ikke afgøres, bevares rammen (fail-bevarende: ingen skjult godkendelse).
        logger.warning("chat question policy: godkendelses-opslag fejlede — rammen bevares", exc_info=True)
        return True


def filter_cognitive_frame(section: str | None) -> str | None:
    """Chat: fjern «Question gate»-rammen når ingen godkendelse venter.

    Øvrige linjer i rammen (tidshorisont, kontinuitet, …) bevares. Alle andre
    scopes får sektionen uændret tilbage.
    """
    if not section:
        return section
    try:
        from core.tools.tool_scoping import current_tool_scope

        if str(current_tool_scope() or "").strip().lower() != "chat":
            return section
    except Exception:  # scope kan ikke læses: vis rammen uændret frem for at skjule den
        return section
    if not section.startswith(_QUESTION_GATE_PREFIX) or approval_waiting():
        return section
    rest = section.split("\n", 1)
    return rest[1].strip() or None if len(rest) > 1 else None


__all__ = ["CHAT_QUESTION_POLICY", "approval_waiting", "filter_cognitive_frame"]
