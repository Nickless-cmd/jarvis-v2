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
import os
import time
from typing import Any, Iterable

from core.tools.operational_core_tools import (
    OperationalCoreError,
    index_catalog_definitions,
    resolve_required_in_catalog,
)

logger = logging.getLogger(__name__)


def _navn(d: dict[str, Any]) -> str:
    return str((d.get("function") or d).get("name") or "")


def _session_extras(catalog: set[str]) -> set[str]:
    """Keep the PTC entry promised by the prompt available even on an old pin."""
    from core.tools.copilot_tool_pruning import flag_gated_pilot_names

    return (set(flag_gated_pilot_names()) | {"run_code"}) & catalog


# Hvilke saet af uleverbare garanterede er allerede meldt i denne proces. Uden
# dedup ville hver agentisk runde (median 9 pr. tur) gentage samme advarsel.
_MELDT: set[frozenset[str]] = set()


def _meld_uleverbare(alle: list[dict[str, Any]], eget: list[dict[str, Any]], *, chat_scope: bool = False) -> None:
    """Meld HOEJT de garanterede som scopets katalog ikke kan baere.

    `_med_garanterede` lover navne; arrayet kan kun bestaa af definitioner fra
    `alle` eller `eget`. Resten faldt foer lydloest ud (maalt 16/11-2026: 23 i
    chat, 31 i code, heriblandt `load_more_tools`). Arrayet aendres IKKE her —
    det er cache-noeglen — der meldes kun, én gang pr. saet pr. proces.
    """
    try:
        from core.services.session_tool_pin import uleverbare_garanterede
        tabte = uleverbare_garanterede({_navn(d) for d in alle} | {_navn(d) for d in eget}, chat_scope=chat_scope)
        if not tabte or frozenset(tabte) in _MELDT:
            return
        _MELDT.add(frozenset(tabte))
        logger.warning(
            "garanterede vaerktoejer uden for scopets katalog (%d) — kan ikke "
            "materialiseres i arrayet: %s", len(tabte), ", ".join(tabte))
    except Exception as exc:  # en melding maa aldrig koste turen dens vaerktoejer
        logger.debug("melding af uleverbare garanterede fejlede: %s", exc)


def _injected_definitions(
    by_name: dict[str, dict[str, Any]],
    *,
    registered_names: Iterable[str] | None = None,
) -> list[dict[str, Any]]:
    """Pruner-injicerede definitioner (aktuelt kun `call_loaded_tool`) som
    ikke allerede ligger i kataloget, under hensyn til `registered_names`."""
    from core.tools.kaldt_vaerktoej import DEFINITION as _KALD_DEF, KALD_NAVN as _KALD_NAVN

    if _KALD_NAVN in by_name:
        return []
    if registered_names is not None:
        reg_set = {str(n).strip() for n in registered_names if str(n).strip()}
        if _KALD_NAVN not in reg_set:
            return []
    return [_KALD_DEF]


def _filtrer(
    alle: list[dict[str, Any]],
    saet: set[str],
    eget: list[dict[str, Any]],
    *,
    by_name: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Katalog-rækkefølgen, filtreret på navn — og med prunerens egne som hale.

    Rækkefølgen er ikke kosmetik: den ER cache-nøglen. To sæt med samme navne i
    to rækkefølger er to præfikser, og det dyre præfiks er hele historikken.
    `call_loaded_tool` har ingen definition i kataloget (pruneren injicerer
    den), så den — og kun den slags — hentes fra `eget` og lægges bagefter i
    sorteret, deterministisk rækkefølge.
    """
    fra_eget = {_navn(d): d for d in eget if _navn(d)}
    kilde = list(by_name.values()) if by_name is not None else alle
    ud: list[dict[str, Any]] = []
    fundet: set[str] = set()
    for d in kilde:
        n = _navn(d)
        if n and n in saet and n not in fundet:
            ud.append(d)
            fundet.add(n)
    for n in sorted(saet - fundet):
        if n in fra_eget:
            ud.append(fra_eget[n])
            fundet.add(n)
    return ud


def vaerktoejer_for_session(
    alle: list[dict[str, Any]],
    *,
    session_id: str,
    authorized_names: Iterable[str] | None = None,
    registered_names: Iterable[str] | None = None,
) -> list[dict[str, Any]] | None:
    """Det LÅSTE værktøjssæt for sessionen — samme array som turen sender.

    Læsning uden bivirkning: `session_tool_pin.get_pinned` læser låsen,
    `resolve` ville sætte den. Forskellen betyder noget her, fordi
    cache-warmeren kalder den her funktion med en session den ikke ejer — en
    varmer må ikke låse en samtales værktøjer ud fra en tom besked.

    Returnerer ``None`` når intet er låst (eller når compaction har flyttet
    epoken, eller når en forældet lås ikke har overlap med kataloget), så
    kalderen kan falde tilbage til prunerens valg.
    """
    from core.services.visible_model_fence_seam import (
        RoutineFenceDenied,
        active_routine_tools_payload,
        assert_request_allowed,
        filter_returned_tools,
        has_active_routine_fence,
    )

    sid = str(session_id or "").strip()
    if not sid:
        assert_request_allowed(session_id=None)
        return None
    assert_request_allowed(session_id=sid)
    routine_active = has_active_routine_fence(session_id=sid)
    if routine_active:
        rutine_payload = active_routine_tools_payload(session_id=sid)
        if rutine_payload is not None:
            return filter_returned_tools(rutine_payload, session_id=sid)
    try:
        from core.services.session_tool_pin import _er_chat_scope, _med_garanterede, get_pinned
        laast = get_pinned(sid)
        if not laast:
            return None
        from core.tools.copilot_tool_pruning import required_native_tool_names
        by_name, malformed_names, unregistered_names = index_catalog_definitions(
            alle, registered_names=registered_names,
        )
        injected = _injected_definitions(by_name, registered_names=registered_names)
        deliverable = dict(by_name)
        for d in injected:
            n = _navn(d)
            if n and n not in deliverable:
                deliverable[n] = d
        resolve_required_in_catalog(
            required_native_tool_names(),
            deliverable,
            authorized_names=authorized_names,
            registered_names=registered_names,
            malformed_names=malformed_names,
            unregistered_names=unregistered_names,
        )
        leverbare = set(deliverable)
        valid_laast = [n for n in laast if n in leverbare]
        if not valid_laast:
            return None
        ekstra = _session_extras(set(by_name))
        chat_scope = _er_chat_scope(sid)
        saet = (set(_med_garanterede(valid_laast, chat_scope=chat_scope)) | ekstra) & leverbare
        _meld_uleverbare(list(by_name.values()), injected, chat_scope=chat_scope)
        ud = _filtrer(alle, saet, injected, by_name=by_name)
        # Final intersection AFTER required-core materialization; never mutates pins.
        filtered = filter_returned_tools(ud, session_id=sid)
        return filtered if routine_active else (filtered or None)
    except (OperationalCoreError, RoutineFenceDenied):
        raise
    except Exception as exc:  # en læsning maa aldrig koste kalderen dens saet
        logger.debug("laast vaerktoejssaet fejlede for %s: %s", sid, exc)
        return None


def _desk_pin(sid, allowed, extras):
    """Skip ranking only where resolve() would ignore every new candidate."""
    from core.services.session_tool_pin import get_pinned
    from core.services.visible_runs_sections.first_pass_action import desk_first_pass_active

    if os.getenv("JARVIS_DESK_PIN_FAST_PATH") == "0" or not desk_first_pass_active(sid):
        return None
    try:
        names = get_pinned(sid)  # checks the live setting and compaction epoch
        if names and set(names) <= allowed and set(extras) <= set(names):
            return names
    except Exception as exc:
        logger.debug("Desk pin unavailable (%s)", type(exc).__name__)
    return None


def validated_turn_catalog(alle, *, authorized_names=None, registered_names=None):
    """Check the live definitions before ranking, including required injected tools."""
    from core.tools.copilot_tool_pruning import required_native_tool_names

    by_name, malformed_names, unregistered_names = index_catalog_definitions(
        alle, registered_names=registered_names,
    )
    injected = _injected_definitions(by_name, registered_names=registered_names)
    deliverable = dict(by_name)
    for d in injected:
        n = _navn(d)
        if n and n not in deliverable:
            deliverable[n] = d
    resolve_required_in_catalog(
        required_native_tool_names(),
        deliverable,
        authorized_names=authorized_names,
        registered_names=registered_names,
        malformed_names=malformed_names,
        unregistered_names=unregistered_names,
    )
    return by_name, injected, deliverable


def vaerktoejer_for_turen(
    alle: list[dict[str, Any]],
    *,
    user_message: str,
    session_id: str | None,
    lane: str = "visible",
    prepared_query=None,
    run_id: str | None = None,
    authorized_names: Iterable[str] | None = None,
    registered_names: Iterable[str] | None = None,
) -> list[dict[str, Any]]:
    """Værktøjerne for DENNE tur — samme sæt i begge trin.

    Uden en session (fx cache-warmeren) er svaret prunerens eget valg, præcis
    som før. Self-sikker mod router-fejl: en fejl i routeren falder tilbage til
    prunerens valg, mens lukkede kapacitets- eller definitionsfejl
    (``OperationalCoreError``) propageres lukket.

    Killswitch `visible_tools_unified` læses ved HVERT kald, så den virker uden
    genstart.
    """
    from core.services.visible_model_fence_seam import (
        RoutineFenceDenied,
        active_routine_tools_payload,
        assert_request_allowed,
        filter_returned_tools,
        has_active_routine_fence,
    )
    from core.services.run_autonomy_context import is_autonomous
    from core.tools.copilot_tool_pruning import select_tools_for_visible

    assert_request_allowed(session_id=session_id)
    from core.services.voice_conversation import is_reply
    if is_reply():
        return []
    routine_active = has_active_routine_fence(session_id=session_id)
    if routine_active:
        rutine_payload = active_routine_tools_payload(session_id=session_id)
        if rutine_payload is not None:
            return filter_returned_tools(rutine_payload, session_id=session_id)

    def _fallback_visible() -> list[dict[str, Any]]:
        return select_tools_for_visible(
            alle,
            user_message=user_message,
            session_id=session_id,
            authorized_names=authorized_names,
            registered_names=registered_names,
        )

    def _finalize(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return filter_returned_tools(items, session_id=session_id)

    if not session_id:
        return _finalize(_fallback_visible())

    by_name, injected, deliverable = validated_turn_catalog(
        alle, authorized_names=authorized_names, registered_names=registered_names,
    )

    try:
        from core.runtime.settings import load_settings
        settings = load_settings()
        if not settings.visible_tools_unified:
            return _finalize(_fallback_visible())
        from core.services.session_tool_pin import (
            _er_chat_scope,
            _med_garanterede,
            pin_enabled,
            get_pinned,
            resolve as _pin_resolve,
        )
        from core.services.tool_router import record_session_pin, select_tools as _router
        started = time.monotonic()
        fra_katalog = set(by_name)
        leverbare = set(deliverable)
        ekstra = tuple(sorted(_session_extras(fra_katalog)))
        restricted = routine_active or is_autonomous() or lane == "autonomous"
        locked = None
        if not restricted and lane == "visible" and getattr(settings, "tool_router_enabled", False):
            locked = _desk_pin(str(session_id), leverbare, ekstra)
        if locked is not None:
            navne = locked
        else:
            valg = _router(
                user_message=user_message,
                session_id=str(session_id),
                lane=str(lane or "visible"),
                run_id=run_id,
                **({"prepared_query": prepared_query} if prepared_query is not None and not restricted else {}),
            )
            if valg.fallback_used:
                valid_existing = [n for n in get_pinned(str(session_id)) if n in leverbare]
                if valid_existing:
                    kandidater = valid_existing
                else:
                    eget = _fallback_visible()
                    kandidater = [_navn(d) for d in eget]
            else:
                kandidater = list(valg.selected_names or [])
            # A temporary restriction must never prune or seed the shared session pin.
            if restricted:
                existing_pin = [n for n in get_pinned(str(session_id)) if n in leverbare]
                navne = existing_pin if existing_pin else list(kandidater)
            else:
                navne, _kilde = _pin_resolve(
                    str(session_id), kandidater, extra_required=ekstra, allowed_names=leverbare,
                )
        chat_scope = pin_enabled() and _er_chat_scope(str(session_id))
        saet = (set(navne) | set(_med_garanterede([], chat_scope=chat_scope)) | set(ekstra)) & leverbare
        ud = _filtrer(alle, saet, injected, by_name=by_name)
        _meld_uleverbare(list(by_name.values()), injected, chat_scope=chat_scope)
        result = _finalize(ud if ud else _fallback_visible())
        if locked is not None:
            record_session_pin([_navn(d) for d in result], user_message=user_message,
                               session_id=str(session_id), lane=lane, run_id=run_id,
                               elapsed_ms=int((time.monotonic() - started) * 1000))
        return result
    except (OperationalCoreError, RoutineFenceDenied):
        raise
    except Exception as exc:  # en forening maa aldrig koste turen dens vaerktoejer
        logger.debug("forenet vaerktoejssaet fejlede, bruger foerste pas: %s", exc)
        return _finalize(_fallback_visible())
