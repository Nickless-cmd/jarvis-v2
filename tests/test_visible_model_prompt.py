"""Visible model support must not import another owner's retained note."""
from __future__ import annotations

from uuid import uuid4


def test_visible_model_retained_support_requires_own_run(isolated_runtime):
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime.db import connect
    from core.services.visible_model_prompt import _retained_memory_support_signal_instruction

    run_id = f"visible-retained-{uuid4().hex}"
    marker = f"own-retained-{uuid4().hex}"
    with connect() as conn:
        conn.execute(
            "INSERT INTO visible_runs "
            "(run_id, lane, provider, model, status, finished_at, user_id) "
            "VALUES (?, 'chat', 'synthetic', 'synthetic', 'completed', '2026-12-26', 'owner-a')",
            (run_id,),
        )
        conn.execute(
            "INSERT INTO private_retained_memory_records "
            "(record_id, source, run_id, work_id, retained_value, retained_kind, "
            "retention_scope, confidence, created_at) "
            "VALUES (?, 'synthetic', ?, ?, ?, 'lesson', 'long-term', 'high', '2026-12-26')",
            (f"ret-{uuid4().hex}", run_id, f"visible-work:{run_id}", marker),
        )
        conn.commit()

    for user_id, expected in (("owner-a", True), ("owner-b", False), ("", False)):
        token = set_context(workspace_name=f"ws-{user_id}", user_id=user_id, role="member")
        try:
            rendered = _retained_memory_support_signal_instruction()
        finally:
            reset_context(token)
        assert (marker in (rendered or "")) is expected
