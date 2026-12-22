"""Ejer-identitet for indbakken: ÉN autoritativ vej, fail-closed, og en reviewet migrering af legacy-rækker.

## Hvorfor

MAALT 22/12-2026 paa CT105: 4.118 af 4.305 indbakkeraekker ligger under ejerens Discord-id, 137 under det kanoniske
bruger-id og 43 under workspace-navnet «bjorn». Den scopede visning (`inbox_binding.scoped_items`) kraever det kanoniske id,
saa 121 af de 227 aabne poster er usynlige selv hvis de var bundet — og producenterne skriver stadig Discord-id'et.

## Hvad der genbruges, og hvad der ikke maa

Identiteten afgoeres UDELUKKENDE af ``routine_migration.resolve_canonical_identity`` (en aktiv bruger, direkte eller via en
eksplicit dekrypterbar ekstern id, og kun hvis praecis EN matcher) og ``canonical_identity_aliases``. Dette modul tilfoejer
ingen ny identitetslogik:

* ukendt, tvetydigt, slettet eller ikke-verificeret → ``None`` (aldrig et gaet, aldrig workspace-navnet);
* et alias gaelder kun hvis det **slaar tilbage** til samme kanoniske id (to-vejs-verificeret);
* alias-bevidst betyder IKKE bredere autorisation: ``er_samme_ejer`` er sand for kanonisk id og verificerede aliaser og for
  ingen andre, og et workspace-navn er aldrig et alias.

Opslaget caches kort (``_TTL_S``), fordi `resolve_canonical_identity` dekrypterer alle brugeres eksterne id'er. Et negativt
svar caches endnu kortere, saa en nyoprettet identitet hurtigt bliver set. Autorisation ved LAESNING bruger aldrig
denne cache: visningen kalder resolveren frisk.
"""
from __future__ import annotations

import logging
import threading
import time

from core.services.routine_migration import canonical_identity_aliases, resolve_canonical_identity

logger = logging.getLogger(__name__)

_TTL_S = 60.0
_NEG_TTL_S = 10.0
_lock = threading.Lock()
_cache: dict[str, tuple[float, str | None]] = {}


def ryd_cache() -> None:
    with _lock:
        _cache.clear()


def kanonisk_ejer(token: object, *, frisk: bool = False) -> str | None:
    """Det kanoniske bruger-id for ``token`` (kanonisk id eller verificeret ekstern id), ellers ``None``."""
    t = str(token or "").strip()
    if not t:
        return None
    now = time.monotonic()
    if not frisk:
        with _lock:
            hit = _cache.get(t)
        if hit is not None and hit[0] > now:
            return hit[1]
    try:
        resolved = resolve_canonical_identity(t)
    except Exception:  # resolveren kan ikke afgoere det: behandles som ukendt — aldrig et gaet
        logger.warning("inbox_identity: opslag fejlede — behandles som ukendt", exc_info=True)
        resolved = None
    with _lock:
        _cache[t] = (now + (_TTL_S if resolved else _NEG_TTL_S), resolved)
    return resolved


def verificerede_aliaser(kanonisk: object) -> tuple[str, ...]:
    """Kanonisk id + de aliaser der slaar TILBAGE til det. Et alias der ikke gor det droppes (tvetydigt/uverificeret)."""
    k = str(kanonisk or "").strip()
    if not k or kanonisk_ejer(k, frisk=True) != k:
        return ()
    ud = [k]
    for alias in canonical_identity_aliases(k):
        if alias == k:
            continue
        if kanonisk_ejer(alias, frisk=True) == k:
            ud.append(alias)
        else:
            logger.warning("inbox_identity: alias %s…%s slaar ikke tilbage til %s… — droppet",
                           alias[:4], alias[-2:], k[:8])
    return tuple(ud)


def er_samme_ejer(a: object, b: object) -> bool:
    """Sand kun hvis begge opløses til SAMME aktive kanoniske bruger. Ukendt/tvetydigt på en af siderne → falsk."""
    ka, kb = kanonisk_ejer(a), kanonisk_ejer(b)
    return bool(ka) and ka == kb
