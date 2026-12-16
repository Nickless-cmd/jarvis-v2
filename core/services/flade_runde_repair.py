"""Ét afgrænset reparationskald for flader degraderet i den agentiske gren.

Gaten frigiver markøren straks og gemmer den rå blok og validatorens fejl på
turen. Inden turen gemmes, sendes blokkene samlet til ``korriger_flader`` — ét
kald pr. tur, intet genforsøg — og en repareret blok sættes ind PÅ markørens
plads. Ingen ny blok og ingen ny svargrænse. Ved enhver tvivl bliver markøren
stående.
"""
from __future__ import annotations

import asyncio
import logging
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


def _vaelg(poster: list[tuple[str, int, FladeFejl]]) -> list[tuple[str, int, FladeFejl]]:
    """De poster der har en hel blok og kan være i ét kald uden at blive klippet."""
    from core.services.flade_korrektion import _MAX_KONTEKST

    valgt: list[tuple[str, int, FladeFejl]] = []
    brugt = 0
    for post in poster:
        laengde = len(post[2].blok) + 2
        if post[2].blok and brugt + laengde <= _MAX_KONTEKST:
            valgt.append(post)
            brugt += laengde
    return valgt


def _certificér(tekst: str, antal: int, run_id: str) -> list[str | None]:
    """Ny validering: hver reparerede blok gennem en frisk fail-closed gate."""
    from core.services.jarvis_ui_guard import _FENCE_BLOK

    blokke = [m.group(0) for m in _FENCE_BLOK.finditer(tekst)]
    if len(blokke) != antal:
        return [None] * antal
    ud: list[str | None] = []
    for blok in blokke:
        gate = FladeReleaseGate(run_id=run_id, fail_closed=True)
        frigivet = gate.feed(blok) + gate.flush()
        ud.append(None if gate.degraderet else frigivet)
    return ud


def _indsaet(tekster: list[str], erstatninger: dict[int, str]) -> list[str]:
    """Erstat markør nr. k (talt på tværs af ``tekster``) med ``erstatninger[k]``."""
    nr = 0
    ud: list[str] = []
    for tekst in tekster:
        dele = tekst.split(_DEGRADERET)
        samlet = dele[0]
        for del_ in dele[1:]:
            samlet += erstatninger.get(nr, _DEGRADERET) + del_
            nr += 1
        ud.append(samlet)
    return ud


def _tekst_rettelser(foer: list[dict], efter: list[dict]) -> list[dict]:
    """Tekstblokke der ændrede sig, adresseret med klientens blokindeks."""
    ud: list[dict] = []
    for index, (gammel, ny) in enumerate(zip(foer, efter)):
        if gammel.get("type") != "text" or ny.get("type") != "text":
            continue
        gammel_tekst = str(gammel.get("text") or "")
        ny_tekst = str(ny.get("text") or "")
        if gammel_tekst != ny_tekst:
            ud.append({"index": index, "corrected": ny_tekst})
    return ud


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
        # Passer antallet af markører ikke med antallet af poster (fx kasseret
        # retry-forsøg), kan vi ikke vide hvilken der er hvilken: rør intet.
        poster: list[tuple[str, int, FladeFejl]] = []
        if sum(str(b.get("text") or "").count(_DEGRADERET) for b in blokke) == len(arbejde):
            poster += [("arbejde", i, f) for i, f in enumerate(arbejde)]
        if (turn.delivery_source != "declared"
                and turn.delivery_text.count(_DEGRADERET) == len(levering)):
            poster += [("levering", i, f) for i, f in enumerate(levering)]
        valgt = _vaelg(poster)
        if not valgt:
            return

        from core.services.flade_korrektion import korriger_flader
        from core.services.visible_followup import stream_visible_followup
        from core.services.visible_run_wire import _sse
        from core.services.visible_runs import touch_active_visible_run
        from core.tools.surface_tools import _INDHOLD_BESKRIVELSE

        original = "\n\n".join(p[2].blok for p in valgt)
        kald = asyncio.ensure_future(asyncio.to_thread(partial(
            korriger_flader,
            original,
            [f"blok {n}: {p[2].fejl}" for n, p in enumerate(valgt, 1)],
            stream_followup=stream_visible_followup,
            provider=provider,
            model=model,
            base_messages=base_messages,
            run_id=str(run.run_id or ""),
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
        if rettet == original or controller.is_cancelled():
            return
        nye = _certificér(rettet, len(valgt), str(run.run_id or ""))

        til_arbejde = {p[1]: ny for p, ny in zip(valgt, nye) if ny and p[0] == "arbejde"}
        til_levering = {p[1]: ny for p, ny in zip(valgt, nye) if ny and p[0] == "levering"}
        if not (til_arbejde or til_levering):
            return

        blokke_foer = [dict(b) for b in turn.build_blocks("")]
        gamle = [str(b.get("text") or "") for b in blokke]
        for blok, gammel, ny in zip(blokke, gamle, _indsaet(gamle, til_arbejde)):
            if ny == gammel:
                continue
            blok["text"] = ny
            # Deklareret svar: leveringsteksten ER arbejdsblokken (strippet).
            if turn.delivery_source == "declared" and turn.delivery_text == gammel.strip():
                turn.delivery_text = ny.strip()
        if til_levering:
            turn.delivery_text = _indsaet([turn.delivery_text], til_levering)[0]

        try:
            from core.services.flade_server_taeller import noter
            for _ in range(len(til_arbejde) + len(til_levering)):
                noter("repareret", run_id=str(run.run_id or ""))
        except Exception:
            logger.debug("flade_runde_repair: kunne ikke tælle")

        # Reparationen kan ændre både en arbejdsblok og terminal levering. Den
        # gamle event bar kun den sidste tekstblok; live-visningen beholdt så
        # markøren i tidligere blokke indtil reload. Send alle ændrede indeks,
        # men behold `corrected` som bagudkompatibel sidste-blok-værdi.
        rettelser = _tekst_rettelser(blokke_foer, turn.build_blocks(""))
        if rettelser:
            yield _sse("scan_correction", {
                "type": "scan_correction", "run_id": run.run_id,
                "corrected": rettelser[-1]["corrected"],
                "replacements": rettelser,
            })
    except Exception:
        logger.warning("flade_runde_repair: reparationen fejlede", exc_info=True)
