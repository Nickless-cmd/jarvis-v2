"""Runtime-owned, tool-free final answer delivery after continuation policy closes.

Provider completion and content declarations cannot construct a commit. The run
calls close_work only after its continuation checks; the finalizer receives no
tools and may never resume the agentic loop. Deltas cross a queue as they arrive.
"""
from __future__ import annotations

import asyncio
import threading
import time
from dataclasses import dataclass
from functools import partial
from typing import AsyncIterator


@dataclass(frozen=True)
class DeliveryCommit:
    reason: str

    @classmethod
    def close_work(cls, *, reason: str) -> 'DeliveryCommit':
        if not reason.strip():
            raise ValueError('delivery requires a runtime continuation decision')
        return cls(reason=reason)


@dataclass(frozen=True)
class DeliveryDelta:
    text: str


@dataclass(frozen=True)
class DeliveryHeartbeat:
    elapsed_s: int


@dataclass(frozen=True)
class DeliveryResult:
    text: str


async def stream_delivery(
    run, *, commit: DeliveryCommit, base_messages: list[dict], exchanges: list,
    controller=None, provider_stream=None,
    provider: str | None = None, model: str | None = None,
    empty_fallback: str = "",
) -> AsyncIterator[DeliveryDelta | DeliveryResult | DeliveryHeartbeat]:
    """Generate a fresh answer with the selected visible provider/model, without tools."""
    if not isinstance(commit, DeliveryCommit):
        raise ValueError('delivery requires a runtime commit')
    delivery_provider = provider or run.provider
    delivery_model = model or run.model
    from core.services.visible_followup import stream_visible_followup
    from core.services.visible_followup_events import (
        FollowupDelta, FollowupDone, FollowupFailed, FollowupToolCalls,
    )
    from core.services.run_trailing import runtime_instruction_message
    from core.services.visible_text_scrub import StroemSkrubber
    from core.services.visible_content_phases import ContentPhaseStream
    from core.services.visible_tool_echo import ToolEchoFilter
    from core.services.visible_model_types import VisibleModelStreamCancelled

    stream = provider_stream or partial(stream_visible_followup, delivery_only=True)
    if provider_stream is None and delivery_provider == 'openai':
        from core.services.visible_delivery_adapters import stream_openai_delivery
        stream = stream_openai_delivery
    elif provider_stream is None and delivery_provider == 'phase1-runtime':
        from core.services.visible_delivery_adapters import stream_phase1_delivery
        stream = stream_phase1_delivery
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()
    stopped = threading.Event()
    started = time.monotonic()
    next_heartbeat = started + 5
    def enqueue(event):
        if not stopped.is_set():
            loop.call_soon_threadsafe(queue.put_nowait, event)
    instruction = runtime_instruction_message(
        'Runtime has finished agentic work and closed continuation policy. '
        'Now deliver your answer to the user, based on the conversation and actual results. '
        'Do not call tools, announce more work, or output protocol declarations. '
        'Prior commentary and explicitly marked partial answers were already visible. '
        'Answer naturally in the user\'s language; do not repeat those partial answers verbatim '
        'or add an artificial report finale to a conversational response.'
    )
    def worker():
        try:
            for event in stream(
                provider=delivery_provider, model=delivery_model, base_messages=base_messages,
                exchanges=exchanges, trailing_messages=[instruction], tool_definitions=None,
                tool_choice='none', round_index=903, thinking_mode=run.thinking_mode,
                run_id=run.run_id, session_id=run.session_id, autonomous=run.autonomous,
            ):
                if stopped.is_set() or (controller is not None and controller.is_cancelled()):
                    break
                enqueue(event)
        except Exception as exc:
            enqueue(exc)
        finally:
            enqueue(None)

    # Preserve workspace, user, approval and run identity across the worker boundary.
    import contextvars
    context = contextvars.copy_context()
    task = asyncio.create_task(asyncio.to_thread(context.run, worker))
    echo = ToolEchoFilter()
    scrubber = StroemSkrubber()
    content = ContentPhaseStream()
    delivered = ''
    raw_deltas: list[str] = []
    saw_done = False
    try:
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=1)
            except asyncio.TimeoutError:
                # Poll cancellation and maintain liveness; inactivity NEVER closes work.
                if controller is not None and controller.is_cancelled():
                    raise VisibleModelStreamCancelled('delivery cancelled')
                now = time.monotonic()
                if now >= next_heartbeat:
                    yield DeliveryHeartbeat(int(now - started))
                    next_heartbeat = now + 5
                continue
            if controller is not None and controller.is_cancelled():
                raise VisibleModelStreamCancelled('delivery cancelled')
            if isinstance(event, Exception):
                raise event
            if isinstance(event, FollowupToolCalls):
                raise RuntimeError('tool call rejected after delivery commitment')
            if isinstance(event, FollowupFailed):
                raise RuntimeError(f'delivery-provider-failed: {event.error}')
            if isinstance(event, FollowupDelta):
                raw_deltas.append(event.delta)
                text = scrubber.foed(echo.feed(''.join(text for _, text in content.feed(event.delta))))
                if text:
                    delivered += text
                    yield DeliveryDelta(text)
            elif isinstance(event, FollowupDone):
                saw_done = True
                # Cost is recorded at the transport seam (visible_followup_adapters),
                # not from FollowupDone: the carrier has no usage field, so reading
                # one here would be a dead branch pretending to account for tokens.
                if event.pending_tool_intent or event.finish_reason in ('tool_calls', 'function_call'):
                    raise RuntimeError('tool intent rejected after delivery commitment')
                if event.finish_reason == 'length':
                    raise RuntimeError('delivery-provider-truncated')
                # Adapters that stream text define Done.text from those same raw
                # deltas. Comparing a second, whole-text normalization with the
                # already visible chunk-normalized output is invalid: scrubber
                # state can settle whitespace/partial markers at chunk boundaries.
                # Keep the visible stream authoritative when the raw sources agree.
                raw_prefix = ''.join(raw_deltas)
                done_text = str(event.text or '')
                if event.finish_reason not in ('', 'stop', 'end_turn') or raw_prefix.strip() or done_text.strip():
                    empty_fallback = ''
                if raw_prefix and done_text and done_text.startswith(raw_prefix):
                    raw_suffix = done_text[len(raw_prefix):]
                elif raw_prefix and done_text == raw_prefix:
                    raw_suffix = ''
                elif raw_prefix and done_text:
                    raise RuntimeError('delivery-provider-prefix-mismatch')
                elif not raw_prefix:
                    # Nonstreaming adapters may supply only Done; route it through
                    # the same incremental pipeline as ordinary deltas.
                    raw_suffix = done_text
                else:
                    raw_suffix = ''
                if raw_suffix:
                    text = scrubber.foed(echo.feed(''.join(
                        text for _, text in content.feed(raw_suffix)
                    )))
                    if text:
                        delivered += text
                        yield DeliveryDelta(text)
                suffix = scrubber.foed(
                    echo.feed(''.join(text for _, text in content.flush())) + echo.flush()
                ) + scrubber.skyl()
                if suffix:
                    delivered += suffix
                    yield DeliveryDelta(suffix)
            elif event is None:
                if not saw_done:
                    raise RuntimeError('delivery-provider-ended-without-completion')
                if not delivered.strip():
                    if not empty_fallback:
                        raise RuntimeError('delivery-provider-empty')
                    # Only a clean, empty end may use the reserved note. The same
                    # gate releases and persists it once, as for any other delta.
                    delivered += empty_fallback
                    yield DeliveryDelta(empty_fallback)
                yield DeliveryResult(delivered)
                return
    finally:
        stopped.set()
        if task.done():
            await task


async def complete_delivery(
    run, *, turn, outcome, controller, work_text: str, reason: str,
    base_messages: list[dict] | None = None, exchanges: list | None = None,
    tool_scope: str = '',
    provider: str | None = None, model: str | None = None,
    empty_fallback: str = "",
) -> AsyncIterator[str]:
    """Shared runtime exit: close policy, stream delivery, retain canonical bytes.

    Called only after tool execution and the run's continuation checks. Recovery,
    cancellation and shutdown leave work open and never acquire a delivery commit.
    """
    from core.services import visible_runs as runtime
    from core.services.visible_run_wire import _sse
    from core.services.visible_followup_events import ToolExchange
    from core.runtime.process_lifecycle import lukker_ned
    from core.services.visible_model_types import VisibleModelStreamCancelled

    if outcome.status != 'completed':
        return
    if controller.is_cancelled():
        raise VisibleModelStreamCancelled('delivery-cancelled-before-commit')
    if lukker_ned():
        from core.services.visible_run_segment_exit import afgoer_segment_udfald
        decision = afgoer_segment_udfald(
            run_id=run.run_id, session_id=run.session_id or '',
            exit_reason='shutdown', final_text=work_text,
        )
        outcome.mark('recovering' if decision.decision.should_continue else 'failed',
                     error=decision.exit_reason)
        if decision.event_name:
            yield _sse(decision.event_name, {**decision.event_payload, 'run_id': run.run_id})
        return
    # The old post-done pause detector must make its continuation decision here,
    # while the runtime can still decline terminal delivery and retain its checkpoint.
    timeout = reason == 'pause-timeout'
    if not timeout and not run.autonomous and run.session_id:
        from core.services.unfinished_intent import detect_unfinished_intent
        # En tidligere rundes annoncering er ikke turens hale når et svar er
        # erklæret efter den: døm kun teksten efter den sidste svarmarkør.
        from core.services.code_answer_boundary import ANSWER_MARKER
        if detect_unfinished_intent(work_text.rsplit(ANSWER_MARKER, 1)[-1]) is not None:
            from core.services.visible_run_segment_exit import afgoer_segment_udfald
            decision = afgoer_segment_udfald(
                run_id=run.run_id, session_id=run.session_id,
                exit_reason='pending-tool-intent', final_text=work_text,
                pending_tool_intent=True,
            )
            outcome.mark('recovering' if decision.decision.should_continue else 'failed',
                         error=decision.exit_reason)
            if decision.event_name:
                yield _sse(decision.event_name, {**decision.event_payload, 'run_id': run.run_id})
            return
    delivery_provider = provider or run.provider
    delivery_model = model or run.model
    # Modellen har selv deklareret besvarelsen i halen af arbejdet, og alle gates ovenfor har
    # ladet arbejdet lukke. Så er der ét logisk svar: commit bekræfter det, uden nyt modelkald.
    # Delvise svar (efterfulgt af arbejde), tom lever og recovery går den eksisterende vej.
    from core.services.post_tool_answer_guard import is_hollow_post_tool_answer
    def _hollow(text: str) -> bool:
        return is_hollow_post_tool_answer(text, list(exchanges or []))
    # Kandidaten valideres FØR den bliver terminal: et hult/afvist løfte får en rigtig levering.
    declared = '' if timeout else turn.declared_closing_answer(_hollow)
    source = 'declared'
    if not timeout and not declared:
        # Ingen markør, men modellen lukkede selv arbejdet med en værktøjsfri tekstrunde.
        declared = turn.toolless_closing_answer(_hollow)
        source = 'closing-round'
    if declared:
        turn.stamp_closing_boundary()
        commit = DeliveryCommit.close_work(reason=reason)
        turn.delivery_text, turn.delivery_source, turn.delivery_status = declared, 'declared', 'completed'
        runtime._update_visible_execution_trace(run, {
            'delivery_phase': 'completed', 'delivery_reason': commit.reason,
            'delivery_source': source, 'delivery_model_calls': 0,
        })
        yield _sse('delivery_committed', {
            'type': 'delivery_committed', 'run_id': run.run_id, 'reason': commit.reason,
            'provider': delivery_provider, 'model': delivery_model, 'source': source,
        })
        return
    if base_messages is None:
        if delivery_provider == 'phase1-runtime':
            base_messages = [{'role': 'user', 'content': run.user_message}]
        else:
            from core.services.ollama_visible_prompt import serialize_ollama_chat_messages
            items = await asyncio.to_thread(
                runtime._build_visible_input_with_scope, tool_scope, run.user_message,
                session_id=run.session_id, provider=delivery_provider, model=delivery_model,
                caller_phase='delivery',
            )
            base_messages = items if delivery_provider == 'openai' else serialize_ollama_chat_messages(items)
    history = list(exchanges or [])
    if work_text:
        history.append(ToolExchange(text=work_text, tool_calls=[], results=[]))
    commit = DeliveryCommit.close_work(reason=reason)
    turn.delivery_status = 'committed'
    runtime._update_visible_execution_trace(run, {
        'delivery_phase': 'committed', 'delivery_reason': commit.reason,
        'delivery_provider': delivery_provider, 'delivery_model': delivery_model,
    })
    yield _sse('delivery_committed', {
        'type': 'delivery_committed', 'run_id': run.run_id, 'reason': commit.reason,
        'provider': delivery_provider, 'model': delivery_model,
    })
    from core.services.flade_stream_gate import FladeReleaseGate
    from core.services.flade_render_ack_state import enabled as identity_enabled
    identity_pilot = identity_enabled()
    gate = FladeReleaseGate(run_id=run.run_id, fail_closed=True, identity_enabled=identity_pilot,
                            fejlsink=getattr(turn, 'flade_fejl_levering', None))

    def release(text: str, surfaces=(), degradations=()) -> str:
        turn.add_delivery_text(text, degradations)
        if surfaces:
            from core.services.flade_active_recovery import note_released_surfaces
            note_released_surfaces(str(run.run_id or ''), turn, text, surfaces)
        payload = {'type': 'delta', 'run_id': run.run_id,
                   'phase': 'final_answer', 'delivery': 'terminal', 'delta': text}
        if surfaces:
            payload['flade_release'] = [
                {'surface_id': s.surface_id, 'revision': s.revision, 'start': s.start, 'end': s.end}
                for s in surfaces
            ]
        if degradations:
            from core.services.flade_surface_release_binding import remember_release
            if remember_release(str(run.run_id or ''), text, degradations):
                payload['flade_degradation'] = [
                    {'surface_id': s.surface_id, 'revision': s.revision, 'start': s.start, 'end': s.end}
                    for s in degradations]
        return _sse('delta', payload)

    def feed(text: str):
        result = gate.feed_structured(text)
        return result.text, result.surfaces, result.degradations

    def flush():
        result = gate.flush_structured()
        return result.text, result.surfaces, result.degradations

    async def delivery_events():
        if timeout:
            # Release the question through the normal stream gate, without inference.
            yield DeliveryDelta(work_text)
            return
        async for event in stream_delivery(
            run, commit=commit, base_messages=base_messages, exchanges=history,
            controller=controller, provider=delivery_provider, model=delivery_model,
            empty_fallback=empty_fallback,
        ):
            yield event

    try:
        async for event in delivery_events():
            if isinstance(event, DeliveryHeartbeat):
                runtime.touch_active_visible_run(run.run_id)
                yield _sse('heartbeat', {'type': 'heartbeat', 'run_id': run.run_id,
                                        'phase': 'delivery', 'elapsed_s': event.elapsed_s})
            elif isinstance(event, DeliveryDelta):
                safe_text, surfaces, degradations = feed(event.text)
                if safe_text:
                    yield release(safe_text, surfaces, degradations)
        remaining, surfaces, degradations = flush()
        if remaining:
            yield release(remaining, surfaces, degradations)
    except BaseException as exc:
        phase = 'cancelled' if isinstance(exc, (VisibleModelStreamCancelled, asyncio.CancelledError)) else 'failed'
        turn.delivery_status = phase
        runtime._update_visible_execution_trace(run, {'delivery_phase': phase,
                                                     'delivery_error': str(exc)[:300]})
        # A controlled provider failure or user cancel can still deliver a safe
        # placeholder for a held fence. A closed/cancelled async generator must
        # never yield; in that case its held, unseen bytes are discarded.
        if isinstance(exc, Exception):
            remaining, surfaces, degradations = flush()
            if remaining:
                yield release(remaining, surfaces, degradations)
        raise
    turn.delivery_status = 'completed'
    runtime._update_visible_execution_trace(run, {'delivery_phase': 'completed'})
