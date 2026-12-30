"""Worker-local context for the three paths that rebuild a visible prompt."""
from __future__ import annotations


def _build_visible_input_with_scope(tool_scope: str, *args, run_user_id=None, **kwargs):
    """Bind the run's tool scope in the worker, even after an SSE task change."""
    from core.services import visible_runs
    from core.services.inbox_prompt_assembly import rebuilding_for
    from core.tools.tool_scoping import reset_tool_scope, set_tool_scope

    token = set_tool_scope(tool_scope) if tool_scope else None
    try:
        with rebuilding_for(run_user_id, kwargs.get("session_id")):
            return visible_runs._build_visible_input(*args, **kwargs)
    finally:
        if token is not None:
            reset_tool_scope(token)
