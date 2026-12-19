"""Bounds and evaluation helpers for native geometry surfaces."""
from __future__ import annotations

import math
import re
from collections.abc import Mapping

from core.services.jarvis_ui_control import _KontrolFejl, _eval_udtryk


def _endeligt_tal(vaerdi: object) -> bool:
    """Et tal vi kan regne med. ``NaN`` og ``Infinity`` ER tal for Python, men
    ikke for en slider: ``value={NaN}`` giver et håndtag der står tomt uden at
    nogen fejl bliver rejst nogen steder."""
    if not isinstance(vaerdi, (int, float)) or isinstance(vaerdi, bool):
        return False
    return vaerdi == vaerdi and abs(vaerdi) != float("inf")


# --- `scene`: fri geometri (2/12-2026) -----------------------------------------
#
# Rammerne er de samme tal som rendererne bruger, så guarden måler det samme som
# klienten tegner. Koordinaterne er normaliserede: hele fladen er 0–100 på begge
# akser, og SVG'ens `viewBox` skalerer den til den plads der er.
_SCENE_MAX_FELTER = 8
_SCENE_MAX_ELEMENTER = 40
_SCENE_KINDS = frozenset({"rect", "circle", "line", "text", "polygon"})
_SCENE_GEOMETRI: dict[str, tuple[str, ...]] = {
    "rect": ("x", "y", "w", "h"),
    "circle": ("x", "y", "r"),
    "line": ("x", "y", "w", "h"),
    "text": ("x", "y"),
    # polygon bærer sine koordinater i `points` (par af tal/udtryk), ikke i
    # navngivne felter — de måles i `_scene_punkter`, med samme `_scene_maal`.
    "polygon": (),
}
# (4/12-2026) Anden skive: streg/fyld og transform. Hver nøgle har sit eget
# interval, og guarden måler dem i HELE slidernes rum ligesom hue/opacity.
# `stroke` har gulv 0.1: fill=none + stroke=0 ville være et usynligt element,
# og det er en flade der ser rigtig ud og ikke tegner noget.
_SCENE_NYE_TAL: tuple[tuple[str, float, float], ...] = (
    ("stroke", 0.1, 10.0),
    ("rotation", -360.0, 360.0),
    ("scale", 0.1, 4.0),
)
_SCENE_FYLD = frozenset({"solid", "none"})
_SCENE_MIN_PUNKTER = 3
_SCENE_MAX_PUNKTER = 12


def _scene_tal(
    raa: object, scope: Mapping[str, object], *, lo: float, hi: float
) -> tuple[float | None, str]:
    """Læs én scene-værdi: et tal eller en ``{udtryk}``-streng.

    Strengen evalueres med slidernes startværdi gennem ``_eval_udtryk`` — samme
    evaluator som ``{#if}`` bruger. Returnerer ``(værdi, grund)``; ``grund`` er
    tom når værdien er brugbar.

    Kaster aldrig: en evaluatorfejl bliver til en grund, så én dårlig streng
    degraderer fladen i stedet for at vælte hele valideringen.
    """
    if isinstance(raa, str):
        m = re.fullmatch(r"\s*\{([^{}]+)\}\s*", raa)
        if not m:
            return None, "streng uden {udtryk}"
        try:
            raa = _eval_udtryk(m.group(1), scope)
        except _KontrolFejl as exc:  # evaluatorens egen fejl bliver en grund, ikke en kast
            return None, f"udtrykket kan ikke regnes ({exc})"
        except (ZeroDivisionError, TypeError, ValueError) as exc:  # fx /0 eller tekst minus tal
            return None, f"udtrykket fejlede ({exc})"
    if not _endeligt_tal(raa):
        return None, "er ikke et tal"
    tal_v = float(raa)  # type: ignore[arg-type]
    if tal_v < lo or tal_v > hi:
        return None, f"er {tal_v:g}, uden for {lo:g}–{hi:g}"
    return tal_v, ""


def _scene_tilstande(
    slidere: list[tuple[str, float, float, float]], *, trin: int = 5, loft: int = 64
) -> list[dict[str, object]]:
    """De tilstande sliderne kan NÅ — ikke kun den første.

    (2/12-2026) En gyldig starttilstand er ikke bevis for en gyldig reaktiv
    tilstand: ``{effekt * 2}`` med max=100 giver 80 ved start og 200 i det
    øjeblik brugeren trækker slideren i bund. Guarden sampler derfor min, max,
    start og mellemtrin for hver slider og måler hvert element i alle
    kombinationer.

    Produktet klippes ved ``loft``, men altid som første OG sidste halvdel, så
    yderpunkterne — hvor rammen typisk sprænges — altid er med.
    """
    if not slidere:
        return [{}]
    akser: list[list[float]] = []
    for _bind, lav, hoej, start in slidere:
        punkter = {lav, hoej, min(hoej, max(lav, start))}
        for i in range(trin):
            punkter.add(lav + (hoej - lav) * i / (trin - 1))
        akser.append(sorted(punkter))
    ud: list[dict[str, object]] = [{}]
    for (bind, _lav, _hoej, _start), punkter in zip(slidere, akser):
        ud = [{**s, bind: p} for s in ud for p in punkter]
        if len(ud) > loft:
            halv = loft // 2
            ud = ud[:halv] + ud[-halv:]
    return ud


def _scene_tilstand_tekst(tilstand: Mapping[str, object]) -> str:
    return ", ".join(f"{k}={v:g}" for k, v in tilstand.items())


def _scene_maal(
    el: Mapping[str, object], felt: str, tilstande: list[dict[str, object]], *, lo: float, hi: float
) -> str:
    """Mål ét felt i HELE det rum sliderne kan nå. Tom streng = brugbar overalt."""
    for tilstand in tilstande:
        _v, grund = _scene_tal(el.get(felt), tilstand, lo=lo, hi=hi)
        if not grund:
            continue
        if tilstand is tilstande[0]:
            return grund
        return f"{grund} ved {_scene_tilstand_tekst(tilstand)}"
    return ""

def _scene_punkter(
    el: Mapping[str, object], tilstande: list[dict[str, object]]
) -> list[str]:
    """Mål en polygons ``points``: 3–12 par ``[x, y]``, hvert tal 0–100 i hele rummet."""
    punkter = el.get("points")
    if not isinstance(punkter, list):
        return ["points mangler (en liste af [x, y]-par)"]
    if len(punkter) < _SCENE_MIN_PUNKTER:
        return [f"points har {len(punkter)} punkter, mindst {_SCENE_MIN_PUNKTER} kræves"]
    if len(punkter) > _SCENE_MAX_PUNKTER:
        return [f"points har {len(punkter)} punkter, kun {_SCENE_MAX_PUNKTER} vises"]
    fejl: list[str] = []
    for j, par in enumerate(punkter):
        if not isinstance(par, (list, tuple)) or len(par) != 2:
            fejl.append(f"points[{j}] er ikke et [x, y]-par")
            continue
        for akse, raa in zip(("x", "y"), par):
            grund = _scene_maal({"v": raa}, "v", tilstande, lo=0.0, hi=100.0)
            if grund:
                fejl.append(f"points[{j}].{akse}: {grund}")
    return fejl


