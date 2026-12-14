"""Tool-free delivery adapters for visible providers outside follow-up dispatch."""
from __future__ import annotations

import json


def stream_openai_delivery(
    *, model: str, base_messages: list[dict], exchanges: list,
    trailing_messages: list[dict], tool_definitions=None, run_id: str = '',
    session_id: str = '', **kwargs,
):
    """Use the same native Responses transport/auth as OpenAI's first pass."""
    from core.services import visible_model as vm
    from core.services.visible_followup_events import FollowupDelta, FollowupDone
    from core.costing.ledger import record_cost

    if tool_definitions:
        raise ValueError('delivery does not permit tools')
    inputs = list(base_messages)
    for exchange in exchanges:
        if exchange.tool_calls or exchange.results:
            raise ValueError('native OpenAI first-pass does not produce tool exchanges')
        if exchange.text:
            inputs.append({'role': 'assistant', 'content': exchange.text})
    inputs.extend(trailing_messages)
    payload = {'model': model, 'stream': True, 'input': inputs}
    request = vm.urllib_request.Request(
        'https://api.openai.com/v1/responses', data=json.dumps(payload).encode(),
        headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + vm._load_openai_api_key()},
        method='POST',
    )
    parts: list[str] = []
    usage: dict = {}
    completed = False
    with vm.urllib_request.urlopen(request, timeout=60) as response:
        for event in vm._iter_sse_events(response, provider='openai', model=model):
            kind = event.get('type')
            if kind == 'response.output_text.delta':
                text = str(event.get('delta') or '')
                parts.append(text)
                yield FollowupDelta(text)
            elif kind in ('response.output_item.added', 'response.output_item.done') and (
                    event.get('item') or {}).get('type') == 'function_call':
                raise RuntimeError('OpenAI attempted tools after delivery commitment')
            elif kind == 'response.completed':
                usage = dict(event.get('response', {}).get('usage', {}))
                completed = True
            elif kind in ('error', 'response.failed', 'response.incomplete'):
                raise RuntimeError(f'OpenAI delivery failed: {kind}')
    if not completed:
        raise RuntimeError('OpenAI delivery ended without completion')
    input_tokens = int(usage.get('input_tokens') or 0)
    output_tokens = int(usage.get('output_tokens') or 0)
    record_cost(lane='agentic_round', provider='openai', model=model, run_id=run_id,
                input_tokens=input_tokens, output_tokens=output_tokens,
                cache_hit_tokens=int((usage.get('input_tokens_details') or {}).get('cached_tokens') or 0),
                cost_usd=vm._calculate_openai_cost_usd(model=model, input_tokens=input_tokens, output_tokens=output_tokens))
    yield FollowupDone(''.join(parts), finish_reason='stop')


def stream_phase1_delivery(*, model: str, base_messages: list[dict], **kwargs):
    """The local deterministic development provider never has tool authority."""
    from core.services.visible_model import execute_visible_model
    from core.services.visible_followup_events import FollowupDelta, FollowupDone
    result = execute_visible_model(provider='phase1-runtime', model=model,
        message='\n'.join(str(message.get('content') or '') for message in base_messages))
    yield FollowupDelta(result.text)
    yield FollowupDone(result.text, finish_reason='stop')
