"""Ét værktøjssæt for HELE turen — begge trin ser det samme.

En tur har to trin. Første pas læser brugerens besked og beslutter hvad der
skal gøres; de agentiske runder udfører det. De fik hvert sit sæt:

    første pas:        `copilot_tool_pruning.select_tools_for_visible`  (48)
    agentiske runder:  `tool_router.select_tools` + `session_tool_pin`  (~119)

Og sættene var **ikke indlejrede**. Målt 30/9-2026: 77 værktøjer kunne kun
kaldes i runderne, og 6 kun i første pas — heriblandt `read_tool_result`, som
læser resultater fra andre værktøjer og manglede netop i de runder hvor
resultater læses.

Målt samtidig: **95 % af alle ture har mere end én runde** (median 9,
gennemsnit 13,2). Den lille første kasse sparer derfor noget på 5 % af turene
og tvinger en omvej i de øvrige 95 %, hvor det store array alligevel sendes fra
runde 1. Forenet sender vi ét array pr. tur i stedet for to, og prosa-turene
rammer samme varme præfiks som resten.

## Retningen er hele pointen

Foreningen går mod **routerens** sæt, ikke mod de 48. Omvendt ville første pas
sætte session-låsen til sine 48, og så fik de agentiske runder også kun 48 i
stedet for ~119 — en tavs kapabilitets-nedskæring, og præcis den forkerte vej.

## Hvorfor det ligger her og ikke i pruneren

`select_tools_for_visible` er en REN funktion af sine argumenter, og det er
værd at bevare: cache-warmeren kalder den, og den skal kunne testes uden en
router og en database. Lagde man foreningen derind, blev et DB-opslag skjult
inde i en «pruning»-funktion — og to eksisterende tests faldt på præcis det.
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def _navn(d: dict[str, Any]) -> str:
    return str((d.get("function") or d).get("name") or "")


# Hvilke saet af uleverbare garanterede er allerede meldt i denne proces. Uden
# dedup ville hver agentisk runde (median 9 pr. tur) gentage samme advarsel.
_MELDT: set[frozenset[str]] = set()


def _meld_uleverbare(alle: list[dict[str, Any]], eget: list[dict[str, Any]]) -> None:
    """Meld HOEJT de garanterede som scopets katalog ikke kan baere.

    `_med_garanterede` lover navne; arrayet kan kun bestaa af definitioner fra
    `alle` eller `eget`. Resten faldt foer lydloest ud (maalt 16/11-2026: 23 i
    chat, 31 i code, heriblandt `load_more_tools`). Arrayet aendres IKKE her —
    det er cache-noeglen — der meldes kun, én gang pr. saet pr. proces.
    """
    try:
        from core.services.session_tool_pin import uleverbare_garanterede
        tabte = uleverbare_garanterede({_navn(d) for d in alle} | {_navn(d) for d in eget})
        if not tabte or frozenset(tabte) in _MELDT:
            return
        _MELDT.add(frozenset(tabte))
        logger.warning(
            "garanterede vaerktoejer uden for scopets katalog (%d) — kan ikke "
            "materialiseres i arrayet: %s", len(tabte), ", ".join(tabte))
    except Exception as exc:  # en melding maa aldrig koste turen dens vaerktoejer
        logger.debug("melding af uleverbare garanterede fejlede: %s", exc)


def _filtrer(
    alle: list[dict[str, Any]],
    saet: set[str],
    eget: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Katalog-rækkefølgen, filtreret på navn — og med prunerens egne som hale.

    Rækkefølgen er ikke kosmetik: den ER cache-nøglen. To sæt med samme navne i
    to rækkefølger er to præfikser, og det dyre præfiks er hele historikken.
    `call_loaded_tool` har ingen definition i kataloget (pruneren injicerer
    den), så den — og kun den slags — hentes fra `eget` og lægges bagefter.
    """
    fra_eget = {_navn(d): d for d in eget}
    ud = [d for d in alle if _navn(d) in saet]
    for n in saet - {_navn(d) for d in ud}:
        if n in fra_eget:
            ud.append(fra_eget[n])
    return ud or eget


def vaerktoejer_for_session(
    alle: list[dict[str, Any]],
    *,
    session_id: str,
) -> list[dict[str, Any]] | None:
    """Det LÅSTE værktøjssæt for sessionen — samme array som turen sender.

    Læsning uden bivirkning: `session_tool_pin.get_pinned` læser låsen,
    `resolve` ville sætte den. Forskellen betyder noget her, fordi
    cache-warmeren kalder den her funktion med en session den ikke ejer — en
    varmer må ikke låse en samtales værktøjer ud fra en tom besked.

    Returnerer ``None`` når intet er låst (eller når compaction har flyttet
    epoken), så kalderen kan falde tilbage til prunerens valg.
    """
    sid = str(session_id or "").strip()
    if not sid:
        return None
    try:
        from core.services.session_tool_pin import _med_garanterede, get_pinned
        laast = get_pinned(sid)
        if not laast:
            return None
        from core.tools.copilot_tool_pruning import select_tools_for_visible
        eget = select_tools_for_visible(alle, user_message="", session_id=None)
        _meld_uleverbare(alle, eget)
        return _filtrer(alle, set(_med_garanterede(laast)), eget)
    except Exception as exc:  # en læsning maa aldrig koste kalderen dens saet
        logger.debug("laast vaerktoejssaet fejlede for %s: %s", sid, exc)
        return None


def vaerktoejer_for_turen(
    alle: list[dict[str, Any]],
    *,
    user_message: str,
    session_id: str | None,
    lane: str = "visible",
    run_id: str | None = None,
) -> list[dict[str, Any]]:
    """Værktøjerne for DENNE tur — samme sæt i begge trin.

    Uden en session (fx cache-warmeren) er svaret prunerens eget valg, præcis
    som før. Self-sikker: enhver fejl → prunerens valg, så en fejlet forening
    aldrig koster turen dens værktøjer.

    Killswitch `visible_tools_unified` læses ved HVERT kald, så den virker uden
    genstart.
    """
    from core.tools.copilot_tool_pruning import select_tools_for_visible

    eget = select_tools_for_visible(alle, user_message=user_message, session_id=session_id)
    if not session_id:
        return eget
    try:
        from core.runtime.settings import load_settings
        if not load_settings().visible_tools_unified:
            return eget
        from core.services.session_tool_pin import resolve as _pin_resolve
        from core.services.tool_router import select_tools as _router
        valg = _router(
            user_message=user_message,
            session_id=str(session_id),
            lane=str(lane or "visible"),
            run_id=run_id,
        )
        kandidater = (list(valg.selected_names) if not valg.fallback_used
                      else [_navn(d) for d in eget])
        # Flag-gatede pilot-vaerktoejer vinder aldrig routerens valg: kernen er
        # frekvens-drevet, saa et vaerktoej med nul kald kommer aldrig ind — og
        # en laast session ser det aldrig. De flettes ind i LAASEN (samme vej
        # som skills), filtreret paa scopets eget katalog, saa arrayet staar
        # stille fra naeste tur af.
        from core.tools.copilot_tool_pruning import flag_gated_pilot_names
        fra_katalog = {_navn(d) for d in alle}
        ekstra = tuple(sorted(flag_gated_pilot_names() & fra_katalog))
        navne, _kilde = _pin_resolve(str(session_id), kandidater, extra_required=ekstra)
        saet = set(navne)
        # `call_loaded_tool` har ingen definition i katalogets liste; pruneren
        # injicerer den. Tag den med herfra, ellers tabes dispatcheren.
        fra_eget = {_navn(d): d for d in eget}
        ud = [d for d in alle if _navn(d) in saet]
        for n in saet - {_navn(d) for d in ud}:
            if n in fra_eget:
                ud.append(fra_eget[n])
        _meld_uleverbare(alle, eget)
        return ud or eget
    except Exception as exc:  # en forening maa aldrig koste turen dens vaerktoejer
        logger.debug("forenet vaerktoejssaet fejlede, bruger foerste pas: %s", exc)
        return eget
