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

Rev. 2: ``kanonisk_ejer`` og ``er_samme_ejer`` er FRISKE som standard (ingen cache-læsning). Cachen (``_TTL_S``) findes kun
via ``kanonisk_ejer_cachet`` til ikke-autoritative formål; den har ingen invalidering på tværs af processer og må aldrig
bære en autorisations-, stempel- eller migrerings-afgørelse. Resolverfejl → ``None`` (fail-closed).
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
#: Antal resolverfejl (fail-closed → ukendt). Aflæses som delta af telemetrien (``db_inbox_alias``) så en fejl kan skelnes fra et ægte «ukendt».
resolver_fejl = 0


def ryd_cache() -> None:
    with _lock:
        _cache.clear()


def kanonisk_ejer_cachet(token: object) -> str | None:
    """Som ``kanonisk_ejer`` men må svare fra den korte cache. KUN til visning/orientering — aldrig til en
    autorisations-, migrerings- eller stempel-afgørelse (en tilbagekaldt/slettet bruger kan stå i cachen op til ``_TTL_S``)."""
    return kanonisk_ejer(token, frisk=False)


def kanonisk_ejer(token: object, *, frisk: bool = True) -> str | None:
    """Det kanoniske bruger-id for ``token`` (kanonisk id eller verificeret ekstern id), ellers ``None``.

    FRISK som standard (rev. 2): en autorisationsbeslutning må ikke bygge på en op til 60 s gammel positiv cache, og
    cachen er per proces uden invalidering på tværs af jarvis-api/jarvis-runtime. ``frisk=False`` er en bevidst fravalg."""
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
        global resolver_fejl
        resolver_fejl += 1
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
    ka, kb = kanonisk_ejer(a, frisk=True), kanonisk_ejer(b, frisk=True)
    return bool(ka) and ka == kb
