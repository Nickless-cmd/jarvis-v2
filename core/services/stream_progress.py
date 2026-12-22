"""Fremdriftsramme til stream v2: klienten skal se at noget sker FOER foerste token.

MAALT 21/12-2026 paa CT105: en prompt-opbygning tog 31,3 s (``frame_ms=18917``) og foerste
token kom efter 33,5 s. Intet naaede klienten i mellemtiden — ping (5 s keepalive) viser
intet — saa brugeren sendte "forsaet" to gange til.

Rammen er et ``system_event`` med ``kind: working_step``. Desk-klienten laeser allerede
``detail`` ind i ``workingStep`` (``streamReducer.ts``), saa der skal ingen ny klient til.
``project_sse_stream`` har en streng tilladelsesliste der udelader ALLE ``working_step`` som
``projection_omitted`` — men den koerer KUN naar pilot-flaget
``_unclassified_checkpoint_restricted()`` er tændt (maalt: i produktion slipper rigtige
``working_step``-rammer igennem). Projektionen har derfor en snaever undtagelse for praecis
den form der bygges her (``is_progress_payload``), saa fremdriften overlever hvis flaget
tændes — og ingen anden ``working_step``-form slippes igennem.

Teksten er en fast liste, aldrig fri tekst: serverens egne thinking-detaljer er interne
og maa ikke lække til klienten (se kommentaren i ``streamReducer.ts``).
"""
from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator, Callable
from typing import Any

#: De eneste tekster en fremdriftsramme maa bære. Projektionen afviser alt andet.
PROGRESS_DETAILS: tuple[str, ...] = ("Samler kontekst…",)
PROGRESS_ACTION = "forbereder"

#: Hvor længe der ventes paa foerste indhold, foer den foerste ramme sendes, og hvor tit den
#: gentages (saa tallet taeller og klienten kan se at forbindelsen lever).
AFTER_S = 1.5
EVERY_S = 5.0
_MAX_ELAPSED_S = 3600


def progress_frame(elapsed_s: float) -> str:
    """SSE-ramme med fast tekst og antal sekunder siden turen startede.

    UDEN ``run_id`` — bevidst. MAALT 21/12-2026 i desk-klienten: serverens egne rammer
    (``run``, ``round_start``, ``working_step``) bærer det INDRE run-id, mens ``message_start``
    bærer wrapperens. Reduceren saetter ``activeRunId`` fra ``run``-rammen og kasserer enhver
    ``working_step`` hvis ``run_id`` afviger (``streamReducer.ts``); en ramme med wrapperens id
    blev derfor aldrig vist. Uden ``run_id`` er der intet at afvise paa, og strømmen er alligevel
    bundet til ét run."""
    payload = {
        "action": PROGRESS_ACTION,
        "status": "running",
        "detail": PROGRESS_DETAILS[0],
        # Mobil-reduceren (apps/mobile/src/lib/streamReducer.ts) tæller ellers enhver
        # working_step med action != "thinking" som et ÆGTE værktøjskald og ville vise
        # «forbereder» som et værktøjstrin. Serverens eget flag afgør det.
        "er_vaerktoej": False,
        "elapsed_s": max(0, min(int(elapsed_s), _MAX_ELAPSED_S)),
    }
    data = {"type": "system_event", "kind": "working_step", "payload": payload}
    return f"event: system_event\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def is_progress_payload(payload: Any) -> bool:
    """Er ``payload`` PRAECIS en fremdriftsramme?

    Fast tekst, intet run-id og intet tool_id, og et heltal (ikke bool) for sekunderne. Alt
    andet — andre ``working_step``-former, fri tekst — er ikke en fremdriftsramme."""
    if not isinstance(payload, dict):
        return False
    elapsed = payload.get("elapsed_s")
    return (
        not payload.get("run_id")
        and payload.get("action") == PROGRESS_ACTION
        and payload.get("status") == "running"
        and payload.get("detail") in PROGRESS_DETAILS
        and payload.get("tool_id") is None
        and payload.get("er_vaerktoej") is False
        and isinstance(elapsed, int)
        and not isinstance(elapsed, bool)
        and 0 <= elapsed <= _MAX_ELAPSED_S
    )


def _is_content(frame: str) -> bool:
    """Er det modellens FAKTISKE output (en content_block-ramme)?

    MAALT 21/12-2026 paa CT105: serveren sender ``run``, ``round_start`` og
    ``working_step`` («Thinking via …») inden for 0,7 s, men foerste modelblok foerst efter
    ca. 11 s. De er systemrammer, ikke indhold — talte de med, stoppede fremdriften straks
    og klienten saa kun «Tænker» i hele ventetiden."""
    return "event: content_block_" in frame[:200]


async def with_progress(
    source: AsyncIterator[str],
    run_id: str,
    *,
    after_s: float = AFTER_S,
    every_s: float = EVERY_S,
    clock: Callable[[], float] = time.monotonic,
) -> AsyncIterator[str]:
    """Send ``source`` videre uaendret, og indsaet en fremdriftsramme mens der ventes paa
    foerste indhold. Efter foerste indholds-ramme gør wrapperen intet mere.

    ``source.__anext__()`` genbruges mellem ventetiderne i stedet for at blive aflyst af en
    timeout: en aflyst ``__anext__`` ville lukke kilde-generatoren midt i en tur."""
    it = source.__aiter__()
    started = clock()
    next_progress = after_s
    has_content = False
    pending: asyncio.Future | None = None
    try:
        while True:
            if pending is None:
                pending = asyncio.ensure_future(it.__anext__())
            timeout = None if has_content else max(0.0, next_progress - (clock() - started))
            done, _ = await asyncio.wait({pending}, timeout=timeout)
            if not done:
                yield progress_frame(clock() - started)
                next_progress += every_s
                continue
            task, pending = pending, None
            try:
                frame = task.result()
            except StopAsyncIteration:  # kilden er slut — normal afslutning, ikke en fejl
                return
            if not has_content and _is_content(frame):
                has_content = True
            yield frame
    finally:
        if pending is not None:
            # Den aflyste __anext__ skal naa at rulle tilbage FOER kilden lukkes; ellers
            # fejler aclose() med «asynchronous generator is already running».
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
        aclose = getattr(source, "aclose", None)
        if aclose is not None:
            await aclose()
