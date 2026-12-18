"""Capture the authenticated session instance before a pause-producing run.

This process-local capability is an input to the pilot, not a persisted
surface or a transferable proof between workers.
"""
from __future__ import annotations

import json
import logging
from contextlib import closing
from contextvars import ContextVar
from dataclasses import dataclass

from core.services import routine_pause_transaction as pause

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class RunScope:
    principal: str
    workspace: str
    session_id: str
    session_epoch: int
    authority_epoch: int


current: ContextVar[RunScope | None] = ContextVar('routine_pause_run_scope', default=None)


def capture(session_id: str) -> RunScope:
    claims = pause._claims()
    with closing(pause._connect()) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        epoch = pause._authority(conn, claims, session_id)
        if epoch <= 0:
            raise PermissionError('run scope unavailable')
        return RunScope(claims[0], claims[4], session_id, epoch, pause.authority_epoch.current(conn, session_id))


def enabled() -> bool:
    try:
        from core.services.flade_ui_kill_switch import KEY as _KILL_KEY, parse_row
        with closing(pause._connect()) as conn:
            rows = conn.execute("SELECT key,value_json FROM runtime_state_kv WHERE key IN (?,?,?)",
                                ('routine_pause_approval_pilot', 'tool_client_projection_pilot', _KILL_KEY)).fetchall()
        by_key = {row[0]: row[1] for row in rows}
        if _KILL_KEY in by_key and parse_row((by_key[_KILL_KEY],)):
            return False
        flags = {k: json.loads(v) for k, v in by_key.items() if k != _KILL_KEY}
        return all(flags.get(name) is True for name in ('routine_pause_approval_pilot', 'tool_client_projection_pilot'))
    except Exception as exc:
        logger.warning("routine_pause_run_scope.enabled fail-closed: %s", exc)
        return False


def capture_if_enabled(session_id: str) -> RunScope | None:
    """Leave legacy runs untouched unless both opt-in flags are explicitly true."""
    try:
        return capture(session_id) if enabled() else None
    except Exception:  # fail-closed: uden gyldigt run-scope forbliver pause-piloten inaktiv
        return None


def verify(conn, scope: object, claims: tuple, session_id: str) -> bool:
    if (not isinstance(scope, RunScope) or scope.session_id != session_id
            or scope.principal != claims[0] or scope.workspace != claims[4]):
        return False
    try:
        return (pause._authority(conn, claims, session_id) == scope.session_epoch
                and pause.authority_epoch.current(conn, session_id) == scope.authority_epoch)
    except Exception:  # fail-closed: uverificerbar autoritet afviser run-scope
        return False


async def wrap(source, scope: RunScope):
    """Carry a captured scope only while the native direct stream is running."""
    try:
        while True:
            token = current.set(scope)
            try:
                frame = await anext(source)
            except StopAsyncIteration:  # normal afslutning af den asynkrone strøm
                return
            finally:
                current.reset(token)
            yield frame
    finally:
        await source.aclose()
