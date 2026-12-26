"""Kanonisk nøgle til Desk-broens registre — ÉN opløsning, genbrugt fra den autoritative resolver (trin 1.1, 25/12-2026).

## Hvorfor

Broens registre er nøglet på det RÅ user_id klienten registrerede (``claims['sub']`` via ``whoami``), mens serveren dispatcher med KONTEKST-id'et (Discord-id'et
L, som middlewaren bevarer). For en owner-token der bærer det kanoniske id K ville registrering (K) og dispatch (L) derfor aldrig mødes: ``operator_bash`` m.fl.
ville finde ingen bro. Her opløses begge til samme nøgle, uden at røre rå kontekstidentitet eller krypteringsbinding.

## Hvad der ikke ændres

* Rå ``conn.user_id`` og kontekst-id'et bevares uændret; kun REGISTER-NØGLEN er kanonisk.
* Opløsningen er ``inbox_identity.kanonisk_ejer`` (frisk, fail-closed, to-vejs-verificeret): ukendt, tvetydigt, slettet, workspace-navn og resolverfejl giver ``None`` →
  nøglen er den rå streng (præcis som før), og to forskellige rå id'er bliver aldrig slået sammen af et gæt.
* ``samme_identitet`` er sand for identiske rå id'er eller når BEGGE opløses til samme aktive kanoniske bruger — aldrig for andet.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def bro_noegle(raa: object) -> str:
    """Kanonisk register-nøgle for ``raa``; den rå (strippede) streng når den ikke kan opløses sikkert."""
    t = str(raa or "").strip()
    if not t:
        return ""
    try:
        from core.services import inbox_identity

        return inbox_identity.kanonisk_ejer(t) or t
    except Exception:  # noqa: BLE001 — en opløsningsfejl må aldrig koste en bro; rå nøgle = gammel adfærd
        logger.warning("bridge_identity: opløsning fejlede — bruger rå nøgle", exc_info=True)
        return t


def samme_identitet(a: object, b: object) -> bool:
    """Sand hvis a og b er det samme rå id, eller begge opløses til samme aktive kanoniske bruger."""
    ra, rb = str(a or "").strip(), str(b or "").strip()
    if not ra or not rb:
        return False
    if ra == rb:
        return True
    try:
        from core.services import inbox_identity

        ka, kb = inbox_identity.kanonisk_ejer(ra), inbox_identity.kanonisk_ejer(rb)
    except Exception:  # noqa: BLE001
        return False
    return bool(ka) and ka == kb


def kontekst_id(raa: object) -> str:
    """Det RÅ kontekst-id middlewaren ville binde for ``raa`` (Discord-id'et for en konto der har et; ellers ``raa``).

    Spejler middlewaren (``jarvisx_user_routing``): et allerede eksternt id bevares; et kanonisk id opløses til kontoens eksterne id. Bruges hvor eksisterende
    rækker er nøglet på det rå id (agent-kontrakten) — så en K-registrering ikke afskærer L-nøglede rækker. Ukendt/tvetydigt giver ``raa`` uændret."""
    t = str(raa or "").strip()
    if not t:
        return ""
    try:
        from core.identity import user_db
        from core.identity.users import find_user_by_discord_id
        from core.services import inbox_identity

        if find_user_by_discord_id(t) is not None:
            return t
        kanonisk = inbox_identity.kanonisk_ejer(t)
        if not kanonisk:
            return t
        konto = user_db.get_user(kanonisk) or {}
        ekstern = str(konto.get("discord_id") or "").strip()
        if ekstern and find_user_by_discord_id(ekstern) is not None:
            return ekstern
    except Exception:  # noqa: BLE001
        logger.warning("bridge_identity: kontekst-id kunne ikke afgøres — bruger rå id", exc_info=True)
    return t
