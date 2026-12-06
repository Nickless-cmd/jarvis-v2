"""Semantisk leverancevurdering — blev opgaven løst, ikke bare afsluttet.

Hvorfor filen findes
--------------------
Fase F gjorde et afbrudt CLI-run genoptageligt: identiteten gemmes mens det
kører, og et målt arbejdscheckpoint bevarer mandat, ændrede filer,
testudfald og uafklarede handlinger. Alt det er MEKANISK evidens — det
fortæller at processen sluttede, at filer blev rørt, og at nogle kommandoer
returnerede 0.

Det fortæller ikke om opgaven blev løst. Et run kan afslutte korrekt med
grønne tests der ikke prøver den ønskede adfærd, og det kan røre de rigtige
filer af den forkerte grund. Indtil 6/12-2026 havde Jarvis ingen dom over
det spørgsmål — kun `status: completed`, som beskriver processen.

Hvorfor ikke et regelsæt
------------------------
Det nærliggende er at tælle: grønne tests → løst, ændrede filer →
fremskridt. Det er forkert på en måde der ser rigtig ud. Et regelsæt kan
ikke se at `assert True` er grøn uden at bevise noget, eller at de ændrede
filer ligger i det forkerte modul. Det kan kun en læser af MANDATET afgøre.

Derfor er dommen et model-kald: mandatet og den målte evidens lægges frem,
og dommeren svarer med én af fire domme. Koden her bestemmer ikke
resultatet — den bestemmer hvad der er evidens nok til at SPØRGE, og
hvordan et ubrugeligt svar læses.

Fire domme, ikke to
-------------------
``solved``        evidensen understøtter at mandatet er opfyldt
``partial``       noget er gjort, men mindst ét krav er uafklaret
``not_solved``    evidensen modsiger at mandatet er opfyldt
``unverifiable``  dommeren kunne ikke afgøre det, eller svarede uden for skalaen

``unverifiable`` er hverken ja eller nej. Det er samme kontrakt som
``unknown`` i værktøjsresultaterne og ``insufficient`` i genoptag-dommen:
et svar der ikke findes må ikke læses som et svar. En dommer der fejler
giver derfor ALDRIG ``solved`` — en tavs fejl ville ellers blive til en
grøn godkendelse af alt, hvilket er den fejlform hele fase E findes for at
undgå.

Agentens egen tekst er en PÅSTAND
---------------------------------
Leverancen er det agenten SIGER den gjorde. Den lægges frem for dommeren
sammen med de målte fakta, men prompten kræver at dommen bygger på
evidensen og ikke på påstanden. Ellers ville den mest veltalende agent få
den bedste dom — og vi har allerede målt hvorfor det ikke er nok.
"""

from __future__ import annotations

import json as _json
import logging
import re
import threading
from typing import Any

logger = logging.getLogger(__name__)

#: Dommene. Rækkefølgen er IKKE en skala: ``unverifiable`` er ikke «næsten
#: solved», den er «intet svar». Kode der rangerer dem som trin vil læse en
#: manglende dom som en næsten-godkendelse.
SOLVED = "solved"
PARTIAL = "partial"
NOT_SOLVED = "not_solved"
UNVERIFIABLE = "unverifiable"
VERDICTS = (SOLVED, PARTIAL, NOT_SOLVED, UNVERIFIABLE)

#: Lofter. Mandatet er det vigtigste felt og får mest plads; resten er
#: understøttende. Uden lofter ville et langt run sprænge prompten, og
#: dommeren ville få en trunkeret evidens uden at vide det.
_MANDATE_LIMIT = 2000
_TEXT_LIMIT = 2500
_FILES_LIMIT = 40
_TESTS_LIMIT = 15

_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


def gather_delivery_evidence(
    *,
    mandate: str,
    provider: str,
    model: str,
    delivery_text: str,
    changed_files: list[str] | None = None,
    files_measured: bool = False,
    test_results: list[dict[str, Any]] | None = None,
    unresolved_actions: list[dict[str, Any]] | None = None,
    stream_parsed: bool = False,
) -> dict[str, Any]:
    """Saml de fakta dommen skal bygge på. Kaster aldrig.

    ``files_measured`` og ``stream_parsed`` følger med ind i evidensen med
    vilje. Uden dem kan en tom filliste læses som «træet var rent», og en tom
    testliste som «ingen tests fejlede» — hvor sandheden er at målingen ikke
    kunne gennemføres. Det er forskellen mellem et nul og et fravær.
    """
    filer = [str(f) for f in (changed_files or []) if str(f).strip()]
    tests = [t for t in (test_results or []) if isinstance(t, dict)]
    uafklaret = [a for a in (unresolved_actions or []) if isinstance(a, dict)]
    return {
        "mandate": str(mandate or "")[:_MANDATE_LIMIT],
        "provider": str(provider or ""),
        "model": str(model or ""),
        "delivery_text": str(delivery_text or "")[:_TEXT_LIMIT],
        "changed_files": filer[:_FILES_LIMIT],
        "changed_files_truncated": len(filer) > _FILES_LIMIT,
        "files_measured": bool(files_measured),
        "test_results": tests[:_TESTS_LIMIT],
        "unresolved_actions": uafklaret[:_TESTS_LIMIT],
        "stream_parsed": bool(stream_parsed),
    }


def _evidensblok(ev: dict[str, Any]) -> str:
    """Den målte evidens som tekst — uden at gøre et fravær til et nul."""
    linjer: list[str] = []

    if ev["files_measured"]:
        filer = ev["changed_files"]
        if filer:
            linjer.append("Ændrede filer (målt med git): " + ", ".join(filer))
            if ev["changed_files_truncated"]:
                linjer.append("(fillisten er afkortet)")
        else:
            linjer.append("Ændrede filer: ingen — worktreet var rent efter runnet.")
    else:
        linjer.append(
            "Ændrede filer: IKKE MÅLT. Et læsende run har intet worktree, og en "
            "git-fejl er ikke det samme som et rent træ."
        )

    if not ev["stream_parsed"]:
        linjer.append(
            "Værktøjsspor: KUNNE IKKE LÆSES. Fraværet af testudfald nedenfor "
            "betyder derfor ikke at ingen tests blev kørt."
        )
    elif ev["test_results"]:
        for t in ev["test_results"]:
            linjer.append(f"Test: `{t.get('command', '?')}` → {t.get('outcome', 'unknown')}")
    else:
        linjer.append("Testkørsler i sporet: ingen.")

    if ev["unresolved_actions"]:
        navne = ", ".join(str(a.get("tool") or "tool") for a in ev["unresolved_actions"])
        linjer.append(f"Kald uden resultat (uafklaret udfald): {navne}")

    return "\n".join(f"- {linje}" for linje in linjer)


def _prompt(ev: dict[str, Any]) -> str:
    return (
        "Du vurderer om en CLI-agent faktisk LØSTE den opgave den fik.\n\n"
        "MANDATET (den oprindelige opgave, ordret):\n"
        f"{ev['mandate']}\n\n"
        "MÅLT EVIDENS:\n"
        f"{_evidensblok(ev)}\n\n"
        "AGENTENS EGEN LEVERANCE — dette er en PÅSTAND, ikke evidens. Den kan "
        "være rigtig eller den kan være en beskrivelse af hvad agenten troede "
        "den gjorde:\n"
        f"{ev['delivery_text']}\n\n"
        "Afgør om evidensen understøtter at mandatet er opfyldt. Byg på "
        "evidensen, ikke på påstanden: en agent der siger «færdig» uden at "
        "evidensen viser det, har ikke løst opgaven.\n\n"
        "Svar KUN med JSON på formen:\n"
        '{"verdict": "solved|partial|not_solved|unverifiable", '
        '"reason": "<kort begrundelse, maks 25 ord>"}\n\n'
        "Brug:\n"
        "- solved: evidensen viser at mandatet er opfyldt\n"
        "- partial: noget er gjort, men mindst ét krav i mandatet er uafklaret\n"
        "- not_solved: evidensen modsiger at mandatet er opfyldt\n"
        "- unverifiable: evidensen er for tynd til at afgøre det\n"
    )


#: Hårdt loft for dommeren. En dom er en EFTERBEHANDLING: kan den ikke
#: svare i tide, er svaret ``unverifiable``, og runnet må ikke vente.
_JUDGE_TIMEOUT_S = 4.0


def judge_delivery(evidence: dict[str, Any], *, timeout_s: float = _JUDGE_TIMEOUT_S) -> dict[str, Any]:
    """Afgiv dom over leverancen. Kaster ALDRIG og blokerer ALDRIG.

    Returnerer altid en dict med ``verdict`` fra :data:`VERDICTS`. En
    dommer der ikke kan svare giver ``unverifiable`` — aldrig ``solved``.
    Standarden er den gratis lane: dommen er ikke komprimering, og et
    kvalitets-tjek må ikke blive den næste faste forbruger af den betalte
    nøgle uden for Bjørns egne ture.

    Hvorfor en tråd med tidsloft (6/12-2026)
    ----------------------------------------
    Første version kaldte modellen direkte inde i ``run_task_cli``. Det
    gjorde et CLI-run — der ellers er færdigt — afhængigt af et
    netværkskald, og målt gik de to CLI-suiter fra ~1,5 s til over 11
    minutter fordi hvert rute-test hang i provider-timeouts. En dommer er
    en efterbehandling, ikke en del af kørslen: kan den ikke svare i tide,
    er svaret ``unverifiable``, og runnet skal ikke vente på det.

    Tråden er daemon, så en hængende provider ikke holder processen i live.
    """
    kasse: dict[str, Any] = {}

    def _koer() -> None:
        kasse.update(_judge_sync(evidence))

    traad = threading.Thread(target=_koer, daemon=True, name="delivery-verdict")
    traad.start()
    traad.join(timeout_s)
    if traad.is_alive():
        # Tråden lever videre som daemon og dør med processen. Vi venter ikke
        # på den: et run må ikke hænge på en dommer der ikke svarer.
        logger.warning("leverance-dommeren svarede ikke inden for %.1f s", timeout_s)
        return _dom(UNVERIFIABLE, "judge_timeout", {})
    return kasse or _dom(UNVERIFIABLE, "judge_unavailable", {})


def _judge_sync(evidence: dict[str, Any]) -> dict[str, Any]:
    """Selve model-kaldet. Kaldes kun fra :func:`judge_delivery`s tråd.

    Kun modelkaldet står i ``try``: det er den fejl der menes — en provider
    der ikke svarer. Fejler importen i stedet, kaster tråden, ``kasse`` bliver
    tom, og :func:`judge_delivery` svarer ``judge_unavailable``. Begge veje
    ender altså i ``unverifiable``, aldrig i en godkendelse.
    """
    from core.context.compact_llm import call_compact_llm

    try:
        raw = call_compact_llm(_prompt(evidence), max_tokens=200, tillad_betalt=False)
    except Exception:  # enhver provider-fejl betyder «dommeren kunne ikke svare»
        logger.warning("leverance-dommeren kunne ikke kaldes", exc_info=True)
        return _dom(UNVERIFIABLE, "judge_unavailable", {})

    if not str(raw or "").strip():
        return _dom(UNVERIFIABLE, "judge_empty", {})

    match = _JSON_RE.search(str(raw))
    if not match:
        return _dom(UNVERIFIABLE, "judge_unparsed", {"raw": str(raw)[:200]})
    try:
        svar = _json.loads(match.group(0))
    except Exception:  # ugyldig JSON er et ubrugeligt svar, ikke en fejl der skal kaste
        return _dom(UNVERIFIABLE, "judge_unparsed", {"raw": str(raw)[:200]})
    if not isinstance(svar, dict):
        return _dom(UNVERIFIABLE, "judge_unparsed", {"raw": str(raw)[:200]})

    verdict = str(svar.get("verdict") or "").strip().lower()
    if verdict not in VERDICTS:
        # Uden for skalaen er ikke «næsten rigtigt». Et svar vi ikke kan
        # placere må ikke arves som en godkendelse.
        return _dom(UNVERIFIABLE, "verdict_out_of_scale",
                    {"raw_verdict": verdict[:40]})
    return _dom(verdict, str(svar.get("reason") or "")[:200], {})


def _dom(verdict: str, reason: str, ekstra: dict[str, Any]) -> dict[str, Any]:
    return {"verdict": verdict, "reason": reason, **ekstra}


def delivery_verdict_for_cli_run(
    *,
    mandate: str,
    provider: str,
    model: str,
    delivery_text: str,
    tool_uses: list[dict[str, Any]] | None = None,
    tool_results: list[dict[str, Any]] | None = None,
    stream_parsed: bool = False,
    changed_files: list[str] | None = None,
    files_measured: bool = False,
) -> dict[str, Any]:
    """Kør hele kæden: mål → spørg → svar. Kaster aldrig.

    Testudfaldene udledes af værktøjssporet med samme regel som checkpointet
    bruger, så en dom og et checkpoint ikke kan fortælle to forskellige
    historier om det samme run.
    """
    try:
        from core.services.agent_cli_backend import _test_udfald, _uafklarede_handlinger

        tests = _test_udfald(list(tool_uses or []), list(tool_results or []))
        uafklaret = _uafklarede_handlinger(list(tool_uses or []), list(tool_results or []))
    except Exception:
        logger.debug("kunne ikke udlede testudfald til leverance-dommen", exc_info=True)
        tests, uafklaret = [], []

    evidens = gather_delivery_evidence(
        mandate=mandate,
        provider=provider,
        model=model,
        delivery_text=delivery_text,
        changed_files=changed_files,
        files_measured=files_measured,
        test_results=tests,
        unresolved_actions=uafklaret,
        stream_parsed=stream_parsed,
    )
    return judge_delivery(evidens)
