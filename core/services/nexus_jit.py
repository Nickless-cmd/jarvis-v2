"""Kortlivede JIT-tokens til Jarvis' EGEN vej ind i Nexus — serverside.

HVORFOR DENNE FIL FINDES
Nexus-fladen (``/nexus``) afviser bevidst ejerens langlivede token: fladen er
pointet mod internettet gennem tunnelen, og et token der lever i dage maa ikke
ligge paa den vej. Men Jarvis' egen chat- og code-mode skal kunne bruge de
samme Nexus-vaerktoejer — serverside, fra containeren selv, ogsaa naar Bjoerns
maskine er slukket.

Loesningen er et token med en ANDEN FORM, ikke en anden doer:

* det mintes kun serverside (denne funktion),
* det lever i sekunder (standard 120 s),
* det baerer claimet ``nexus_jit: true``,
* det bruges udelukkende til loopback (``127.0.0.1:8080/nexus``).

Guarden paa fladen accepterer det fordi claimet beviser at det er mintet her.
Ejerens langlivede token har claimet IKKE og afvises stadig — praecis som foer.
Se ``ExternalPrincipalOnly._is_internal_jit`` i ``nexus_surface.py``.

HVORFOR EN CACHE
``mcp_auth.resolve_headers`` kaldes for hvert HTTP-kald mod serveren. Uden en
cache ville hvert kald baade signere et nyt JWT og bogfoere en ny ``jti`` i
brugerens indeks. Vi genbruger et token indtil 20 s foer udloeb, saa et kald
ikke doer midt i en request.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Any

logger = logging.getLogger(__name__)

CLAIM = "nexus_jit"
DEFAULT_TTL_S = 120
#: Forny lidt FOER udloeb — et token der udloeber mens requesten er i luften
#: giver en 401 vi kunne have undgaaet (samme margin som ``mcp_auth``).
_MARGIN_S = 20

_laas = threading.Lock()
_cache: dict[tuple[str, int], dict[str, Any]] = {}


def mint(principal_id: str = "jarvis", *, ttl_seconds: int = DEFAULT_TTL_S) -> str:
    """Mint et kortlivet Nexus-JIT-token for en INTERN principal.

    Returnerer tom streng naar principalen ikke er en aktiv intern principal.
    Et JIT-token maa ikke kunne udstede adgang for en ekstern identitet — den
    vej gaar gennem ``EXTERNAL_PRINCIPALS`` og tunnelen, ikke her.
    """
    uid = str(principal_id or "").strip()
    if not uid:
        return ""
    from core.services.nexus_collaboration import er_ekstern_principal, resolve_principal

    # `resolve_principal` falder tilbage til den EKSTERNE kontrakt, saa den
    # alene er ikke nok: maalt 3/12-2026 slap `external:chatgpt` igennem og fik
    # et JIT-token. JIT-vejen er udelukkende for husets egne principaler —
    # eksterne gaar gennem `EXTERNAL_PRINCIPALS` og tunnelen, aldrig her.
    if er_ekstern_principal(uid) or resolve_principal(uid) is None:
        logger.warning(
            "nexus_jit: %r er ikke en aktiv INTERN principal — intet token", uid
        )
        return ""
    ttl = max(30, min(int(ttl_seconds or DEFAULT_TTL_S), 900))
    noegle = (uid, ttl)
    nu = time.time()
    with _laas:
        rec = _cache.get(noegle)
        if rec and float(rec.get("expires_at") or 0.0) - _MARGIN_S > nu:
            return str(rec["token"])
    from core.runtime.jarvisx_auth import issue_token

    try:
        udstedt = issue_token(
            user_id=uid,
            role="owner",  # vejledende: serviceformen tager rollen fra registret (service_principal_token)
            ttl_seconds=ttl,
            service_principal=uid,
            extra_claims={CLAIM: True, "nexus_surface": "internal"},
        )
    except ValueError:
        return ""
    with _laas:
        _cache[noegle] = {"token": udstedt["token"], "expires_at": nu + ttl}
    return str(udstedt["token"])


def is_jit_claims(claims: dict[str, Any] | None) -> bool:
    """Baerer de verificerede claims JIT-markoeret?"""
    c = claims or {}
    # Kun serviceformen tæller: claimet `nexus_jit` alene (fx smuglet ind via extra_claims paa et almindeligt token) er ikke et bevis.
    return bool(c.get(CLAIM)) and str(c.get("service_principal") or "") == str(c.get("sub") or "") != ""
