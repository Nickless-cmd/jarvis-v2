"""Ét afgrænset reparationskald for flader degraderet i den agentiske gren.

Gaten frigiver markøren straks og gemmer den rå blok og validatorens fejl på
turen. Inden turen gemmes, sendes blokkene samlet til ``korriger_flader`` — ét
kald pr. tur, intet genforsøg — og en repareret blok sættes ind PÅ markørens
plads. Ingen ny blok og ingen ny svargrænse. Ved enhver tvivl bliver markøren
stående.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from functools import partial
from typing import AsyncIterator

from core.services.flade_stream_gate import _DEGRADERET, FladeFejl, FladeReleaseGate

logger = logging.getLogger(__name__)

#: Længste ventetid på reparationen før markøren accepteres.
_FRIST_S = 45.0

_TYPE_FACIT = (
    "Hver blok er ét JSON-objekt med feltet `type` på topniveau, som navngiver "
    "en af fladetyperne nedenfor. Returnér blokkene i samme antal og rækkefølge.\n"
)


def _vaelg(poster: list[tuple[str, FladeFejl]]) -> list[tuple[str, FladeFejl]]:
    """De poster der har en hel blok og kan være i ét kald uden at blive klippet."""
    from core.services.flade_korrektion import _MAX_KONTEKST

    valgt: list[tuple[str, FladeFejl]] = []
    brugt = 0
    for post in poster:
        laengde = len(post[1].blok) + 2
        if post[1].blok and brugt + laengde <= _MAX_KONTEKST:
            valgt.append(post)
            brugt += laengde
    return valgt


def _flade_data(blok: str) -> object | None:
    """Parse one fenced surface without normalising or inventing values."""
    from core.services.jarvis_ui_guard import _FENCE_BLOK

    match = _FENCE_BLOK.fullmatch(blok)
    if not match:
        return None
    try:
        return json.loads(match.group(1).strip())
    except (TypeError, ValueError):  # Ugyldig JSON er netop signalet: ingen parsedata.
        return None


def _bevarer_data(original: str, rettet: str) -> bool:
    """Accept only structural repair; every original path and value stays put."""
    foer, efter = _flade_data(original), _flade_data(rettet)
    if not isinstance(efter, dict):
        return False
    if isinstance(foer, dict):
        # A missing discriminator is structural and can be added. Everything
        # else is source data: moving, deleting, or inventing it is rejected.
        tilladte_tilfoejelser = {'type'} if 'type' not in foer else set()
        return foer == {key: value for key, value in efter.items()
                        if key not in tilladte_tilfoejelser}
    # Malformed JSON cannot supply paths, but its scalar token order is still
    # observable. Structural punctuation may be repaired; every key and value
    # must otherwise remain byte-identical and in the same order.
    token = re.compile(r'"(?:\\.|[^"\\])*"|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?|true|false|null')
    original_tokens = token.findall(original)
    corrected_tokens = token.findall(rettet)
    if '"type"' not in original_tokens and len(corrected_tokens) >= 2:
        if corrected_tokens[0] == '"type"':
            corrected_tokens = corrected_tokens[2:]
    return bool(original_tokens) and original_tokens == corrected_tokens


def _deterministisk_reparation(blok: str, run_id: str) -> str | None:
    """Add only an unambiguous missing discriminator; never synthesize data."""
    data = _flade_data(blok)
    if not isinstance(data, dict) or 'type' in data:
        return None
    fladetype = None
    if isinstance(data.get('columns'), list) and isinstance(data.get('rows'), list):
        fladetype = 'table'
    elif isinstance(data.get('items'), list) and data['items'] and all(
        isinstance(item, dict) and 'label' in item and 'value' in item
        for item in data['items']
    ):
        fladetype = 'stats'
    if fladetype is None:
        return None
    kandidat = '```jarvis-ui\n' + json.dumps(
        {'type': fladetype, **data}, ensure_ascii=False, separators=(',', ':'),
    ) + '\n```'
    return kandidat if _certificér(kandidat, [blok], run_id) == [kandidat] else None


def _certificér(tekst: str, originaler: list[str], run_id: str) -> list[str | None]:
    """Fresh fail-closed validation plus exact source-data conservation."""
    from core.services.jarvis_ui_guard import _FENCE_BLOK

    blokke = [m.group(0) for m in _FENCE_BLOK.finditer(tekst)]
    if len(blokke) != len(originaler):
        return [None] * len(originaler)
    ud: list[str | None] = []
    for original, blok in zip(originaler, blokke):
        gate = FladeReleaseGate(run_id=run_id, fail_closed=True)
        frigivet = gate.feed(blok) + gate.flush()
        ud.append(frigivet if not gate.degraderet and _bevarer_data(original, frigivet) else None)
    return ud


def _indsaet(
    tekst: str, bindinger: list[dict], erstatninger: dict[str, str], blok_id: str | None = None,
) -> tuple[str, list[dict]]:
    """Sæt hver reparation ind på den markør dens ``surface_id`` er bundet til.

    Returnerer ny tekst og nye bindinger. En repareret flade beholder sin
    identitet på blokken, men har ingen markør (``nr``) længere; de tilbageværende
    markørers ``nr`` rykkes ned. Uden en binding røres intet.

    ``nr`` er kun markørens plads INDEN FOR blokken (markørerne er ens strenge og
    kan ikke skelnes på anden måde). Hvilken binding der må røre blokken afgøres af
    identiteten: en binding der bærer en andens ``blok_id`` hører ikke til denne
    tekst, og dens ``nr`` må hverken udløse en ændring eller tælle med i forskydningen.
    """
    def min_egen(b: dict) -> bool:
        return blok_id is None or b.get('blok_id') in (None, blok_id)

    dele = tekst.split(_DEGRADERET)
    ved_nr = {b['nr']: erstatninger[b['surface_id']] for b in bindinger
              if 'nr' in b and min_egen(b) and b['surface_id'] in erstatninger
              and b['nr'] < len(dele) - 1}
    samlet = dele[0]
    for nr, del_ in enumerate(dele[1:]):
        samlet += ved_nr.get(nr, _DEGRADERET) + del_
    nye = []
    for b in bindinger:
        if 'nr' in b and min_egen(b):
            if b['nr'] in ved_nr:
                b = {k: v for k, v in b.items() if k != 'nr'}
            else:
                b = {**b, 'nr': b['nr'] - sum(n < b['nr'] for n in ved_nr)}
        nye.append(b)
    return samlet, nye


def _bundne(bindinger: list[dict]) -> set[str]:
    return {b['surface_id'] for b in bindinger if 'nr' in b}


async def reparer_degraderede(
    run, *, turn, controller, base_messages: list[dict], provider: str, model: str,
) -> AsyncIterator[str]:
    """Reparér turens degraderede flader på stedet. Yielder SSE-frames; fail-open."""
    arbejde = list(turn.flade_fejl_arbejde)
    levering = list(turn.flade_fejl_levering)
    turn.flade_fejl_arbejde.clear()
    turn.flade_fejl_levering.clear()
    if not (arbejde or levering) or turn.delivery_status != "completed":
        return
    try:
        blokke = turn.arbejds_tekstblokke()
        # Kun flader med en binding til en konkret markør kan repareres. En
        # kasseret rundes blokke (og dermed bindinger) er væk sammen med den.
        i_blokke = set().union(*(_bundne(b.get("flade_bindinger", [])) for b in blokke))
        poster: list[tuple[str, FladeFejl]] = [
            ("arbejde", f) for f in arbejde if f.surface_id in i_blokke]
        if turn.delivery_source != "declared":
            i_levering = _bundne(turn.flade_bindinger_levering)
            poster += [("levering", f) for f in levering if f.surface_id in i_levering]
        valgt = _vaelg(poster)
        if not valgt:
            return

        from core.services.visible_run_wire import _sse
        run_id = str(run.run_id or "")
        reparationer: list[tuple[tuple[str, FladeFejl], str]] = []
        modelposter = []
        for post in valgt:
            mekanisk = _deterministisk_reparation(post[1].blok, run_id)
            if mekanisk:
                reparationer.append((post, mekanisk))
            else:
                modelposter.append(post)

        if modelposter:
            from core.services.flade_korrektion import korriger_flader
            from core.services.visible_followup import stream_visible_followup
            from core.services.visible_runs import touch_active_visible_run
            from core.tools.surface_tools import _INDHOLD_BESKRIVELSE

            original = "\n\n".join(p[1].blok for p in modelposter)
            kald = asyncio.ensure_future(asyncio.to_thread(partial(
                korriger_flader,
                original,
                [f"blok {n}: {p[1].fejl}" for n, p in enumerate(modelposter, 1)],
                stream_followup=stream_visible_followup,
                provider=provider,
                model=model,
                base_messages=base_messages,
                run_id=run_id,
                session_id=str(run.session_id or ""),
                skema=_TYPE_FACIT + _INDHOLD_BESKRIVELSE,
            )))
            start = time.monotonic()
            while not kald.done():
                await asyncio.wait({kald}, timeout=min(5.0, _FRIST_S))
                if kald.done():
                    break
                forloebet = time.monotonic() - start
                if controller.is_cancelled() or forloebet >= _FRIST_S:
                    kald.cancel()  # tråden løber ud; resultatet bruges ikke
                    return
                touch_active_visible_run(run.run_id)
                yield _sse("heartbeat", {"type": "heartbeat", "run_id": run.run_id,
                                         "phase": "flade_repair", "elapsed_s": int(forloebet)})
            rettet = kald.result()
            if rettet != original and not controller.is_cancelled():
                nye = _certificér(rettet, [p[1].blok for p in modelposter], run_id)
                reparationer.extend((post, ny) for post, ny in zip(modelposter, nye) if ny)

        til_arbejde = {p[1].surface_id: ny for p, ny in reparationer if p[0] == "arbejde"}
        til_levering = {p[1].surface_id: ny for p, ny in reparationer if p[0] == "levering"}
        if not (til_arbejde or til_levering):
            return

        for blok in blokke:
            bindinger = blok.get("flade_bindinger", [])
            if not _bundne(bindinger) & til_arbejde.keys():
                continue
            gammel = str(blok.get("text") or "")
            blok["text"], blok["flade_bindinger"] = _indsaet(
                gammel, bindinger, til_arbejde, blok.get("blok_id"))
            # Deklareret svar: leveringsteksten ER arbejdsblokken (strippet).
            if turn.delivery_source == "declared" and turn.delivery_text == gammel.strip():
                turn.delivery_text = blok["text"].strip()
        if til_levering:
            turn.delivery_text, turn.flade_bindinger_levering = _indsaet(
                turn.delivery_text, turn.flade_bindinger_levering, til_levering)

        try:
            from core.services.flade_server_taeller import noter
            for _ in range(len(til_arbejde) + len(til_levering)):
                noter("repareret", run_id=str(run.run_id or ""))
        except Exception:
            logger.debug("flade_runde_repair: kunne ikke tælle")

        # One event per stable surface. The v2 translator resolves the producer
        # identity to its proven wire block/UTF-16 coordinates.
        for (_, fejl), ny in reparationer:
            if not fejl.surface_id:
                continue
            yield _sse("scan_correction", {
                "type": "scan_correction", "run_id": run.run_id,
                "surface_id": fejl.surface_id, "revision": fejl.revision,
                "start": fejl.start, "end": fejl.end,
                "previous": _DEGRADERET, "corrected": ny,
                "reason": "server_validation",
            })
    except Exception:
        logger.warning("flade_runde_repair: reparationen fejlede", exc_info=True)
