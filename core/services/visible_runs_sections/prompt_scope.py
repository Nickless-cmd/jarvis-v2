"""Read-only run targets for recovery and the three post-tool prompt paths."""
from __future__ import annotations

from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from dataclasses import dataclass

from core.identity import workspace_context as wc
from core.services import run_autonomy_context as ctx
from core.services.inbox_binding import InboxScope
from core.tools.tool_scoping import current_local_exec, current_tool_scope

_BLOCKED = object()
_worker = ContextVar("prompt_worker_target", default=None)


@dataclass(frozen=True)
class PromptTarget:
    """An expected identity only. It cannot supply credentials, role or a tool session."""
    actor: str
    run_id: str
    origin: str
    role: str
    channel: str
    device: tuple[str, str]
    scope: InboxScope
    message_id: int

    def matches(self, actor, sid, mode):
        return bool(
            actor == self.actor == wc.current_user_id()
            and sid == self.scope.session_id and wc.current_session_id() in ("", sid)
            and mode == self.scope.domain and current_tool_scope() in ("", mode)
            and ctx.current_run_id() in ("", self.run_id)
            and ctx.current_origin() in ("", self.origin)
            and not ctx.is_autonomous() and not current_local_exec()
            and self.role == wc.current_role() and self.scope.workspace == wc.current_workspace_name()
            and self.channel == wc.current_channel() and self.device == wc.current_token_enhed()
        )


def _live(target, principal, latest):
    from core.runtime import db
    from core.services.inbox_binding import validate_scope
    if principal != target.scope.owner_id or latest != target.message_id:
        return False
    user = db.get_user_row(principal)
    return bool(user and user.get("role") == target.role and validate_scope(target.scope))


def capture_prompt_target(run, tool_scope):
    """Capture in the first pump, never by looking for the latest run in a session."""
    from core.services.inbox_binding import capture_booking_scope
    from core.services.prompt_assembly_runtime import latest_user_msg_id
    from core.services.visible_runs_sections.desk_timing import interactive_desk
    try:
        if (not interactive_desk(run) or not run.run_id or not run.session_id or not run.user_id
                or run.tool_scope != tool_scope or run.user_id != wc.current_user_id()):
            return None
        scope = capture_booking_scope(run.session_id)
        if not scope:
            return None
        latest = latest_user_msg_id(run.session_id)
        target = PromptTarget(run.user_id, run.run_id, run.origin, wc.current_role(),
                              wc.current_channel(), wc.current_token_enhed(), scope, latest)
        if latest and target.matches(run.user_id, run.session_id, tool_scope):
            return target
    except Exception:
        pass  # The ordinary prompt remains available without sharing.
    return None


def _verified(target, actor, sid, mode):
    from core.services.prompt_assembly_runtime import latest_user_msg_id
    from core.services.scoped_recall_policy import require_private_scope
    try:
        return (target is not None and target.matches(actor, sid, mode)
                and _live(target, require_private_scope(sid), latest_user_msg_id(sid)))
    except Exception:  # No durable proof means no sharing or recovery dispatch.
        return False


@contextmanager
def worker_scope(target, actor, sid, mode):
    """Bind run telemetry only. Never set session_id, role, device, workspace or trust."""
    from core.services.inbox_prompt_assembly import rebuilding_for
    valid = _verified(target, actor, sid, mode)
    identity = ctx.run_identity_scope(target.run_id, target.origin) if valid else nullcontext()
    token = _worker.set(target if valid else _BLOCKED)
    try:
        with identity, rebuilding_for(actor, sid):
            yield valid
    finally:
        _worker.reset(token)


def still_current():
    """Check again immediately before recovery dispatch and before handing calls back."""
    target = _worker.get()
    return (isinstance(target, PromptTarget) and ctx.current_run_id() == target.run_id
            and _verified(target, target.actor, target.scope.session_id, target.scope.domain))


def recall_matches(session, principal, latest):
    """Revalidate each consumer and each shared copy, even with a populated session."""
    target = _worker.get()
    if target is None:
        return wc.current_session_id() == session
    return (target is not _BLOCKED and ctx.current_run_id() == target.run_id
            and target.matches(wc.current_user_id(), session, current_tool_scope())
            and _live(target, principal, latest))


def _build_visible_input_with_scope(tool_scope: str, *args, run_user_id=None, prompt_target=None, **kwargs):
    """Set the normal tool scope only after checking for a conflicting incoming context."""
    from core.services import visible_runs
    from core.tools.tool_scoping import reset_tool_scope, set_tool_scope

    with worker_scope(prompt_target, run_user_id, kwargs.get("session_id"), tool_scope):
        token = set_tool_scope(tool_scope) if tool_scope else None
        try:
            return visible_runs._build_visible_input(*args, **kwargs)
        finally:
            if token is not None:
                reset_tool_scope(token)
