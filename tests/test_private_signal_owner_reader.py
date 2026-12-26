"""Private and temporal support requires owner proof; self-model has none."""
from __future__ import annotations

from uuid import uuid4

import pytest


def _as(owner: str, build):
    from core.identity.workspace_context import reset_context, set_context

    token = set_context(workspace_name=f"ws-{owner}", user_id=owner, role="member")
    try:
        return build() or ""
    finally:
        reset_context(token)


@pytest.mark.parametrize("kind", ("private", "temporal", "self_model"))
def test_private_signal_is_owner_bound(kind, isolated_runtime):
    from core.runtime.db import connect
    from core.services import prompt_support_signals, visible_model_prompt

    with connect() as conn:
        for owner in ("signal-a", "signal-b"):
            run = f"run-{owner}"
            conn.execute(
                "INSERT INTO visible_runs "
                "(run_id, lane, provider, model, status, finished_at, user_id) "
                "VALUES (?, 'chat', 'synthetic', 'synthetic', 'completed', '2026-12-26', ?)",
                (run, owner),
            )
            if kind == "private":
                conn.execute(
                    "INSERT INTO private_inner_notes "
                    "(note_id, source, run_id, work_id, status, identity_alignment, private_summary, created_at) "
                    "VALUES (?, 'synthetic', ?, ?, 'completed', ?, 'summary', '2026-12-26')",
                    (f"inner-{uuid4().hex}", run, f"visible-work:{run}", f"marker-{owner}"),
                )
            elif kind == "temporal":
                conn.execute(
                    "INSERT INTO private_temporal_promotion_signals "
                    "(signal_id, source, run_id, work_id, rhythm_state, rhythm_window, "
                    "promotion_target, promotion_action, promotion_confidence, created_at) "
                    "VALUES (?, 'synthetic', ?, ?, ?, 'window', 'target', 'act', 'high', '2026-12-26')",
                    (f"temporal-{uuid4().hex}", run, f"visible-work:{run}", f"marker-{owner}"),
                )
            else:
                conn.execute(
                    "INSERT INTO private_self_models "
                    "(model_id, source, identity_focus, preferred_work_mode, recurring_tension, "
                    "growth_direction, confidence, created_at, updated_at) "
                    "VALUES (?, 'synthetic', ?, 'mode', '', '', 'high', '2026-12-26', '2026-12-26')",
                    (f"self-{uuid4().hex}", f"marker-{owner}"),
                )
        conn.commit()

    for module in (prompt_support_signals, visible_model_prompt):
        build = getattr(module, f"_{kind}_support_signal_instruction")
        for owner, foreign in (("signal-a", "signal-b"), ("signal-b", "signal-a")):
            result = _as(owner, build)
            assert f"marker-{foreign}" not in result
            if kind == "self_model":
                assert result == ""  # The global current row has no run/owner proof.
            else:
                assert f"marker-{owner}" in result
        assert _as("", build) == ""


@pytest.mark.parametrize("kind", ("private", "temporal"))
def test_private_signal_omits_unknown_conflicting_and_work_only_links(kind, isolated_runtime):
    from core.runtime.db import connect
    from core.runtime.db_private_brain import _ensure_private_brain_records_table
    from core.services import prompt_support_signals, visible_model_prompt
    from core.services.private_signal_owner_reader import (
        latest_owner_temporal_signal, recent_owner_inner_notes,
    )

    with connect() as conn:
        _ensure_private_brain_records_table(conn)
        for run, owner in (("signal-valid", "owner-a"), ("signal-conflict", "owner-a"),
                           ("signal-mismatch", "owner-a"), ("signal-other", "owner-b")):
            conn.execute(
                "INSERT INTO visible_runs "
                "(run_id, lane, provider, model, status, finished_at, user_id) "
                "VALUES (?, 'chat', 'synthetic', 'synthetic', 'completed', '2026-12-26', ?)",
                (run, owner),
            )
        conn.execute(
            "INSERT INTO private_brain_records "
            "(record_id, run_id, user_id, created_at, updated_at) "
            "VALUES (?, 'signal-conflict', 'owner-b', '2026-12-26', '2026-12-26')",
            (f"brain-{uuid4().hex}",),
        )
        for run, work, marker in (
            ("signal-valid", "visible-work:signal-valid", "valid-own"),
            ("signal-conflict", "", "conflict"),
            ("signal-unknown", "", "unknown"),
            ("signal-work-only", "visible-work:signal-valid", "work-only"),
            ("signal-mismatch", "visible-work:signal-other", "mismatch"),
        ):
            if kind == "private":
                conn.execute(
                    "INSERT INTO private_inner_notes "
                    "(note_id, source, run_id, work_id, status, identity_alignment, private_summary, created_at) "
                    "VALUES (?, 'synthetic', ?, ?, 'completed', ?, 'summary', '2026-12-26')",
                    (f"inner-{uuid4().hex}", run, work, marker),
                )
            else:
                conn.execute(
                    "INSERT INTO private_temporal_promotion_signals "
                    "(signal_id, source, run_id, work_id, rhythm_state, rhythm_window, "
                    "promotion_target, promotion_action, promotion_confidence, created_at) "
                    "VALUES (?, 'synthetic', ?, ?, ?, 'window', 'target', 'act', 'high', '2026-12-26')",
                    (f"temporal-{uuid4().hex}", run, work, marker),
                )
        conn.commit()

    if kind == "private":
        assert [r["identity_alignment"] for r in recent_owner_inner_notes("owner-a")] == ["valid-own"]
        assert recent_owner_inner_notes("owner-b") == []
        assert recent_owner_inner_notes("") == []
    else:
        assert latest_owner_temporal_signal("owner-a")["rhythm_state"] == "valid-own"
        assert latest_owner_temporal_signal("owner-b") is None
        assert latest_owner_temporal_signal("") is None
    for module in (prompt_support_signals, visible_model_prompt):
        build = getattr(module, f"_{kind}_support_signal_instruction")
        assert "valid-own" in _as("owner-a", build)
        assert _as("owner-b", build) == ""
        assert _as("", build) == ""


def test_full_first_prompt_keeps_only_proven_private_signals(isolated_runtime):
    from core.identity import users
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime.db import connect
    from core.services.chat_sessions import append_chat_message, get_or_create_named_session
    from core.services.prompt_contract import build_visible_chat_prompt_assembly

    owners = []
    for tag in ("a", "b"):
        owner = f"private-prompt-{tag}-{uuid4().hex[:8]}"
        workspace = f"ws-{owner}"
        session = f"session-{owner}"
        run = f"run-{owner}"
        inner = f"innermarker{tag}{uuid4().hex[:8]}"
        temporal = f"temporalmarker{tag}{uuid4().hex[:8]}"
        self_marker = f"selfmarker{tag}{uuid4().hex[:8]}"
        users.add_user(discord_id=owner, name=owner, workspace=workspace)
        get_or_create_named_session(session, tag)
        append_chat_message(
            session_id=session, role="user", content="hej", user_id=owner,
            workspace_name=workspace,
        )
        with connect() as conn:
            conn.execute(
                "INSERT INTO visible_runs "
                "(run_id, lane, provider, model, status, finished_at, user_id) "
                "VALUES (?, 'chat', 'synthetic', 'synthetic', 'completed', '2026-12-26', ?)",
                (run, owner),
            )
            conn.execute(
                "INSERT INTO private_inner_notes "
                "(note_id, source, run_id, work_id, status, identity_alignment, private_summary, created_at) "
                "VALUES (?, 'synthetic', ?, ?, 'completed', ?, 'summary', '2026-12-26')",
                (f"inner-{uuid4().hex}", run, f"visible-work:{run}", inner),
            )
            conn.execute(
                "INSERT INTO private_temporal_promotion_signals "
                "(signal_id, source, run_id, work_id, rhythm_state, rhythm_window, "
                "promotion_target, promotion_action, promotion_confidence, created_at) "
                "VALUES (?, 'synthetic', ?, ?, ?, 'window', 'target', 'act', 'high', '2026-12-26')",
                (f"temporal-{uuid4().hex}", run, f"visible-work:{run}", temporal),
            )
            conn.execute(
                "INSERT INTO private_self_models "
                "(model_id, source, identity_focus, preferred_work_mode, recurring_tension, "
                "growth_direction, confidence, created_at, updated_at) "
                "VALUES (?, 'synthetic', ?, ?, ?, ?, 'high', '2026-12-26', '2026-12-26')",
                (f"self-{uuid4().hex}", self_marker, self_marker, self_marker, self_marker),
            )
            conn.commit()
        owners.append((owner, workspace, session, inner, temporal, self_marker))

    for current, other in (owners, owners[::-1]):
        owner, workspace, session, inner, temporal, _self_marker = current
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
        assert inner in assembly.text
        assert temporal in assembly.text
        assert other[3] not in assembly.text
        assert other[4] not in assembly.text
        assert current[5] not in assembly.text
        assert other[5] not in assembly.text

    token = set_context(workspace_name=owners[0][1], user_id="", role="member")
    try:
        unknown = build_visible_chat_prompt_assembly(
            provider="deepseek", model="deepseek-v4-flash",
            user_message="hej", session_id=None,
        )
    finally:
        reset_context(token)
    for owner in owners:
        assert all(marker not in unknown.text for marker in owner[3:])
