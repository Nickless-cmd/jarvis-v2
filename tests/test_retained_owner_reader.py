"""Synthetic owner proof for retained support in both visible prompt paths."""
from __future__ import annotations

from uuid import uuid4


def _retained(conn, run_id: str, marker: str, *, work_id: str = "") -> None:
    conn.execute(
        "INSERT INTO private_retained_memory_records "
        "(record_id, source, run_id, work_id, retained_value, retained_kind, "
        "retention_scope, confidence, created_at) "
        "VALUES (?, 'synthetic', ?, ?, ?, 'lesson', 'long-term', 'high', '2026-12-26')",
        (f"ret-{uuid4().hex}", run_id, work_id, marker),
    )


def _visible_run(conn, run_id: str, owner: str) -> None:
    conn.execute(
        "INSERT INTO visible_runs "
        "(run_id, lane, provider, model, status, finished_at, user_id) "
        "VALUES (?, 'chat', 'synthetic', 'synthetic', 'completed', '2026-12-26', ?)",
        (run_id, owner),
    )


def _as(owner: str, call):
    from core.identity.workspace_context import reset_context, set_context

    token = set_context(workspace_name=f"ws-{owner}", user_id=owner, role="member")
    try:
        return call()
    finally:
        reset_context(token)


def test_retained_signal_is_owner_scoped_in_both_prompt_paths(isolated_runtime):
    from core.runtime.db import connect
    from core.services import prompt_support_signals, visible_model_prompt
    from core.services.retained_owner_reader import recent_owner_retained_records

    with connect() as conn:
        _visible_run(conn, "run-owner-a", "owner-a")
        _visible_run(conn, "run-owner-b", "owner-b")
        _retained(conn, "run-owner-a", "own-retained-a", work_id="visible-work:run-owner-a")
        _retained(conn, "run-owner-b", "own-retained-b", work_id="visible-work:run-owner-b")
        conn.commit()

    for build in (
        prompt_support_signals._retained_memory_support_signal_instruction,
        visible_model_prompt._retained_memory_support_signal_instruction,
    ):
        for owner, own, other in (
            ("owner-a", "own-retained-a", "own-retained-b"),
            ("owner-b", "own-retained-b", "own-retained-a"),
        ):
            rendered = _as(owner, build)
            assert rendered and own in rendered and other not in rendered
        assert _as("", build) is None
    assert recent_owner_retained_records("") == []


def test_retained_signal_omits_unknown_and_conflicting_ownership(isolated_runtime):
    from core.runtime.db import connect
    from core.runtime.db_private_brain import _ensure_private_brain_records_table
    from core.services import prompt_support_signals, visible_model_prompt
    from core.services.retained_owner_reader import recent_owner_retained_records

    with connect() as conn:
        _ensure_private_brain_records_table(conn)
        _visible_run(conn, "linked-a", "owner-a")
        _visible_run(conn, "linked-b", "owner-b")
        _visible_run(conn, "conflict-run", "owner-a")
        _retained(conn, "unknown-run", "unknown-retained")
        _retained(conn, "linked-a", "ambiguous-retained", work_id="visible-work:linked-b")
        _retained(conn, "unknown-run-2", "work-only-retained", work_id="visible-work:linked-a")
        conn.execute(
            "INSERT INTO private_brain_records "
            "(record_id, run_id, user_id, created_at, updated_at) "
            "VALUES (?, ?, 'owner-a', '2026-12-26', '2026-12-26')",
            (f"brain-{uuid4().hex}", "brain-linked-a"),
        )
        _retained(conn, "brain-linked-a", "brain-own-retained")
        conn.execute(
            "INSERT INTO private_brain_records "
            "(record_id, run_id, user_id, created_at, updated_at) "
            "VALUES (?, ?, 'owner-b', '2026-12-26', '2026-12-26')",
            (f"brain-{uuid4().hex}", "conflict-run"),
        )
        _retained(conn, "conflict-run", "conflict-source-retained")
        conn.commit()

    records = recent_owner_retained_records("owner-a")
    assert [r["retained_value"] for r in records] == ["brain-own-retained"]
    assert recent_owner_retained_records("owner-b") == []
    for build in (
        prompt_support_signals._retained_memory_support_signal_instruction,
        visible_model_prompt._retained_memory_support_signal_instruction,
    ):
        assert "brain-own-retained" in (_as("owner-a", build) or "")
        assert _as("owner-b", build) is None
