"""Synthetic owner proof and invalidation for mood and conductor frames."""
from __future__ import annotations

import os
import subprocess
import sys
from uuid import uuid4


def _mood(conn, run_id: str, marker: str, when: str) -> None:
    conn.execute(
        "INSERT INTO cognitive_user_emotional_states "
        "(state_id, detected_mood, confidence, evidence, user_message_preview, "
        "response_adjustment, run_id, created_at) VALUES (?, ?, 0.9, '', ?, '', ?, ?)",
        (f"mood-{uuid4().hex}", marker, marker, run_id, when),
    )


def _as(owner: str, call):
    from core.identity.workspace_context import reset_context, set_context

    token = set_context(workspace_name=f"ws-{owner}", user_id=owner, role="member")
    try:
        return call()
    finally:
        reset_context(token)


def test_mood_reader_requires_unique_run_owner_in_both_directions(isolated_runtime):
    from core.runtime.db import connect
    from core.runtime.db_cognitive import _ensure_cognitive_user_emotional_states_table
    from core.runtime.db_private_brain import _ensure_private_brain_records_table
    from core.services.cognitive_mood_owner_reader import (
        current_prompt_mood_state, current_prompt_mood_states,
        latest_owner_mood_state, recent_owner_mood_states,
    )

    with connect() as conn:
        _ensure_cognitive_user_emotional_states_table(conn)
        _ensure_private_brain_records_table(conn)
        for run, owner in (("mood-run-a", "owner-a"), ("mood-run-b", "owner-b"),
                           ("mood-conflict", "owner-a")):
            conn.execute(
                "INSERT INTO visible_runs "
                "(run_id, lane, provider, model, status, finished_at, user_id) "
                "VALUES (?, 'chat', 'synthetic', 'synthetic', 'completed', '2026-12-26', ?)",
                (run, owner),
            )
        for run, owner in (("mood-brain-a", "owner-a"), ("mood-conflict", "owner-b")):
            conn.execute(
                "INSERT INTO private_brain_records "
                "(record_id, run_id, user_id, created_at, updated_at) "
                "VALUES (?, ?, ?, '2026-12-26', '2026-12-26')",
                (f"brain-{uuid4().hex}", run, owner),
            )
        _mood(conn, "mood-run-a", "own-a", "2026-12-26T01:00:00Z")
        _mood(conn, "mood-run-b", "own-b", "2026-12-26T02:00:00Z")
        _mood(conn, "mood-brain-a", "brain-a", "2026-12-26T03:00:00Z")
        _mood(conn, "mood-conflict", "conflict", "2026-12-26T04:00:00Z")
        _mood(conn, "unknown-run", "unknown", "2026-12-26T05:00:00Z")
        _mood(conn, "", "no-run", "2026-12-26T06:00:00Z")
        conn.commit()

    assert latest_owner_mood_state("owner-a")["detected_mood"] == "brain-a"
    assert latest_owner_mood_state("owner-b")["detected_mood"] == "own-b"
    assert latest_owner_mood_state("owner-c") is None
    assert latest_owner_mood_state("") is None
    assert [m["detected_mood"] for m in recent_owner_mood_states("owner-a")] == ["brain-a", "own-a"]
    assert _as("owner-a", current_prompt_mood_state)["detected_mood"] == "brain-a"
    assert _as("owner-b", current_prompt_mood_state)["detected_mood"] == "own-b"
    assert _as("", current_prompt_mood_states) == []


def test_prompt_mood_surfaces_keep_own_content(isolated_runtime):
    from core.runtime.db import connect
    from core.runtime.db_cognitive import _ensure_cognitive_user_emotional_states_table
    from core.services.user_emotional_resonance import build_user_emotional_resonance_surface
    from core.services.user_theory_of_mind import build_user_mental_model

    with connect() as conn:
        _ensure_cognitive_user_emotional_states_table(conn)
        for owner in ("owner-a", "owner-b"):
            run = f"prompt-mood-{owner}"
            conn.execute(
                "INSERT INTO visible_runs "
                "(run_id, lane, provider, model, status, finished_at, user_id) "
                "VALUES (?, 'chat', 'synthetic', 'synthetic', 'completed', '2026-12-26', ?)",
                (run, owner),
            )
            _mood(conn, run, f"marker-{owner}", "2026-12-26T01:00:00Z")
        conn.commit()

    for owner, foreign in (("owner-a", "owner-b"), ("owner-b", "owner-a")):
        resonance = _as(owner, build_user_emotional_resonance_surface)
        mental = _as(owner, build_user_mental_model)
        assert resonance["current"]["detected_mood"] == f"marker-{owner}"
        assert [m["detected_mood"] for m in resonance["recent"]] == [f"marker-{owner}"]
        assert mental["current_state"]["mood"] == f"marker-{owner}"
        assert foreign not in str(resonance) + str(mental)
    assert _as("", build_user_emotional_resonance_surface)["current"] is None


def test_full_first_prompt_keeps_proven_own_mood_in_both_directions(isolated_runtime):
    from core.identity import users
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime.db import connect
    from core.runtime.db_cognitive import _ensure_cognitive_user_emotional_states_table
    from core.services.chat_sessions import append_chat_message, get_or_create_named_session
    from core.services.prompt_contract import build_visible_chat_prompt_assembly

    owners = []
    for tag in ("a", "b"):
        owner = f"prompt-mood-{tag}-{uuid4().hex[:8]}"
        workspace = f"ws-{owner}"
        session = f"session-{owner}"
        run = f"run-{owner}"
        marker = f"ownmood{tag}{uuid4().hex[:8]}"
        users.add_user(discord_id=owner, name=owner, workspace=workspace)
        get_or_create_named_session(session, tag)
        append_chat_message(
            session_id=session, role="user", content="hej", user_id=owner,
            workspace_name=workspace,
        )
        with connect() as conn:
            _ensure_cognitive_user_emotional_states_table(conn)
            conn.execute(
                "INSERT INTO visible_runs "
                "(run_id, lane, provider, model, status, finished_at, user_id) "
                "VALUES (?, 'chat', 'synthetic', 'synthetic', 'completed', '2026-12-26', ?)",
                (run, owner),
            )
            _mood(conn, run, marker, f"2026-12-26T0{len(owners) + 1}:00:00Z")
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


def test_conductor_cache_invalidation_is_owner_scoped(isolated_runtime, monkeypatch):
    from core.services import runtime_cognitive_conductor as conductor
    from core.services.prompt_assembly_runtime import invalidate_owner_prompt_caches

    built = []

    def build(**_kwargs):
        built.append(len(built) + 1)
        return {"revision": built[-1]}

    monkeypatch.setattr(conductor, "_build_cognitive_frame_uncached", build)
    with conductor._FRAME_CACHE_LOCK:
        conductor._FRAME_CACHE.clear()
    first = _as("owner-a", conductor.build_cognitive_frame)
    second = _as("owner-b", conductor.build_cognitive_frame)
    assert _as("owner-a", conductor.build_cognitive_frame) == first
    assert _as("owner-b", conductor.build_cognitive_frame) == second
    invalidate_owner_prompt_caches("owner-a")
    assert _as("owner-a", conductor.build_cognitive_frame) != first
    assert _as("owner-b", conductor.build_cognitive_frame) == second
    assert _as("", conductor.build_cognitive_frame) != _as("", conductor.build_cognitive_frame)


def test_conductor_drops_inflight_frame_after_invalidation(isolated_runtime, monkeypatch):
    from core.services import runtime_cognitive_conductor as conductor
    from core.services.prompt_assembly_runtime import invalidate_owner_prompt_caches

    built = []

    def build(**_kwargs):
        built.append(len(built) + 1)
        if len(built) == 1:
            invalidate_owner_prompt_caches("owner-a")
        return {"revision": built[-1]}

    monkeypatch.setattr(conductor, "_build_cognitive_frame_uncached", build)
    with conductor._FRAME_CACHE_LOCK:
        conductor._FRAME_CACHE.clear()
    assert _as("owner-a", conductor.build_cognitive_frame) == {"revision": 2}
    assert _as("owner-a", conductor.build_cognitive_frame) == {"revision": 2}
    assert len(built) == 2


def test_conductor_epoch_changes_across_processes(isolated_runtime, monkeypatch):
    from core.services import runtime_cognitive_conductor as conductor

    built = []

    def build(**_kwargs):
        built.append(len(built) + 1)
        return {"revision": built[-1]}

    monkeypatch.setattr(conductor, "_build_cognitive_frame_uncached", build)
    with conductor._FRAME_CACHE_LOCK:
        conductor._FRAME_CACHE.clear()
    assert _as("owner-a", conductor.build_cognitive_frame) == {"revision": 1}
    subprocess.run(
        [sys.executable, "-c", "from core.services.prompt_owner_cache_epoch import "
         "bump_owner_prompt_cache_epoch; bump_owner_prompt_cache_epoch('owner-a')"],
        check=True, env=os.environ.copy(), capture_output=True, text=True,
    )
    assert _as("owner-a", conductor.build_cognitive_frame) == {"revision": 2}
