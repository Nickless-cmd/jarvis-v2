"""Narrow formatting repairs for jarvis-ui blocks."""
from __future__ import annotations

import json


def _normaliser_form(raw: str) -> str:
    """Flyt JSON'en ned på sin egen linje og lukke-fencen på sin egen linje.

    Dette er den reparation der løser den målbare fejl fra 220247: når JSON'en
    står på markørens linje, bliver den en del af info-stringen og blokken
    renderes som rå kode.
    """
    indhold = raw.strip()
    if not indhold:
        return ""
    return f"```jarvis-ui\n{indhold}\n```"


def _reparer_json(tekst: str) -> str:
    """Ret de entydige JSON-fejl. Rører intet der allerede er gyldigt."""
    from core.services.jarvis_ui_guard import _REPARATIONER
    ud = tekst
    for moenster, erstatning in _REPARATIONER:
        ud = moenster.sub(erstatning, ud)
    return ud


def _ret_laengder(tekst: str) -> str:
    """Juster ``comparison``-values op til kolonneantallet. Returnerer ny JSON.

    Målt 24/10-2026 (Bjørn: "]!!!!" og derefter "Du gjorde det igen!"): jeg skrev
    tre kolonner og to values — fire gange på én aften. Den manglende celle
    udfyldes med en markør der SIGER at den mangler, ikke en stille bindestreg:
    en tabel der ser komplet ud men har en tom kolonne er en tavs fejl, og tavse
    fejl kan hverken ses eller rettes. Overskydende værdier trunkeres, fordi en
    tabel med for mange kolonner ikke kan rendres konsistent.
    """
    from core.services.jarvis_ui_guard import _MANGLER
    try:
        data = json.loads(tekst)
    except Exception:  # ugyldig JSON: der er ingen længder at justere, og teksten gives uændret videre til _validér
        return tekst
    if not isinstance(data, dict) or data.get("type") != "comparison":
        return tekst
    kolonner = data.get("columns") or []
    if not isinstance(kolonner, list):
        return tekst
    aendret = False
    for raekke in data.get("rows") or []:
        if not isinstance(raekke, dict):
            continue
        vaerdier = raekke.get("values")
        if not isinstance(vaerdier, list):
            continue
        if len(vaerdier) < len(kolonner):
            raekke["values"] = vaerdier + [_MANGLER] * (len(kolonner) - len(vaerdier))
            aendret = True
        elif len(vaerdier) > len(kolonner):
            raekke["values"] = vaerdier[: len(kolonner)]
            aendret = True
    if not aendret:
        return tekst
    return json.dumps(data, ensure_ascii=False)


