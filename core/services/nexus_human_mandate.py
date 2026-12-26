"""Read-only Nexus admission for the house's registered human owner.

This reuses the authoritative owner registry, not a token role or a new identity
store. It never impersonates Jarvis and grants no mutation, execution or delegation.
The caller must check the common revocation state before resolving this profile.
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)
HUMAN_OWNER_READ_CAPABILITIES = frozenset({
    "nexus.discover", "nexus.self", "nexus.read",
    "nexus.inbox.read", "nexus.thread.read", "nexus.task.read",
    "nexus.peer.read", "nexus.workspace.read", "nexus.shared.read",
    "nexus.evidence.read", "nexus.review.read",
})


def resolve_registered_owner(principal_id: str) -> dict[str, Any] | None:
    """Resolve only the existing registered owner, preserving that exact principal."""
    uid = str(principal_id or "").strip()
    if not uid or uid.startswith("external:"):
        return None
    try:
        from core.identity.users import get_owner
        owner = get_owner()
    except Exception:  # an unreadable identity registry must never create a grant
        logger.warning("nexus: registered owner identity unavailable", exc_info=True)
        return None
    if not owner or str(owner.role) != "owner":
        return None
    # Samme ejer under begge id-former (Discord-id L og kanonisk K): `samme_identitet` kræver præcis lighed eller at BEGGE opløses til samme aktive konto; ukendt,
    # tvetydigt og workspace-navne giver aldrig en ejer. Den returnerede principal forbliver det PRÆCISE id der blev præsenteret (uid).
    from core.services.bridge_identity import samme_identitet
    if not samme_identitet(str(owner.discord_id).strip(), uid):
        return None
    from core.services.nexus_collaboration import peer_recipients
    return {
        "principal_id": uid, "kind": "human", "role": "owner",
        "display_name": str(owner.name or uid), "state": "active",
        "capabilities": HUMAN_OWNER_READ_CAPABILITIES,
        "allowed_recipients": frozenset(peer_recipients(uid)),
        "max_side_effect": "none", "runtime_authority": "none", "delegation": "none",
        "agent_pool": {"delegation": "none", "max_side_effect": "none"},
    }
