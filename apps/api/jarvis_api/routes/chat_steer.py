"""Authenticated, optionally idempotent delivery to a visible turn."""
from collections.abc import Callable

from fastapi import HTTPException


def enqueue_steer(run_id: str, body: dict, access_check: Callable[[str], None]) -> dict:
    from core.identity.workspace_context import current_user_id
    from core.services.routine_migration import resolve_canonical_identity
    from core.services.visible_runs_sections.run_control_state import (
        visible_steer_session,
        append_visible_run_steer,
    )
    from core.services.visible_runs_sections.steer_queue import SteerConflict

    content = str(body.get("content") or "").strip()
    if not content:
        raise HTTPException(400, "content required")
    key = owner = ""
    if "idempotency_key" in body:
        key = body["idempotency_key"]
        if (not isinstance(key, str) or not 1 <= len(key) <= 256
                or key != key.strip() or not key.isprintable()):
            raise HTTPException(400, "invalid idempotency_key")
        uid = (current_user_id() or "").strip()
        if not uid:
            raise HTTPException(401, "user required")
        owner = resolve_canonical_identity(uid) or uid

    session = visible_steer_session(run_id)
    if key and not session.strip():
        raise HTTPException(404, "Visible run not active")
    if session:
        access_check(session)
    try:
        ok = append_visible_run_steer(
            run_id, content, owner=owner, idempotency_key=key, session_id=session,
        )
    except SteerConflict:
        raise HTTPException(409, "steer already queued with different content") from None
    if not ok:
        raise HTTPException(404, "Visible run not active")
    return {"ok": True, "run_id": run_id, "queued": True}
