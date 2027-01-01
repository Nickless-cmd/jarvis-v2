"""Bind the active Code workspace before the first tool or command."""
from __future__ import annotations

from core.services.visible_run_types import VisibleRun


def _workspace(session_id: str | None) -> tuple[str, str]:
    from core.runtime.db import connect

    sid = (session_id or "").strip()
    if not sid:
        return "", ""
    with connect() as conn:
        row = conn.execute(
            "SELECT workspace_kind, workspace_root FROM chat_sessions WHERE session_id = ?",
            (sid,),
        ).fetchone()
    if row is None:
        return "", ""
    return row[0] or "", row[1] or ""


def bind_run_workspace(run: VisibleRun, tool_scope: str, force_user_id: str | None) -> None:
    """Read the current binding after admission and recheck trust for this user."""
    from core.services.workspace_trust import clear_trust_context, is_trusted, set_trust_context

    clear_trust_context()
    if tool_scope == "code":
        kind, root = _workspace(run.session_id)
        set_trust_context(kind=kind, root=root, trusted=is_trusted(force_user_id, kind, root))
