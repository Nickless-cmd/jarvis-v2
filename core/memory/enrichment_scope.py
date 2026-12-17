"""Authoritative admission scope for private-layer micro-batches."""
from __future__ import annotations

import hashlib
import json
import logging

logger = logging.getLogger(__name__)


def partition_for_run(run_id: str) -> str | None:
    """Bind batching to persisted principal, workspace, session and lane.

    A caller's context and a producer-wide constant cannot prove that two
    previews may share a model request. Missing or conflicting bindings keep
    enrichment on the existing single-call path.
    """
    try:
        from core.identity.users import find_user_by_discord_id
        from core.runtime.db import connect

        with connect() as conn:
            row = conn.execute(
                "SELECT v.user_id, v.session_id, v.lane, s.owner_user_id "
                "FROM visible_runs v JOIN chat_sessions s ON s.session_id=v.session_id "
                "WHERE v.run_id=?", (str(run_id or ""),),
            ).fetchone()
            if row is None:
                return None
            uid, session, lane, owner = (str(value or "").strip() for value in row)
            if not uid or not session or uid != owner or lane not in {"primary", "visible", "autonomous"}:
                return None
            # Both real execution kinds use the primary model lane. Their
            # system-generated run IDs preserve the distinction durably.
            kind = str(run_id).partition("-")[0] if lane == "primary" else lane
            if kind not in {"visible", "autonomous"}:
                return None
            user = find_user_by_discord_id(uid)
            workspace = str(getattr(user, "workspace", "") or "").strip()
            if not workspace:
                return None
            sources = conn.execute(
                "SELECT DISTINCT workspace_name FROM chat_messages "
                "WHERE session_id=? AND role='user' AND user_id=? LIMIT 2",
                (session, uid),
            ).fetchall()
            if len(sources) != 1 or str(sources[0][0] or "").strip() != workspace:
                return None
        binding = json.dumps([uid, workspace, session, lane, kind], ensure_ascii=True)
        return "private_terminal_layers:" + hashlib.sha256(binding.encode()).hexdigest()
    except Exception as exc:
        logger.debug("enrichment_scope: binding unavailable; using single call: %s", type(exc).__name__)
        return None
