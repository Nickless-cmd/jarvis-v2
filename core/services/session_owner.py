"""Kanonisk ejeridentitet ved session-persistens — ÉN invariant for alle producenter af ``chat_sessions``.

## Hvorfor (målt 24/12-2026)

En ny session oprettet fra webklienten fik ``owner_user_id`` = Bjørns Discord-id (matcher ingen ``users.user_id``), fordi
``create_chat_session`` skrev ``current_user_id()`` ukritisk — og ``current_user_id()`` er pr. design det rå, eksterne id. ACK-kæden
afviste derfor alle flader i sessionen (``capture_generation`` → ``None``, ``gate=generation``). P1-migreringen (``28edc48ac``) var en
engangsrettelse af eksisterende rækker; den løste ikke skrivestien. Samme familie: 205 routine-sessioner fra november blev oprettet
med tom ejer, fordi ``ensure_routine_session`` aldrig gav sin ``owner_user_id`` videre til ``get_or_create_named_session``.

## Kontrakten

* Ejeren opløses af den EKSISTERENDE resolver (``inbox_identity.kanonisk_ejer`` → ``resolve_canonical_identity``): præcis én aktiv
  bruger, ellers ``None``. Frisk ved hvert kald (ingen cache til en afgørelse om ejerskab).
* **Afvist** (``SessionEjerAfvist``): tom, ukendt og tvetydig identitet — aldrig et gæt, aldrig et tomt stempel.
* **Bevaret:** eksplicit autoriserede system-identiteter (``SYSTEM_EJERE``) stemples uændret, men KUN når producenten selv beder om det
  (``tillad_system=True``); en tilfældig streng bliver aldrig en system-identitet.
* Middleware og ``current_user_id()`` er uændrede: de bærer stadig det rå id, som krypteringsnøgler, tokens og scopes bygger på.

Hver producent kalder ``kanonisk_session_ejer`` FØR rækken skrives; ``tests/test_session_owner.py`` fejler hvis en producent af
``chat_sessions`` ikke gør det.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

#: Eksplicit autoriserede system-identiteter. «system» er en navngiven identitet i `chat_sessions` (målt: 4 rækker) og ikke en bruger.
SYSTEM_EJERE: frozenset[str] = frozenset({"system"})


class SessionEjerAfvist(ValueError):
    """Ejeren kan ikke afgøres som præcis én aktiv kanonisk bruger. ``aarsag``: ``tom`` | ``ukendt_eller_tvetydig``."""

    def __init__(self, aarsag: str, raa: object = "") -> None:
        t = str(raa or "").strip()
        self.aarsag = aarsag
        self.maskeret = (t[:4] + "…" + t[-2:]) if len(t) > 8 else ("(tom)" if not t else "…")
        super().__init__(f"session-ejer afvist: {aarsag} ({self.maskeret})")


def _afgoer(raa: str) -> str | None:
    from core.services import inbox_identity

    return inbox_identity.kanonisk_ejer(raa)  # frisk + fail-closed (resolverfejl → None)


def kanonisk_session_ejer(raa: object, *, tillad_system: bool = False) -> str:
    """Det kanoniske ``users.user_id`` for ``raa`` (kanonisk id eller verificeret ekstern id), ellers ``SessionEjerAfvist``."""
    t = str(raa or "").strip()
    if not t:
        raise SessionEjerAfvist("tom")
    if tillad_system and t in SYSTEM_EJERE:
        return t
    ejer = _afgoer(t)
    if not ejer:
        logger.warning("session_owner: afvist ukendt/tvetydig identitet %s", SessionEjerAfvist("x", t).maskeret)
        raise SessionEjerAfvist("ukendt_eller_tvetydig", t)
    return ejer


def intern_ejer() -> str:
    """Rå ejer-id til INTERNE kaldere uden request-kontekst (gateways, start_session fra et autonomt run). Tom hvis ejeren ikke kan læses
    (så afvises oprettelsen højlydt af ``kanonisk_session_ejer`` i stedet for at gætte). Konteksten vinder altid over denne værdi."""
    try:
        from core.identity.owner_resolver import owner_user_id

        return str(owner_user_id() or "").strip()
    except Exception:  # noqa: BLE001 — ukendt ejer afvises nedstrøms, aldrig et gæt
        logger.warning("session_owner: ejer kunne ikke læses", exc_info=True)
        return ""
