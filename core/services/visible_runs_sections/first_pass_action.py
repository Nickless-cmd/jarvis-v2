"""One opportunity for native first-pass calls, one guarded recovery on a bare promise."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
import asyncio
import logging
import time

logger = logging.getLogger(__name__)


ACTION_NOTE = (
    "Når du vil udføre en tilladt handling nu og har værktøjet, så send kaldet i samme "
    "svar som en eventuel indledning. Mangler du oplysninger eller godkendelse, så spørg "
    "først. Svar direkte, når der ikke er brug for værktøjer."
)
_LOOKUP = (
    "Brug et gyldigt resultat, der allerede dækker spørgsmålet. Mangler det, og har "
    "brugeren allerede bedt om et tilladt opslag, så udfør det nu, hvis du har adgang "
    "og oplysninger nok. Vurdér andre handlinger og deres godkendelser særskilt."
)
_RETRY_LOOKUP = (
    "Der blev ikke kaldt værktøjer i første forsøg. Tag udgangspunkt i den seneste "
    "brugerbesked. Brug kun værktøjer, når opgaven kræver det og er tilladt. "
    "Gentag ikke den tekst, brugeren allerede har fået. "
)
_action = ContextVar("desk_first_action", default=None)


def _eligible(run):
    from core.services.visible_runs_sections.desk_timing import interactive_desk
    return (run.provider == "deepseek" and run.session_id and run.run_id
            and interactive_desk(run))


@contextmanager
def action_context(run, *, recovery=False):
    """Only the live Desk pump or its one recovery can supply a runtime note."""
    target = (run.run_id, run.session_id, recovery, run) if _eligible(run) else None
    token = _action.set(target)
    try:
        yield
    finally:
        _action.reset(token)


def _matches(provider, session_id, *, recovery):
    from core.services.run_autonomy_context import current_run_id
    target = _action.get()
    return (provider == "deepseek" and target is not None
            and target[:3] == (current_run_id(), session_id, recovery))


def initial_desk_run(provider, session_id):
    """Only the live first request, excluding replays and recovery attempts."""
    if _matches(provider, session_id, recovery=False):
        return _action.get()[3]
    return None


def recovering(provider, session_id):
    return _matches(provider, session_id, recovery=True)


def desk_first_pass_active(session_id):
    """True inside the bound interactive Desk pump or its single recovery."""
    return (_matches("deepseek", session_id, recovery=False)
            or recovering("deepseek", session_id))


def with_action_note(messages, provider, session_id, tools):
    """Keep the original user, replayed reasoning, stable prefix and tool definitions."""
    if not tools or not messages or messages[-1].get("role") != "user":
        return messages
    from core.services.hollow_promise_guard import HOLLOW_PROMISE_NUDGE, hollow_promise_guard_enabled
    from core.services.run_trailing import runtime_instruction_message
    has_web = any(
        isinstance(tool, dict) and isinstance(tool.get("function"), dict)
        and tool["function"].get("name") in ("web_search", "web_fetch")
        for tool in tools
    )
    if recovering(provider, session_id):
        # A first-pass retry has the original request but no assistant reply
        # or tool exchange from this turn. Never promote model text to system.
        note = _RETRY_LOOKUP + _LOOKUP if has_web else HOLLOW_PROMISE_NUDGE
    elif _matches(provider, session_id, recovery=False) and hollow_promise_guard_enabled():
        note = ACTION_NOTE + (" " + _LOOKUP if has_web else "")
    else:
        return messages
    instruction = runtime_instruction_message(note)
    if (len(messages) > 2 and messages[-2].get("role") == "system"
            and isinstance(messages[-2].get("content"), str)):
        tail = dict(messages[-2])
        tail["content"] += "\n\n" + instruction["content"]
        return [*messages[:-2], tail, messages[-1]]
    return [*messages[:-1], instruction, messages[-1]]


def _record_recovery(run, result, attempt_id):
    """The first answer keeps its own usage, even when recovery produced no calls."""
    try:
        from core.costing.ledger import record_cost
        record_cost(lane="agentic_round", provider=run.provider, model=run.model,
                    input_tokens=result.input_tokens, output_tokens=result.output_tokens,
                    cost_usd=result.cost_usd, cache_hit_tokens=getattr(result, "cache_hit_tokens", 0),
                    cache_miss_tokens=getattr(result, "cache_miss_tokens", 0), run_id=run.run_id,
                    attempt_id=attempt_id, producer="visible_run", purpose="first_pass_recovery")
    except Exception:
        logger.warning("Failed to record recovery usage run_id=%s", run.run_id)


def _retry(run, tool_scope, controller, target):
    from core.services.first_pass_recovery import nudge_for_tool_calls

    kwargs = dict(message=run.user_message, provider=run.provider, model=run.model,
                  session_id=run.session_id, thinking_mode=run.thinking_mode, controller=controller,
                  tool_scope=tool_scope or "", local_exec=bool(getattr(run, "local_tool_exec", False)))
    if not _eligible(run):
        return nudge_for_tool_calls(**kwargs)

    from core.services import inference_identity as identity, run_autonomy_context as ctx
    from core.services.visible_runs_sections.prompt_scope import worker_scope, still_current

    if not target or target.run_id != run.run_id or target.origin != run.origin:
        return []
    with worker_scope(target, run.user_id, run.session_id, tool_scope) as valid:
        if not valid:
            return []
        with (identity.attempt("visible_run", "first_pass_recovery") as attempt_id,
              action_context(run, recovery=True)):
            token = ctx.set_round_key(ctx.current_round_key() or f"{run.run_id}:first-pass-recovery")
            try:
                calls = nudge_for_tool_calls(
                    **kwargs, on_done=lambda r: _record_recovery(run, r, attempt_id),
                )
                return calls if calls and still_current() else []
            finally:
                ctx.reset_round_key(token)


async def resolve_first_action(run, result, tool_scope, collected, controller, target=None):
    """Forward heartbeats and append native calls only once, before normal approval."""
    if collected or result is None:
        return
    from core.services import hollow_promise_round, visible_run_firstpass as fp
    from core.services.first_pass_recovery import first_pass_is_hollow
    if not first_pass_is_hollow(getattr(result, "text", ""), 0):
        return
    if controller and controller.is_cancelled():
        return

    fields = dict(provider=str(run.provider or ""), model=str(run.model or ""),
                  round_index=0, session_id=str(run.session_id or ""), run_id=run.run_id, forced=False)
    started = time.monotonic()
    task = None
    try:
        hollow_promise_round.note_detected(**fields)
        task = asyncio.create_task(asyncio.to_thread(_retry, run, tool_scope, controller, target))
        beat = 0
        while not task.done():
            await asyncio.wait([task], timeout=fp.KEEPALIVE_S)
            if task.done() or (controller and controller.is_cancelled()):
                break
            elapsed = time.monotonic() - started
            if fp.loft_naaet(elapsed):
                if controller:
                    controller.cancel()
                break
            beat += 1
            yield dict(type="heartbeat", run_id=run.run_id, phase="first_pass_recovery",
                       elapsed_s=int(elapsed), beat=beat)
        if task.done() and not (controller and controller.is_cancelled()):
            collected.extend(task.result())
    except Exception as exc:
        logger.debug("first-pass-hollow-kur fejlede: %s", type(exc).__name__)
    finally:
        if task is not None and not task.done():
            task.cancel()
            if controller and not controller.is_cancelled():
                controller.cancel()
        logger.info("first-pass-hollow-promise run_id=%s model=%s calls=%d elapsed_ms=%d",
                    run.run_id, run.model, len(collected), (time.monotonic() - started) * 1000)
        # This event counts proposed calls only. The regular tool pipeline owns outcomes.
        try:
            names = [str((tc.get("function") or {}).get("name") or "") for tc in collected]
            hollow_promise_round.note_outcome(tool_calls=len(collected), tool_names=names, **fields)
        except Exception:
            logger.debug("Recovery observation failed", exc_info=True)
