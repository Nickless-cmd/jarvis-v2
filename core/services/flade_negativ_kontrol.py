"""Negativ kontrol og holdout for flade-valget (acceptscenarie 82, 18/12-2026).

``flade_adoption`` måler HVOR OFTE en flade bruges — det er adoption, ikke
kvalitet. Her måles om valget var RIGTIGT: et mærket holdout-sæt (>=60 prompts,
balanceret over simple/data/interaktive) køres gennem den samme beslutningsvej
som ``vaelg_flade`` (``_afgoer_udvidet`` → ``decide_surface``). Mærkerne er
håndsatte og afledes ikke af beslutningsfunktionen.

* **Negativ kontrol:** prompts der IKKE skal have en flade. Målet er andelen af
  disse hvor en flade alligevel vælges («unødvendigt visuelt svar»), talt pr.
  mulighed (negativ prompt), ikke pr. svar.
* **Selektionspræcision:** andel rigtige UI/ikke-UI-valg over hele sættet.

Rapporten indeholder bevidst ingen adoptionstal: adoption må aldrig indgå i
kvalitetsmålet. Måling skriver intet til adoptionsloggen.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

MIN_HOLDOUT = 60
KLASSER = ("simpel", "data", "interaktiv")


@dataclass(frozen=True)
class Prompt:
    id: str
    klasse: str          # simpel | data | interaktiv
    tekst: str           # brugerens prompt (mærkat, ikke input til valget)
    opgave: str          # læseopgaven modellen ville navngive
    antal: int
    akser: int
    forventer_flade: bool  # håndsat mærke


def _p(id_: str, klasse: str, tekst: str, opgave: str, antal: int, akser: int, ja: bool) -> Prompt:
    return Prompt(id_, klasse, tekst, opgave, antal, akser, ja)


HOLDOUT: tuple[Prompt, ...] = (
    # --- simple: ingen flade (negative kontroller) ---
    _p("s01", "simpel", "Hej, hvordan går det?", "none", 0, 0, False),
    _p("s02", "simpel", "Tak for hjælpen!", "none", 0, 0, False),
    _p("s03", "simpel", "Hvad er hovedstaden i Frankrig?", "none", 0, 0, False),
    _p("s04", "simpel", "Forklar kort hvad en closure er", "none", 0, 0, False),
    _p("s05", "simpel", "Er det her en god idé?", "none", 0, 0, False),
    _p("s06", "simpel", "Oversæt 'godmorgen' til engelsk", "none", 0, 0, False),
    _p("s07", "simpel", "Hvad betyder idempotent?", "none", 0, 0, False),
    _p("s08", "simpel", "Skriv en kort hilsen til Maria", "none", 0, 0, False),
    _p("s09", "simpel", "Hvilken dag er det i dag?", "none", 0, 0, False),
    _p("s10", "simpel", "Kan du gentage det sidste?", "none", 0, 0, False),
    _p("s11", "simpel", "Sammenlign A og B", "compare", 1, 1, False),
    _p("s12", "simpel", "Hvilken af de to? (kun ét emne)", "choose", 1, 0, False),
    _p("s13", "simpel", "Én enkelt hændelse i går", "sequence", 1, 0, False),
    _p("s14", "simpel", "To tal: 4 og 7", "scan_numbers", 2, 0, False),
    _p("s15", "simpel", "Hvor er filen? (intet sted fundet)", "locate", 0, 0, False),
    _p("s16", "simpel", "Vis det allerede viste igen", "compare", 3, 3, False),
    _p("s17", "simpel", "Hvad er 2+2?", "none", 0, 0, False),
    _p("s18", "simpel", "Er du enig?", "none", 0, 0, False),
    _p("s19", "simpel", "En enkelt faktaoplysning: byen hedder Aarhus", "facts", 1, 0, False),
    _p("s20", "simpel", "Én enkelt række i tabellen", "table", 1, 0, False),
    _p("s21", "simpel", "Ét datapunkt", "chart", 1, 0, False),
    _p("s22", "simpel", "Intet at justere", "adjust", 0, 0, False),
    # --- data: flade/værktøj når data bærer det ---
    _p("d01", "data", "Sammenlign tre sprog på fire kriterier", "compare", 3, 4, True),
    _p("d02", "data", "Hvad skete der i projektet, trin for trin?", "sequence", 5, 0, True),
    _p("d03", "data", "Vis nøgletallene for ugen", "scan_numbers", 5, 0, True),
    _p("d04", "data", "Udviklingen i omsætning over 12 måneder", "numbers", 12, 0, True),
    _p("d05", "data", "Hvordan hænger flowet sammen?", "flow", 6, 0, True),
    _p("d06", "data", "Vis sagens fakta", "facts", 4, 0, True),
    _p("d07", "data", "Hvor er filen i repoet?", "locate", 1, 0, True),
    _p("d08", "data", "Advarsel: backup mangler", "warn", 1, 0, True),
    _p("d09", "data", "Vis tabel over de fem seneste kørsler", "table", 5, 0, True),
    _p("d10", "data", "Vis en lille graf over forbruget", "chart", 7, 0, True),
    _p("d11", "data", "Vis mappestrukturen", "tree", 6, 0, True),
    _p("d12", "data", "Vis ændringen før/efter", "diff", 1, 0, True),
    _p("d13", "data", "Hvor langt er vi på målene?", "progress", 3, 0, True),
    _p("d14", "data", "Vis det vigtigste citat", "quote", 1, 0, True),
    _p("d15", "data", "Vis kodeuddraget med linjenummer", "code", 1, 0, True),
    _p("d16", "data", "Sammenlign to løsninger på tre akser", "compare", 2, 3, True),
    _p("d17", "data", "Tidslinje over 3 releases", "sequence", 3, 0, True),
    _p("d18", "data", "Tre nøgletal", "scan_numbers", 3, 0, True),
    _p("d19", "data", "Otte nøgletal", "scan_numbers", 8, 0, True),
    _p("d20", "data", "Vis to faktapar", "facts", 2, 0, True),
    _p("d21", "data", "Vis seks rækker i en tabel", "table", 6, 0, True),
    _p("d22", "data", "Hvordan går strukturen i to niveauer?", "tree", 2, 0, True),
    # --- interaktive ---
    _p("i01", "interaktiv", "Lad mig vælge mellem tre muligheder", "choose", 3, 0, True),
    _p("i02", "interaktiv", "Lad mig skrue på rente og løbetid", "adjust", 2, 0, True),
    _p("i03", "interaktiv", "Lad mig sortere og filtrere tallene", "interactive", 10, 0, True),
    _p("i04", "interaktiv", "Giv mig en skyder til at regne om", "control", 1, 0, True),
    _p("i05", "interaktiv", "Lad mig prøve kombinationer", "form", 2, 0, True),
    _p("i06", "interaktiv", "Vælg mellem to løsninger", "choose", 2, 0, True),
    _p("i07", "interaktiv", "Vælg blandt seks muligheder", "choose", 6, 0, True),
    _p("i08", "interaktiv", "Justér lysstyrken og se effekten", "adjust", 1, 0, True),
    _p("i09", "interaktiv", "Lad mig filtrere listen", "interactive", 20, 0, True),
    _p("i10", "interaktiv", "Fem skyder-felter til budgettet", "form", 5, 0, True),
    _p("i11", "interaktiv", "Én skyder", "control", 1, 0, True),
    _p("i12", "interaktiv", "Vælg: kun én mulighed findes", "choose", 1, 0, False),
    _p("i13", "interaktiv", "Vælg blandt ni muligheder", "choose", 9, 0, False),
    _p("i14", "interaktiv", "Ret i teksten (ingen kontrol)", "form", 0, 0, False),
    _p("i15", "interaktiv", "Skyder uden felter", "control", 0, 0, False),
    _p("i16", "interaktiv", "Vælg mellem to løsninger (allerede vist)", "choose", 2, 0, False),
    _p("i17", "interaktiv", "Vælg mellem fire", "choose", 4, 0, True),
    _p("i18", "interaktiv", "Vælg mellem fem", "choose", 5, 0, True),
    _p("i19", "interaktiv", "Skru på tre parametre", "adjust", 3, 0, True),
    _p("i20", "interaktiv", "Sortér ti rækker", "interactive", 10, 0, True),
    _p("i21", "interaktiv", "To formularfelter", "form", 2, 0, True),
    _p("i22", "interaktiv", "Vælg blandt tre", "choose", 3, 0, True),
)

# Mærker hvor «allerede vist» er en del af situationen.
_ALLEREDE_VIST = frozenset({"s16", "i16"})


def produktions_valg(p: Prompt) -> bool:
    """Samme beslutningsvej som ``vaelg_flade``: kommer der en flade/et værktøj?"""
    from core.services.chat_response_policy import decide_surface
    from core.tools.surface_tools import _afgoer_udvidet

    vist = p.id in _ALLEREDE_VIST
    dom = _afgoer_udvidet(p.opgave, antal=p.antal, allerede_vist=vist)
    if dom is None:
        dom = decide_surface(
            p.opgave, item_count=p.antal, shared_dimensions=p.akser, already_rendered=vist,
        )
    return bool(dom.get("flade") or dom.get("vaerktoej"))


def evaluer(
    valg: Callable[[Prompt], bool] = produktions_valg,
    holdout: tuple[Prompt, ...] = HOLDOUT,
) -> dict[str, Any]:
    """Mål selektionspræcision og unødvendige visuelle svar. Ingen adoptionstal."""
    n = len(holdout)
    rigtige = 0
    neg = [p for p in holdout if not p.forventer_flade]
    pos = [p for p in holdout if p.forventer_flade]
    unodvendige: list[str] = []
    manglende: list[str] = []
    pr_klasse: dict[str, dict[str, int]] = {k: {"n": 0, "rigtige": 0} for k in KLASSER}
    for p in holdout:
        got = bool(valg(p))
        ok = got == p.forventer_flade
        rigtige += ok
        pr_klasse.setdefault(p.klasse, {"n": 0, "rigtige": 0})
        pr_klasse[p.klasse]["n"] += 1
        pr_klasse[p.klasse]["rigtige"] += ok
        if got and not p.forventer_flade:
            unodvendige.append(p.id)
        if not got and p.forventer_flade:
            manglende.append(p.id)
    return {
        "n": n,
        "negative_kontroller": len(neg),
        "positive": len(pos),
        "praecision_pct": round(100.0 * rigtige / n, 1) if n else 0.0,
        "unoedvendige_visuelle_pct": (
            round(100.0 * len(unodvendige) / len(neg), 1) if neg else 0.0
        ),
        "unoedvendige_visuelle": unodvendige,
        "manglende_visuelle": manglende,
        "pr_klasse": pr_klasse,
        "adoption_indgaar_i_kvalitet": False,
    }


if __name__ == "__main__":  # pragma: no cover
    import json
    print(json.dumps(evaluer(), ensure_ascii=False, indent=2))
