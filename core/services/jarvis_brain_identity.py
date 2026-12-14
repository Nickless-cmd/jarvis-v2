"""Caller-derived ownership labels for Jarvis Brain writes."""
from __future__ import annotations

import logging


logger = logging.getLogger(__name__)


def derive_created_by() -> str:
    """Kalderens identitet som ejer-markering paa en brain-post.

    Udledes af runtime-konteksten, aldrig af et argument: en agent-koersel
    (``child_authority.current_agent_identity``) giver ``agent:<agent_id>``, en
    verificeret ekstern principal (``eventbus.context.get_actor``) giver
    ``<kind>:<principal_id>``. Kun uden fremmed kontekst er kalderen Jarvis selv
    (``visible_jarvis``). Opslaget kaster aldrig.
    """
    try:
        from core.services.child_authority import current_agent_identity

        ident = current_agent_identity()
        if ident is not None and str(ident.agent_id or "").strip():
            return f"agent:{str(ident.agent_id).strip()}"[:120]
    except Exception:
        logger.debug("jarvis_brain: agent-identitet ikke laeselig", exc_info=True)
    try:
        from core.eventbus.context import get_actor

        actor = get_actor() or {}
        pid = str(actor.get("principal_id") or "").strip()
        if pid:
            kind = str(actor.get("kind") or "external").strip() or "external"
            return f"{kind}:{pid}"[:120]
    except Exception:
        logger.debug("jarvis_brain: aktoer ikke laeselig", exc_info=True)
    return "visible_jarvis"
