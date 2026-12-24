"""Project runtime lifecycle and content roles onto every visible SSE channel."""
from __future__ import annotations

import json
from functools import wraps

from core.services.visible_content_phases import ContentPhaseStream
from core.services.visible_run_wire import _sse, explicit_answer_stream


def work_content_stream(function):
    """Classify work output incrementally; only runtime commitment permits delivery.

    The scanner understands partial-answer declarations. It cannot close work,
    create a delivery commitment or infer one from provider/transport completion.
    """
    @wraps(function)
    async def wrapped(*args, **kwargs):
        scanner = ContentPhaseStream()
        committed = False
        run_id = str(getattr(args[0], 'run_id', '') if args else '')
        # The existing declaration guard emits a partial-answer boundary before
        # the classifier removes protocol markers. This boundary classifies
        # visible content; it is not the terminal delivery commitment below.
        source = explicit_answer_stream(function)(*args, **kwargs)
        def encode(parts, payload):
            for phase, text in parts:
                yield _sse('delta', {**payload, 'phase': phase, 'delta': text})
        try:
            async for chunk in source:
                lines = chunk.splitlines()
                event = next((line[7:] for line in lines if line.startswith('event: ')), '')
                raw = next((line[6:] for line in lines if line.startswith('data: ')), '')
                payload = json.loads(raw) if raw else {}
                run_id = str(payload.get('run_id') or run_id)
                if event == 'delta':
                    terminal = payload.get('delivery') == 'terminal'
                    if terminal and not committed:
                        raise RuntimeError('terminal text emitted without runtime delivery commitment')
                    if terminal:
                        # The committed finalizer already sanitizes protocol bytes.
                        # Re-scanning here could hold whitespace and lose its delivery role.
                        yield _sse('delta', {**payload, 'phase': 'final_answer'})
                        continue
                    source_text = str(payload.get('delta') or '')
                    pending_before = bool(scanner.pending)
                    parts = scanner.feed(source_text)
                    if 'flade_release' in payload and (
                        pending_before or scanner.pending or len(parts) != 1 or parts[0][1] != source_text
                    ):
                        # A buffered or changed source loses exact provenance;
                        # never copy its offsets to another or partial delta.
                        from core.services import flade_release_trace as _rt
                        _rt.noter_fjernet(run_id, 'lifecycle', pending_foer=pending_before, pending_efter=bool(scanner.pending),
                                          dele=len(parts), uaendret=(len(parts) == 1 and parts[0][1] == source_text))
                        payload = {key: value for key, value in payload.items() if key != 'flade_release'}
                    if payload.get('phase') in ('commentary', 'final_answer'):
                        parts = [(payload['phase'], text) for _, text in parts]
                    yield_parts = encode(parts, payload)
                    for frame in yield_parts:
                        yield frame
                    continue
                if committed and (event in ('tool_call', 'tool_result', 'round_complete') or
                                  (event == 'working_step' and payload.get('er_vaerktoej'))):
                    raise RuntimeError('tool work emitted after runtime delivery commitment')
                if event == 'answer_start':
                    scanner.phase = 'final_answer'
                reset = event in ('delivery_committed', 'done', 'round_complete', 'round_start') or (
                    event == 'working_step' and (payload.get('er_vaerktoej') or
                        (payload.get('action') == 'thinking' and not payload.get('tool_id'))))
                if reset:
                    for frame in encode(scanner.flush(), {'type': 'delta', 'run_id': run_id}):
                        yield frame
                    scanner = ContentPhaseStream()
                if event == 'delivery_committed':
                    if committed:
                        raise RuntimeError('runtime attempted a second delivery commitment')
                    committed = True
                if event == 'run':
                    chunk = _sse(event, {**payload, 'lifecycle_contract': 2})
                yield chunk
        finally:
            await source.aclose()
    return wrapped
