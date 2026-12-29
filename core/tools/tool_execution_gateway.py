"""Outer gateway for schema checks, lifecycle interception and observation."""
from __future__ import annotations

import logging
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Callable, Iterator

logger = logging.getLogger(__name__)

_DISPATCH_PROBE: ContextVar[list[str] | None] = ContextVar("tool_dispatch_probe", default=None)


@contextmanager
def track_dispatch() -> Iterator[list[str]]:
    """Saml navnene på de handlere der blev startet inden for blokken.

    En tom liste beviser at kaldet blev afvist FØR nogen handler kørte, og
    dermed uden effekt. Listen deles med worker-tråde (kopieret context).
    """
    startede: list[str] = []
    token = _DISPATCH_PROBE.set(startede)
    try:
        yield startede
    finally:
        _DISPATCH_PROBE.reset(token)


def mark_dispatched(name: str) -> None:
    """Kaldes umiddelbart før en handler startes."""
    from core.services.routine_visible_fence import on_handler_dispatched

    on_handler_dispatched(name)
    from core.services.visible_ptc_progress import handler_started

    handler_started(name)
    startede = _DISPATCH_PROBE.get()
    if startede is not None:
        startede.append(name)


def _dm_denial(name: str = '') -> dict[str, Any] | None:
    # None means this call did not originate from a bound DM. An empty
    # principal means the binding was revoked or cannot be revalidated.
    from core.services.discord_dm_authority import principal
    dm_principal = principal()
    if dm_principal == '':
        return {'status': 'error', 'error': 'Samtalens adgang kan ikke længere verificeres.'}
    # This pilot has no general audience/effect contract. Permit only the
    # scoped, minimised attachment listing; every other tool is unavailable.
    if dm_principal is not None and name != 'list_attachments':
        return {'status': 'error', 'error': 'Dette værktøj er endnu ikke tilgængeligt sikkert i samtalen.'}
    return None


def _publish_undispatched(name: str, arguments: dict[str, Any], result: dict[str, Any]) -> None:
    """Record a terminal attempt that never reached the inner executor."""
    try:
        from core.eventbus.bus import event_bus
        from core.tools.tool_call_telemetry import byg_completed_payload
        payload = byg_completed_payload(name, str(result.get("status") or "error"), arguments, result)
        payload["execution_started"] = False
        event_bus.publish("tool.completed", payload)
    except Exception:
        # Telemetry failure must never turn a rejection into execution.
        logger.warning("could not publish undispatched tool outcome for %s", name, exc_info=True)


def _with_hooks(name: str, arguments: dict[str, Any], execute: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    from core.services.tool_lifecycle_hooks import execute_with_hooks
    started = False

    def marked_execute() -> dict[str, Any]:
        nonlocal started
        started = True
        denied = _dm_denial(name)
        if denied is not None:
            _publish_undispatched(name, arguments, denied)
            return denied
        return execute()

    result = execute_with_hooks(name, arguments, marked_execute)
    if not started:
        _publish_undispatched(name, arguments, result)
    return result


def _genstart_afvisning(name: str, arguments: dict[str, Any]) -> dict[str, Any] | None:
    """I code mode kun udskudt genstart (Bjørn 4/12-2026). Se genstart_vagt."""
    from core.tools.genstart_vagt import afvisning

    return afvisning(name, arguments)


def execute_tool_call(
    name: str,
    arguments: dict[str, Any],
    *,
    execute: Callable[[], dict[str, Any]],
    internal: bool,
) -> dict[str, Any]:
    """Run the pre-dispatch contract and the post-dispatch observation once."""
    from core.services.routine_visible_fence import fenced_execute_tool, precheck_tool

    denied = _dm_denial(name)
    if denied is not None:
        if not internal:
            _publish_undispatched(name, arguments, denied)
        return denied
    routine_fence, routine_denied = precheck_tool(name, arguments)
    if routine_denied is not None:
        if not internal:
            _publish_undispatched(name, arguments, routine_denied)
        return routine_denied
    wrapped_execute = (
        (lambda: fenced_execute_tool(routine_fence, name, arguments, execute, internal=internal))
        if routine_fence is not None
        else execute
    )
    try:
        from core.services import tool_contract_shadow as contract_shadow

        hard = [breach for breach in contract_shadow.observe(name, arguments) if breach.haard]
        if hard and contract_shadow.haandhaever():
            from core.tools.tool_schema_contract import afvisning

            rejected = afvisning(name, hard)
            if not internal:
                from core.tools.tool_call_observation import observe_tool_call

                _publish_undispatched(name, arguments, rejected)
                observe_tool_call(name, arguments, rejected)
            return rejected
    except Exception:
        # The schema shadow is measurement infrastructure and must not take
        # down execution. Enforcement rejections above still return normally.
        pass

    if internal:
        denied = _dm_denial(name)
        if denied is not None:
            return denied
        return wrapped_execute()

    # Chat Mode B+: direkte executor-kald i Chat-scope naar heller ikke shell/
    # mutation/dispatch. No-op uden for scope "chat".
    from core.tools.chat_scope_gate import chat_scope_afvisning

    chat_afvist = chat_scope_afvisning(name, arguments)
    if chat_afvist is not None:
        from core.tools.tool_call_observation import observe_tool_call

        _publish_undispatched(name, arguments, chat_afvist)
        observe_tool_call(name, arguments, chat_afvist)
        return chat_afvist

    blokeret = _genstart_afvisning(name, arguments)
    if blokeret is not None:
        from core.tools.tool_call_observation import observe_tool_call

        _publish_undispatched(name, arguments, blokeret)
        observe_tool_call(name, arguments, blokeret)
        return blokeret

    # Brugerdefinerede shell-hooks (config/tool_hooks.json). Indlæses her og
    # ikke ved opstart, så de virker i enhver proces der udfører tool-kald —
    # en CLI, en test, en genstartet worker — uden et registreringssted nogen
    # skal huske. Et kald uden config er et flag-tjek og koster intet.
    try:
        from core.services import tool_shell_hooks

        tool_shell_hooks.ensure_loaded()
    except Exception:  # en defekt config må ikke gøre tools ubrugelige
        logger.warning("kunne ikke indlæse tool-hooks", exc_info=True)

    result = _with_hooks(name, arguments, wrapped_execute)
    from core.tools.tool_call_observation import observe_tool_call

    observe_tool_call(name, arguments, result)
    return result


def execute_force_tool_call(
    name: str,
    arguments: dict[str, Any],
    *,
    execute: Callable[[], dict[str, Any]],
    internal: bool,
) -> dict[str, Any]:
    """Lifecycle and observation gateway for the autonomous/approved path."""
    from core.services.routine_visible_fence import fenced_execute_tool, precheck_tool

    denied = _dm_denial(name)
    if denied is not None:
        if not internal:
            _publish_undispatched(name, arguments, denied)
        return denied
    routine_fence, routine_denied = precheck_tool(name, arguments)
    if routine_denied is not None:
        if not internal:
            _publish_undispatched(name, arguments, routine_denied)
        return routine_denied
    wrapped_execute = (
        (lambda: fenced_execute_tool(routine_fence, name, arguments, execute, internal=internal))
        if routine_fence is not None
        else execute
    )
    if internal:
        denied = _dm_denial(name)
        if denied is not None:
            return denied
        return wrapped_execute()

    blokeret = _genstart_afvisning(name, arguments)
    if blokeret is not None:
        from core.tools.tool_call_observation import observe_tool_call
        _publish_undispatched(name, arguments, blokeret)
        try:
            observe_tool_call(name, arguments, blokeret)
        except Exception:
            logger.warning("force tool observation failed for %s", name, exc_info=True)
        return blokeret

    try:
        from core.services import tool_shell_hooks

        tool_shell_hooks.ensure_loaded()
    except Exception:  # en defekt config må ikke gøre tools ubrugelige
        logger.warning("kunne ikke indlæse tool-hooks", exc_info=True)

    result = _with_hooks(name, arguments, wrapped_execute)
    from core.tools.tool_call_observation import observe_tool_call

    try:
        observe_tool_call(name, arguments, result)
    except Exception:
        # Preserve force-path self-safety: usage telemetry is not execution.
        logger.warning("force tool observation failed for %s", name, exc_info=True)
    return result


__all__ = ["execute_force_tool_call", "execute_tool_call"]
