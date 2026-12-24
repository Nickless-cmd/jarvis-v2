"""Legacy visible-run SSE encoding, extracted from visible_runs.py.

Keep serialization and presentation protocol at the wire boundary rather
than duplicating marker stripping in individual channel consumers.
"""
from __future__ import annotations

import json
import logging

logger = logging.getLogger(__name__)


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def round_complete(run_id: str, calls: list[dict]) -> str:
    """Close one executed tool batch without closing the agentic run.

    Runtime-owned: a round closes because the runtime executed and settled its
    tool batch, never because a provider invocation returned or because no
    tools happen to be pending. Presentation consumes this frame instead of
    inferring round completion from transport inactivity.
    """
    ids = [str(call["id"]) for call in calls if call.get("id")]
    return _sse("round_complete", {
        "run_id": run_id, "round_id": ids[0] if ids else "",
        "tool_use_ids": ids,
    })


def round_start(run_id: str, round_key: str, index: int) -> str:
    """Runtime-ejet fødsel af en runde (se `visible_round_identity`).

    Additiv: ældre klienter pakker ukendte events som `system_event(kind=round_start)` og ignorerer
    dem. `round_complete.round_id` er uændret (første kalds id); den autoritative identitet er
    `round_key`, som translatoren stempler på blokkene og på `round_complete`.
    """
    return _sse("round_start", {"run_id": run_id, "round_key": round_key, "round_index": int(index)})


def _flyt_release(source_text: str, parts, releases):
    """``flade_release`` omregnet til den tekst der faktisk sendes videre, eller ``None`` hvis det ikke kan gøres sikkert.

    Scanneren kan (a) fjerne svarmarkøren ``[[jarvis:answer]]`` og (b) frigive tekst den har holdt tilbage FORAN dette delta (kandidat efter en markør).
    Begge flytter offsets. Her accepteres kun: præcis én ``text``-del der ENDER med kilden uden markør; hvert offset flyttes med de markørtegn der lå
    foran det plus det foranstillede stykke, og hver flade VERIFICERES ved indholdssammenligning (``sendt[start:slut] == kilde[start:slut]``) —
    stemmer den ikke, droppes releasen. Aldrig en release der peger på forkert tekst.
    """
    from core.services.code_answer_boundary import ANSWER_MARKER
    if sum(1 for k, _ in parts if k == 'text') != 1:
        return None                                           # flere tekstdele: offsets kan ikke knyttes til én ramme
    sendt = ''.join(v for k, v in parts if k == 'text')
    renset = source_text.replace(ANSWER_MARKER, '')
    if not sendt.endswith(renset):
        return None
    foran = len(sendt) - len(renset)
    marker_pos = []
    i = source_text.find(ANSWER_MARKER)
    while i != -1:
        marker_pos.append(i)
        i = source_text.find(ANSWER_MARKER, i + len(ANSWER_MARKER))
    ud = []
    for r in releases:
        try:
            start, slut = int(r['start']), int(r['end'])
        except Exception:  # noqa: BLE001
            return None
        if any(start < m + len(ANSWER_MARKER) and m < slut for m in marker_pos):
            return None                                       # markøren ligger inde i fladen
        fjernet = sum(len(ANSWER_MARKER) for m in marker_pos if m + len(ANSWER_MARKER) <= start)
        ny_start, ny_slut = start - fjernet + foran, slut - fjernet + foran
        if sendt[ny_start:ny_slut] != source_text[start:slut]:
            return None                                       # indholdet stemmer ikke: aldrig en forkert release
        ud.append({**r, 'start': ny_start, 'end': ny_slut})
    return ud


def explicit_answer_stream(function):
    """Turn the model's marker into one boundary event for every channel.

    The source accumulator retains the declaration for canonical persistence;
    consumers receive only clean prose and the explicit event. No length test.
    """
    from functools import wraps
    from core.services.code_answer_boundary import strip_answer_markers
    from core.services.answer_declaration import AnswerDeclarationStream

    @wraps(function)
    async def wrapped(*args, **kwargs):
        scanner = AnswerDeclarationStream()
        source = function(*args, **kwargs)
        run_id = str(getattr(args[0], "run_id", "") if args else "")
        def encode(parts, payload):
            for kind, value in parts:
                if kind == "answer_start":
                    yield _sse("answer_start", {"type": "answer_start", "run_id": run_id})
                else:
                    yield _sse("delta", {**payload, "delta": value})

        try:
            async for chunk in source:
                lines = chunk.splitlines()
                event = next((line[7:] for line in lines if line.startswith("event: ")), "")
                raw = next((line[6:] for line in lines if line.startswith("data: ")), "")
                if event == "delta":
                    payload = json.loads(raw)
                    run_id = str(payload.get("run_id") or run_id)
                    # The terminal delivery gate already sanitized this data
                    # and its surface offsets refer to these exact bytes.
                    if payload.get("delivery") == "terminal":
                        yield chunk
                        continue
                    before = scanner.rejected
                    source_text = str(payload.get("delta") or "")
                    parts = scanner.feed(source_text)
                    if 'flade_release' in payload:
                        # Offsets belong to the exact source frame. Fjernes KUN svarmarkøren (``[[jarvis:answer]]``, som modellen lægger i samme delta
                        # som fladen) flyttes de med; enhver anden ændring (buffering, omskrevet tekst, markør delt over deltaer) mister proveniensen.
                        # MAALT 24/12-2026: den gamle regel droppede releasen i HVER tur hvor markøren og fladen kom i samme delta (release-fjernet sted=wire).
                        flyttet = _flyt_release(source_text, parts, payload['flade_release'])
                        if flyttet is None:
                            from core.services import flade_release_trace as _rt
                            _rt.noter_fjernet(run_id, 'wire', pending_foer=False, pending_efter=bool(getattr(scanner, 'pending', False)),
                                              dele=len(parts), uaendret=False,
                                              detalje=f"kind={[k for k, _ in parts]} kilde={len(source_text)} sendt={sum(len(v) for k, v in parts if k == 'text')} "
                                                      f"kilde_start={source_text[:24]!r} sendt_start={next((v for k, v in parts if k == 'text'), '')[:24]!r} "
                                                      f"release={payload.get('flade_release')}")
                            payload = {key: value for key, value in payload.items() if key != 'flade_release'}
                        elif flyttet != payload['flade_release']:
                            payload = {**payload, 'flade_release': flyttet}
                    for part in encode(parts, payload):
                        yield part
                    if scanner.rejected > before:
                        logger.info("answer-declaration-rejected: work_opening run=%s", run_id)
                    continue
                if event == "delivery_committed":
                    for part in encode(scanner.flush(), {"type": "delta", "run_id": run_id}):
                        yield part
                if event == "done":
                    for part in encode(scanner.flush(), {"type": "delta", "run_id": run_id}):
                        yield part
                    payload = json.loads(raw)
                    for key in ("text", "content", "response"):
                        if isinstance(payload.get(key), str):
                            payload[key] = strip_answer_markers(payload[key])
                    yield _sse(event, payload)
                    continue
                # A new model round starts a new prose line even when the
                # previous synthesis had no trailing newline. Never carry a
                # half marker or a code-fence context across tool boundaries.
                if event == "round_start":
                    for part in encode(scanner.flush(), {"type": "delta", "run_id": run_id}):
                        yield part
                    scanner.reset_round()
                if event == "working_step":
                    payload = json.loads(raw)
                    if payload.get("action") == "thinking" and not payload.get("tool_id"):
                        for part in encode(scanner.flush(), {"type": "delta", "run_id": run_id}):
                            yield part
                        scanner.reset_round()
                yield chunk
        finally:
            await source.aclose()

    return wrapped
