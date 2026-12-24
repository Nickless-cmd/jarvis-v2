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
                    if 'flade_release' in payload and (
                        len(parts) != 1 or parts[0] != ('text', source_text)
                    ):
                        # Offsets belong to the exact source frame, not text
                        # buffered or rewritten by the declaration scanner.
                        from core.services import flade_release_trace as _rt
                        _rt.noter_fjernet(run_id, 'wire', pending_foer=False, pending_efter=bool(getattr(scanner, 'pending', False)),
                                          dele=len(parts), uaendret=(len(parts) == 1 and parts[0] == ('text', source_text)))
                        payload = {key: value for key, value in payload.items() if key != 'flade_release'}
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
