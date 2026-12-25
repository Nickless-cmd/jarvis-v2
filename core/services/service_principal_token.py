"""Serviceprincipal-tokens: husets EGNE interne principaler under kanonisk token-generation.

HVORFOR
Under ``canonical_token_generation_pilot`` kraever ``verify_token`` at et token baerer ``canonical_generation`` = en aktiv
``users``-raekke. Husets interne principal (``jarvis`` i ``nexus_collaboration.INTERNAL_PRINCIPALS``) har ingen raekke, saa
Nexus-JIT-vejen (``nexus_jit.mint``) kunne ikke udstedes eller verificeres, og Jarvis' egen vej ind i Nexus var spaerret.

LOESNINGEN ER IKKE EN UNDTAGELSE FRA GENERATIONEN, MEN EN ANDEN, SMALLERE FORM
Autoriteten er stadig REGISTRET: en serviceprincipal er kun gyldig saa laenge ``resolve_principal(sub)`` er aktiv, ikke
tilbagekaldt og intern. Der er ingen ny identitetsautoritet og ingen ejer-imitation:

* ``sub`` er serviceprincipalens EGET id (ikke ejerens kanoniske/L-id), og rollen afgoeres af registret ved verifikation —
  aldrig af det claim tokenet bar;
* tokenet er kortlivet (<= ``MAX_TTL_S``), har altid ``jti`` (kan tilbagekaldes enkeltvis) og er bundet til Nexus-fladen
  (``nexus_surface=internal`` + ``nexus_jit``); middlewaret afviser det paa alle andre stier;
* det kan ikke baere ``canonical_generation`` (en blandet form afvises), og et almindeligt token for samme sub uden denne form
  afvises stadig af piloten.
"""
from __future__ import annotations

CLAIM = "service_principal"
MAX_TTL_S = 900
NEXUS_SURFACE_CLAIM = "nexus_surface"


def _intern_aktiv(uid: str) -> dict | None:
    from core.services import nexus_collaboration as nx

    if not uid or nx.er_ekstern_principal(uid) or uid not in nx.INTERNAL_PRINCIPALS:
        return None
    return nx.INTERNAL_PRINCIPALS[uid] if nx.resolve_principal(uid) is not None else None


def registreret_rolle(uid: str) -> str:
    """Rollen registret giver ``uid``; ``ValueError`` hvis det ikke er en aktiv, ikke-tilbagekaldt intern principal."""
    post = _intern_aktiv(str(uid or "").strip())
    if post is None:
        raise ValueError("service principal not active")
    return str(post.get("role") or "member").strip().lower()


def valider_claims(claims: dict) -> str:
    """Valider et verificeret tokens serviceform og returner registrets rolle. ``ValueError`` ved ethvert brud."""
    sub = str(claims.get("sub") or "").strip()
    if str(claims.get(CLAIM) or "") != sub:
        raise ValueError("service principal does not match subject")
    if "canonical_generation" in claims:
        raise ValueError("service principal token cannot carry an account generation")
    if claims.get("nexus_jit") is not True or claims.get(NEXUS_SURFACE_CLAIM) != "internal":
        raise ValueError("service principal token is not bound to the internal Nexus surface")
    if not str(claims.get("jti") or ""):
        raise ValueError("service principal token has no jti")
    exp, iat = claims.get("exp"), claims.get("iat")
    if (type(exp) is not int or type(iat) is not int or exp <= iat or exp - iat > MAX_TTL_S):
        raise ValueError("service principal token lifetime invalid")
    return registreret_rolle(sub)
