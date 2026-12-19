"""Livscyklus-gate omkring en synlig async stream.

Holdes uden for ``visible_runs`` så kernestrømmen ikke også ejer prioriterings-
gateens enter/exit-protokol.
"""
from __future__ import annotations

from collections.abc import AsyncIterator


def verified_stream_run(stream: object, *, session_id: str, principal: str) -> str:
    """Recover only the native producer's server-owned run.

    No event or client field can establish this binding. Unknown wrappers,
    research streams and exhausted generators remain unknown.
    """
    import inspect
    import re
    from core.services import visible_runs

    if not session_id or not principal or not inspect.isasyncgen(stream):
        return ''
    if stream.ag_code is not gate_visible_stream.__code__ or stream.ag_frame is None or stream.ag_await is not None:
        return ''
    inner = stream.ag_frame.f_locals.get('inner_stream')
    if (not inspect.isasyncgen(inner) or inner.ag_code is not visible_runs._stream_visible_run.__code__
            or inner.ag_frame is None or inner.ag_await is not None):
        return ''
    local = inner.ag_frame.f_locals
    args = local.get('args')
    if local.get('function') is not getattr(visible_runs._stream_visible_run, '__wrapped__', None):
        return ''
    if not isinstance(args, tuple) or len(args) != 1:
        return ''
    run = args[0]
    if (type(run) is not visible_runs.VisibleRun or run.session_id != session_id
            or run.user_id != principal or not re.fullmatch(r'visible-[0-9a-f]{32}', run.run_id or '')):
        return ''
    return run.run_id


async def gate_visible_stream(inner_stream: AsyncIterator[str]) -> AsyncIterator[str]:
    """Hold visible-stream-gaten fra første iteration til generatorens exit."""
    try:
        from core.services.visible_stream_gate import (
            enter_visible_stream,
            exit_visible_stream,
        )
    except Exception:
        async for chunk in inner_stream:
            yield chunk
        return

    enter_visible_stream()
    try:
        async for chunk in inner_stream:
            yield chunk
    finally:
        exit_visible_stream()
