"""Bounded flade-repair for Chat Mode (side-41673c3b7e).

Guarden `flade_mangel` SÅ en tabel eller talmur uden flade, men gemte kun en
linje til næste tur. Her gribes der ind FØR svaret returneres — men kun når
formen er entydig, og uden at røre brugerens tekst:

* Teksten omskrives ALDRIG. Repairen TILFØJER højst én ``jarvis-ui``-blok sidst.
* Blokken bygges af ``surface_tools._byg_flade_blok`` (ingen egen renderer).
* Indholdet kopieres ordret fra svaret; intet udledes eller gættes.
* Fail-open: tvivl eller undtagelse → den oprindelige tekst, byte for byte.
* Kun chat-scope; code-scope og scope-løse kørsler røres ikke.
"""
from __future__ import annotations

import logging
import re

logger = logging.getLogger(__name__)

MIN_NOEGLETAL = 3
MAX_NOEGLETAL = 8

# «Label: værdi» hvor værdien er ét tal med valgfri kort enhed, afsluttet af
# skilletegn. Label = 1-4 ord uden tal/tegnsætning. Alt andet er tvetydigt.
_PAR_RE = re.compile(
    r"(?:(?<=^)|(?<=[,;.(\n])|(?<=\boch )|(?<=\bog ))\s*"
    r"(?P<label>[A-Za-zÆØÅæøåÉé][A-Za-zÆØÅæøåÉé\-]*(?: [A-Za-zÆØÅæøåÉé\-]+){0,3})"
    r":\s*(?P<value>-?\d+(?:[.,]\d+)*(?: ?(?:%|ms|s|sek|min|t|kr|MB|GB|KB|stk))?)"
    r"(?=\s*(?:[,;.)]|$|\s+og\b|\n))",
    re.MULTILINE,
)


def _tabel_flade(text: str) -> tuple[str, dict] | None:
    from core.services.prosa_struktur_guard import (
        MIN_TABEL_KOLONNER,
        MIN_TABEL_RAEKKER,
        _TABEL_SEPARATOR_RE,
        _tabel_blokke,
    )

    kandidater = []
    for blok in _tabel_blokke(text):
        celler = [[c.strip() for c in l.strip().strip("|").split("|")] for l in blok]
        if len(celler) < 2 or not _TABEL_SEPARATOR_RE.match(blok[1]):
            continue  # uden separator er det ikke entydigt en tabel
        kol = celler[0]
        raekker = [r for l, r in zip(blok[2:], celler[2:])]
        if len(raekker) < MIN_TABEL_RAEKKER or len(kol) < MIN_TABEL_KOLONNER:
            continue
        if not all(kol) or any(len(r) != len(kol) for r in raekker):
            continue  # skæv tabel: gæt ikke
        kandidater.append((len(raekker) * len(kol), kol, raekker))
    if len(kandidater) != 1:
        return None  # ingen, eller flere → tvetydigt
    _, kol, raekker = kandidater[0]
    return "table", {"columns": kol, "rows": raekker}


def _stats_flade(text: str) -> tuple[str, dict] | None:
    from core.services.prosa_struktur_guard import find_prosa_punkter

    punkter = [p for p in find_prosa_punkter(text) if p.slags in ("talmur", "opremsning")]
    if len(punkter) != 1:
        return None
    par = [(m.group("label").strip(), m.group("value").strip())
           for m in _PAR_RE.finditer(punkter[0].uddrag)]
    if not (MIN_NOEGLETAL <= len(par) <= MAX_NOEGLETAL):
        return None
    if len({l.lower() for l, _ in par}) != len(par):
        return None
    return "stats", {"items": [{"label": l, "value": v} for l, v in par]}


def reparer_flade(text: str, *, scope: str | None = None) -> str:
    """Returnér ``text`` + højst én flade-blok, ellers ``text`` uændret."""
    try:
        if not text or "jarvis-ui" in text:
            return text
        if scope is None:
            from core.tools.tool_scoping import current_tool_scope

            scope = current_tool_scope()
        if (scope or "").strip().lower() != "chat":
            return text
        from core.services.prosa_struktur_guard import flade_mangel

        if not flade_mangel(text):
            return text
        valg = _tabel_flade(text) if "|" in text else None
        if valg is None:
            valg = _stats_flade(text)
        if valg is None:
            return text
        from core.tools.surface_tools import _byg_flade_blok

        blok, fejl = _byg_flade_blok(valg[0], valg[1])
        if not blok or fejl:
            return text
        return text.rstrip("\n") + "\n\n" + blok + "\n"
    except Exception:  # fail-open: en repair må aldrig koste et svar
        logger.debug("flade_repair: fail-open", exc_info=True)
        return text
