"""Synthetic owner proof for growth support in both prompt paths."""
from __future__ import annotations

from uuid import uuid4


def _growth(conn, run_id: str, marker: str, *, work_id: str = "") -> None:
    conn.execute(
        "INSERT INTO private_growth_notes "
        "(record_id, source, run_id, work_id, learning_kind, lesson, identity_signal, created_at) "
        "VALUES (?, 'synthetic', ?, ?, 'learning', 'lesson', ?, '2026-12-26')",
        (f"growth-{uuid4().hex}", run_id, work_id, marker),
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


def test_growth_signal_is_owner_bound_in_both_prompt_paths(isolated_runtime):
    from core.runtime.db import connect
    from core.services import prompt_support_signals, visible_model_prompt
    from core.services.growth_owner_reader import recent_owner_growth_notes

    with connect() as conn:
        for owner in ("growth-a", "growth-b"):
            run = f"run-{owner}"
            _visible_run(conn, run, owner)
            _growth(conn, run, f"marker-{owner}", work_id=f"visible-work:{run}")
        conn.commit()

    for build in (
        prompt_support_signals._growth_support_signal_instruction,
        visible_model_prompt._growth_support_signal_instruction,
    ):
        for owner, foreign in (("growth-a", "growth-b"), ("growth-b", "growth-a")):
            rendered = _as(owner, build) or ""
            assert f"marker-{owner}" in rendered
            assert f"marker-{foreign}" not in rendered
        assert _as("", build) is None
    assert recent_owner_growth_notes("") == []


def test_growth_signal_omits_unknown_conflicting_and_work_only_links(isolated_runtime):
    from core.runtime.db import connect
    from core.runtime.db_private_brain import _ensure_private_brain_records_table
    from core.services import prompt_support_signals, visible_model_prompt
    from core.services.growth_owner_reader import recent_owner_growth_notes

    with connect() as conn:
        _ensure_private_brain_records_table(conn)
        for run, owner in (("growth-conflict", "owner-a"),
                           ("growth-mismatch", "owner-a"), ("growth-other", "owner-b")):
            _visible_run(conn, run, owner)
        for run, owner in (("growth-conflict", "owner-b"), ("growth-brain-a", "owner-a")):
            conn.execute(
                "INSERT INTO private_brain_records "
                "(record_id, run_id, user_id, created_at, updated_at) "
                "VALUES (?, ?, ?, '2026-12-26', '2026-12-26')",
                (f"brain-{uuid4().hex}", run, owner),
            )
        _growth(conn, "growth-brain-a", "own-brain-growth")
        _growth(conn, "growth-unknown", "unknown-growth")
        _growth(conn, "growth-work-only", "work-only-growth", work_id="visible-work:growth-brain-a")
        _growth(conn, "growth-conflict", "conflict-growth")
        _growth(conn, "growth-mismatch", "mismatch-growth", work_id="visible-work:growth-other")
        conn.commit()

    assert [r["identity_signal"] for r in recent_owner_growth_notes("owner-a")] == ["own-brain-growth"]
    assert recent_owner_growth_notes("owner-b") == []
    for build in (
        prompt_support_signals._growth_support_signal_instruction,
        visible_model_prompt._growth_support_signal_instruction,
    ):
        assert "own-brain-growth" in (_as("owner-a", build) or "")
        assert _as("owner-b", build) is None
        assert _as("", build) is None


def test_full_first_prompt_keeps_proven_own_growth_in_both_directions(isolated_runtime):
    from core.identity import users
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime.db import connect
    from core.services.chat_sessions import append_chat_message, get_or_create_named_session
    from core.services.prompt_contract import build_visible_chat_prompt_assembly

    owners = []
    for tag in ("a", "b"):
        owner = f"growth-prompt-{tag}-{uuid4().hex[:8]}"
        workspace = f"ws-{owner}"
        session = f"session-{owner}"
        run = f"run-{owner}"
        marker = f"growthmarker{tag}{uuid4().hex[:8]}"
        users.add_user(discord_id=owner, name=owner, workspace=workspace)
        get_or_create_named_session(session, tag)
        append_chat_message(
            session_id=session, role="user", content="hej", user_id=owner,
            workspace_name=workspace,
        )
        with connect() as conn:
            _visible_run(conn, run, owner)
            _growth(conn, run, marker, work_id=f"visible-work:{run}")
            conn.commit()
        owners.append((owner, workspace, session, marker))

    for current, other in (owners, owners[::-1]):
        owner, workspace, session, marker = current
        token = set_context(
            workspace_name=workspace, user_id=owner, role="member", session_id=session,
        )
        try:
            assembly = build_visible_chat_prompt_assembly(
                provider="deepseek", model="deepseek-v4-flash",
                user_message="hej", session_id=session,
            )
        finally:
            reset_context(token)
        assert marker in assembly.text
        assert other[3] not in assembly.text
