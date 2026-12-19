"""Runtime-owned identities and settlement for the bounded XML capability path."""
from __future__ import annotations

import asyncio

from core.services.visible_followup_events import ToolResult
from core.services.visible_run_wire import _sse, round_complete


def stream_legacy_capability_round(run, *, entries: list[dict], out: dict):
    """Plan, invoke and report the older whole-turn capability batch."""
    from core.services import visible_runs as runtime
    from core.services.tool_client_projection import REDACTED_RESULT
    from core.services.agentic_checkpoints import _unclassified_checkpoint_restricted
    projection = _unclassified_checkpoint_restricted()
    for step in runtime._planned_visible_capability_steps(run, all_capabilities=entries, step_offset=100):
        safe_step = {'action': 'thinking', 'detail': '', 'step': 1, 'status': 'running'} if projection else step
        yield runtime._sse('working_step', safe_step)
    results, executed, events = runtime._execute_visible_capability_entries(run, all_capabilities=entries)
    for event in events:
        safe_event = {'status': 'unavailable', 'result_text': REDACTED_RESULT} if projection else event
        yield runtime._sse('capability', safe_event)
    runtime._update_visible_execution_trace(run, {
        'invoke_status': 'executed' if executed else 'not-executed',
        'capabilities_executed': sum(1 for result in results if result['status'] == 'executed'),
        'capabilities_total': len(results),
    })
    out.update(results=results, executed=executed)


async def stream_capability_round(run, *, entries: list[dict], offset: int, turn, out: dict):
    """Announce one owned batch, execute existing policy, then settle that batch.

    Capability names remain operational identifiers; tool_use_id identifies this
    particular invocation in the transcript, even when a later batch repeats it.
    """
    from core.services import visible_runs as runtime
    from core.services.tool_client_projection import REDACTED_RESULT
    from core.services.agentic_checkpoints import _unclassified_checkpoint_restricted
    projection = _unclassified_checkpoint_restricted()
    calls = []
    plans = runtime._planned_visible_capability_steps(
        run, all_capabilities=entries, step_offset=offset)
    for index, (entry, plan) in enumerate(zip(entries, plans)):
        tid = f'{run.run_id}:capability:{offset + index}'
        call = {'id': tid, 'function': {'name': entry['capability_id'],
                                      'arguments': entry.get('arguments') or {}}}
        calls.append(call)
        turn.note_tool(call)
        safe_plan = {**plan, 'detail': ''} if projection else plan
        yield _sse('working_step', {**safe_plan, 'tool_id': tid, 'er_vaerktoej': True,
                                   'action': entry['capability_id'], 'run_id': run.run_id})
    results, executed, events = await asyncio.to_thread(
        runtime._execute_visible_capability_entries, run, all_capabilities=entries)
    # Execution returns one result/event per entry, in source order.
    for call, event, result in zip(calls, events, results):
        safe_event = ({key: event[key] for key in ('type', 'run_id', 'capability_id', 'status', 'execution_mode') if key in event}
                      if projection else event)
        text = str(result.get('result_text') or '')
        if projection:
            text = REDACTED_RESULT
        yield _sse('capability', {**safe_event, 'tool_use_id': call['id'], 'result_text': text})
    turn.add_tools(calls, [ToolResult(
        tool_call_id=call['id'], tool_name=call['function']['name'],
        content=str(result.get('result_text') or ''),
        status='completed' if result.get('status') == 'executed' else str(result.get('status') or 'failed'),
    ) for call, result in zip(calls, results)])
    yield round_complete(run.run_id, calls)
    out.update(results=results, executed=executed)
