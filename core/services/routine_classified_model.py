"""Experimental tool-free model step; not connected to chat or event streams.

Only an exact in-process native result handoff can enter. The provider result is
buffered and returned solely as a reauthorizable encrypted response. Callers
must not publish or persist intermediate provider events.
"""
from __future__ import annotations

import json


def generate(source: object, *, run_id: str, session_id: str, provider: str, model: str) -> str:
    from core.services import visible_followup
    from core.services.routine_classified_producer import claim_bound_source
    from core.services.routine_classified_fields import resolve
    from core.services.routine_classified_response import seal
    from core.services.visible_followup_events import FollowupDelta, FollowupDone, ToolExchange, ToolResult

    from core.services.routine_classified_provider_scope import private_provider_call
    if provider != 'deepseek':
        raise PermissionError('classified response unavailable')
    scope = private_provider_call.set(True)
    try:
        proof = claim_bound_source(source, session_id=session_id, run_id=run_id)
        fields = resolve(proof)
        prompt_result = json.dumps(fields, ensure_ascii=False, separators=(',', ':'))
        exchange = ToolExchange(text='', tool_calls=[{'id': 'classified', 'type': 'function',
            'function': {'name': 'list_my_routines', 'arguments': '{}'}}],
            results=[ToolResult(tool_call_id='classified', tool_name='list_my_routines', content=prompt_result)])
        stream = visible_followup.stream_visible_followup(
            provider=provider, model=model,
            base_messages=[{'role': 'user', 'content': 'Giv en kort status for denne rutine.'}],
            exchanges=[exchange], tool_definitions=[], tool_choice='none',
            run_id=run_id, session_id=session_id)
        chunks = []
        total = 0
        finished = False
        try:
            for event in stream:
                if isinstance(event, FollowupDelta) and not finished:
                    chunk = event.delta
                    if not isinstance(chunk, str):
                        raise ValueError('invalid response')
                    total += len(chunk.encode('utf-8'))
                    if total > 16000:
                        raise ValueError('response too large')
                    chunks.append(chunk)
                elif isinstance(event, FollowupDone) and not finished:
                    if (event.text != ''.join(chunks) or event.finish_reason != 'stop'
                            or event.pending_tool_intent or event.reasoning_content or event.reasoning_signature):
                        raise ValueError('response mismatch')
                    finished = True
                else:
                    raise ValueError('unexpected provider event')
        finally:
            close = getattr(stream, 'close', None)
            if close:
                close()
        if not finished or not chunks:
            raise ValueError('incomplete response')
        return seal(proof, ''.join(chunks))
    except Exception:
        raise PermissionError('classified response unavailable') from None
    finally:
        private_provider_call.reset(scope)
