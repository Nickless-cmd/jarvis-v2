"""Identity for a recovered stream, separate from interactive device authority."""
from __future__ import annotations

from contextvars import ContextVar

from core.identity import users, workspace_context as wc

_recovery: ContextVar[tuple[str, str, str] | None] = ContextVar(
    "verified_recovery_owner", default=None,
)


def bind_recovery(session_id: str, user_id: str, mode: str, local_exec: bool) -> None:
    """Bind the parent context of the stream, not just its first __anext__ task."""
    from core.services.attachment_authorization import require_session_owner
    from core.tools.tool_scoping import set_local_exec, set_tool_scope

    if not session_id or not user_id or wc.current_user_id() not in ("", user_id):
        raise PermissionError("missing or conflicting recovery identity")
    require_session_owner(session_id, user_id)
    user = users.find_user_by_discord_id(user_id)
    if not user or user.discord_id != user_id or not user.workspace:
        raise PermissionError("no active workspace for recovery")

    # The dispatcher holds a durable request, not the user's interactive token.
    # Do not mint an owner role, a device, approval or live operator presence.
    wc.set_context(workspace_name=user.workspace, user_id=user_id,
                   user_display_name=user.name, session_id=session_id)
    set_tool_scope(mode)
    set_local_exec(local_exec)
    _recovery.set((session_id, user_id, user.workspace))


def verified_recovery_reader() -> bool:
    """Revalidate the same session for an owner-only cognitive read."""
    from core.services.attachment_authorization import require_session_owner

    binding = _recovery.get()
    if not binding or binding != (wc.current_session_id(), wc.current_user_id(),
                                  wc.current_workspace_name()):
        return False
    # The enclosing owner guard rejects any lookup error, changed account or epoch.
    require_session_owner(binding[0], binding[1])
    return True
