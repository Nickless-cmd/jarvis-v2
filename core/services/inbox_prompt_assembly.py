"""One read-only operational inbox projection at the dynamic prompt boundary."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar

# A target, never a credential. The request's user, role and workspace must
# still be present. No session or role is restored for tools or other sections.
_rebuilding: ContextVar[tuple[str, str] | None] = ContextVar("inbox_rebuilding", default=None)


@contextmanager
def rebuilding_for(actor, session_id):
    token = _rebuilding.set((actor or "", session_id or ""))
    try:
        yield
    finally:
        _rebuilding.reset(token)


@contextmanager
def _inbox_session():
    target = _rebuilding.get()
    if target is None:
        yield
        return

    from core.identity import workspace_context as wc

    actor, sid = target
    # SSE schedules separate __anext__ tasks. Session binding performed by
    # the first pump is local to that task. Never fall back to another inbox.
    if not actor or actor != wc.current_user_id() or wc.current_session_id() not in ("", sid):
        sid = ""
    token = wc.set_session_id(sid)
    try:
        # The canonical projection validates the authenticated role, current
        # workspace, durable session owner and source bindings on each read.
        yield
    finally:
        wc.reset_context(token)


def add_inbox_attention(add, on_error):
    try:
        from core.services.inbox_prompt_section import inbox_prompt_section
        with _inbox_session():
            add(0, "indbakke", inbox_prompt_section())
    except Exception as exc:
        on_error("indbakke", exc)
