"""Synthetic, local owner-isolation checks for visible prompt readers."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

import pytest


@dataclass(frozen=True)
class Owner:
    user_id: str
    workspace: str
    session_id: str
    marker: str


@pytest.fixture
def owners(isolated_runtime):
    from core.identity import users
    from core.runtime.db import connect
    from core.runtime.db_private_brain import _ensure_private_brain_records_table
    from core.services.chat_sessions import append_chat_message, get_or_create_named_session
    from core.eventbus.bus import event_bus

    result = []
    for tag in ("a", "b"):
        uid = f"codex-isolation-{tag}-{uuid4().hex[:8]}"
        workspace = f"ws-{uid}"
        session_id = f"codex-isolation-{uuid4().hex}"
        marker = f"codexiso{tag}{uuid4().hex[:8]}"
        users.add_user(discord_id=uid, name=uid, workspace=workspace)
        get_or_create_named_session(session_id, tag)
        append_chat_message(
            session_id=session_id, role="user", content=f"message {marker}",
            user_id=uid, workspace_name=workspace,
        )
        with connect() as conn:
            _ensure_private_brain_records_table(conn)
            conn.execute(
                "INSERT INTO private_brain_records "
                "(record_id, record_type, session_id, summary, user_id, created_at, updated_at) "
                "VALUES (?, 'private-carry', ?, ?, ?, ?, ?)",
                (f"brn-{uuid4().hex}", session_id, f"brain {marker}", uid,
                 datetime.now(UTC).isoformat(), datetime.now(UTC).isoformat()),
            )
            conn.commit()
        result.append(Owner(uid, workspace, session_id, marker))
    event_bus.flush()
    return tuple(result)


def _as(owner: Owner, call):
    from core.identity import workspace_context as wc

    token = wc.set_context(
        workspace_name=owner.workspace, user_id=owner.user_id,
        role="member", session_id=owner.session_id,
    )
    try:
        return call()
    finally:
        wc.reset_context(token)


def _owner_message_id(owner: Owner) -> str:
    from core.runtime.db import connect

    with connect() as conn:
        row = conn.execute(
            "SELECT message_id FROM chat_messages WHERE session_id=? AND user_id=? AND role='user'",
            (owner.session_id, owner.user_id),
        ).fetchone()
    assert row is not None
    return str(row[0])


def test_persisted_message_lookup_rejects_foreign_session_and_owner(owners):
    from core.services.chat_sessions import get_message_content

    for current, other in (owners, owners[::-1]):
        message_id = _owner_message_id(current)
        assert get_message_content(
            message_id, session_id=current.session_id, user_id=current.user_id,
        ) == f"message {current.marker}"
        assert get_message_content(message_id, session_id=other.session_id) is None
        assert get_message_content(
            message_id, session_id=current.session_id, user_id=other.user_id,
        ) is None


def test_persisted_message_lookup_drops_content_when_decryption_fails(owners):
    from unittest import mock
    from core.services.chat_sessions import get_message_content

    message_id = _owner_message_id(owners[0])
    with mock.patch(
        "core.services.chat_crypto.dekrypter_raekke",
        side_effect=RuntimeError("synthetic decrypt failure"),
    ):
        assert get_message_content(
            message_id, session_id=owners[0].session_id, user_id=owners[0].user_id,
        ) is None


def test_persisted_event_listener_does_not_bind_foreign_message_to_session(owners, monkeypatch):
    from core.eventbus.bus import event_bus
    from core.services import selvmodel_kobling

    current, other = owners
    seen = []
    monkeypatch.setattr(selvmodel_kobling, "_sidste_id", lambda: 1)
    monkeypatch.setattr(selvmodel_kobling, "_gem_sidste_id", lambda _id: None)
    monkeypatch.setattr(
        event_bus, "recent_since_id", lambda *_args, **_kwargs: [{
            "id": 2,
            "kind": "channel.chat_message_appended",
            "payload": {
                "session_id": current.session_id,
                "message": {"id": _owner_message_id(other), "role": "assistant"},
            },
        }],
    )
    monkeypatch.setattr(
        selvmodel_kobling, "behandl_svar",
        lambda session_id, message: seen.append((session_id, message)),
    )

    selvmodel_kobling.poll_en_gang()
    assert all(other.marker not in str(message) for _session_id, message in seen)


def test_private_carry_and_affect_events_are_scoped_in_both_directions(owners):
    from core.services.affect_modulation import compute_affect_substrate
    from core.services.visible_inner_life import _continuity_line

    for current, other in (owners, owners[::-1]):
        carry = _as(current, _continuity_line) or ""
        affect = "\n".join(_as(current, lambda: compute_affect_substrate(window_min=60, max_events=10)))
        assert current.marker in carry
        assert other.marker not in carry
        # Persisted chat events contain metadata only; the authorized message
        # row supplies the text once, after owner and workspace checks.
        assert affect.count(current.marker) == 1
        assert other.marker not in affect


def test_unknown_owner_does_not_read_private_carry_or_affect_events(owners):
    from core.identity import workspace_context as wc
    from core.services.affect_modulation import compute_affect_substrate
    from core.services.visible_inner_life import _visible_continuity_line

    token = wc.set_context(workspace_name=owners[0].workspace, user_id="", role="member")
    try:
        carry = _visible_continuity_line() or ""
        affect = compute_affect_substrate(window_min=60, max_events=10)
    finally:
        wc.reset_context(token)
    assert all(owner.marker not in carry for owner in owners)
    assert affect == []


def test_unknown_owner_first_prompt_has_no_other_owner_marker(owners):
    from core.services import prompt_assembly_turn_cache
    from core.services.prompt_contract import build_visible_chat_prompt_assembly

    prompt_assembly_turn_cache.clear()
    unknown = Owner("", owners[0].workspace, "", "")
    assembly = _as(unknown, lambda: build_visible_chat_prompt_assembly(
        provider="deepseek", model="deepseek-v4-flash",
        user_message="hej", session_id=None,
    ))
    transcript = "\n".join(str(item) for item in (assembly.transcript_messages or []))
    assert all(owner.marker not in assembly.text for owner in owners)
    assert all(owner.marker not in transcript for owner in owners)


def test_full_prompt_does_not_include_other_owner_private_content(owners):
    from core.services import prompt_assembly_turn_cache
    from core.services.prompt_contract import build_visible_chat_prompt_assembly

    prompt_assembly_turn_cache.clear()
    for current, other in (owners, owners[::-1]):
        def assemble():
            return build_visible_chat_prompt_assembly(
                provider="deepseek", model="deepseek-v4-flash",
                user_message="hej", session_id=current.session_id,
            )

        cold = _as(current, assemble)
        warm = _as(current, assemble)
        for assembly in (cold, warm):
            transcript = "\n".join(str(item) for item in (assembly.transcript_messages or []))
            assert current.marker in assembly.text
            assert other.marker not in assembly.text
            assert current.marker in transcript
            assert other.marker not in transcript


def test_locally_built_model_request_keeps_owner_boundary(owners):
    from core.services import prompt_assembly_turn_cache
    from core.services.visible_model import _build_visible_input

    prompt_assembly_turn_cache.clear()
    for current, other in (owners, owners[::-1]):
        request = _as(current, lambda: _build_visible_input(
            "hej", session_id=current.session_id,
            provider="deepseek", model="deepseek-v4-flash",
        ))
        rendered = str(request)
        assert current.marker in rendered
        assert other.marker not in rendered


def test_full_prompt_adapter_request_keeps_owner_boundary(owners, monkeypatch):
    from core.services import prompt_assembly_turn_cache, visible_model

    # Exercise the adapter for the same full prompt path measured in a.text;
    # the ordinary member route above is a separate positive control.
    monkeypatch.setattr(visible_model, "_member_context_user_id", lambda: "")
    prompt_assembly_turn_cache.clear()
    for current, other in (owners, owners[::-1]):
        request = _as(current, lambda: visible_model._build_visible_input(
            "hej", session_id=current.session_id,
            provider="deepseek", model="deepseek-v4-flash",
        ))
        rendered = str(request)
        assert current.marker in rendered
        assert other.marker not in rendered


def test_turn_cache_reuses_only_within_the_same_owner(isolated_runtime, monkeypatch):
    from core.identity import workspace_context as wc
    from core.services import prompt_assembly_runtime, prompt_assembly_turn_cache
    from core.services import prompt_assembly_telemetri, prompt_section_accounting

    monkeypatch.setattr(prompt_assembly_telemetri, "rapporter_cache_lookup", lambda **kw: None)
    monkeypatch.setattr(prompt_section_accounting, "persist", lambda *a, **kw: None)
    prompt_assembly_turn_cache.clear()
    builds = []

    def build(**kwargs):
        value = f"{wc.current_user_id()}-{len(builds)}"
        builds.append(value)
        return value

    def cached():
        return prompt_assembly_runtime.build_with_turn_cache(
            builder=build, latest_message_id=42, provider="deepseek",
            model="test", user_message="hej", session_id="synthetic-session",
            name="default", runtime_self_report_context=None, caller_phase="initial",
        )

    first, second = Owner("owner-a", "ws-a", "synthetic-session", "a"), Owner("owner-b", "ws-b", "synthetic-session", "b")
    a1 = _as(first, cached)
    assert _as(first, cached) == a1
    b1 = _as(second, cached)
    assert b1 != a1
    assert _as(second, cached) == b1
    prompt_assembly_runtime.invalidate_owner_prompt_caches(first.user_id)
    assert _as(first, cached) != a1
    assert _as(second, cached) == b1
    unknown = Owner("", "ws-a", "synthetic-session", "")
    assert _as(unknown, cached) != _as(unknown, cached)


def test_frame_cache_rebuilds_only_for_deleted_owner(isolated_runtime, monkeypatch):
    from core.identity.workspace_context import current_user_id
    from core.services import runtime_cognitive_conductor
    from core.services.prompt_sections import attention_frame
    from core.services.prompt_assembly_runtime import invalidate_owner_prompt_caches

    builds = []

    def build():
        value = f"{current_user_id()}-{len(builds)}"
        builds.append(value)
        return value

    monkeypatch.setattr(runtime_cognitive_conductor, "build_cognitive_frame_prompt_section", build)
    attention_frame.invalidate_cognitive_frame_cache()
    first = Owner("frame-a", "ws-frame-a", "", "")
    second = Owner("frame-b", "ws-frame-b", "", "")
    a1 = _as(first, attention_frame._cognitive_frame_section_cached)
    b1 = _as(second, attention_frame._cognitive_frame_section_cached)
    assert _as(first, attention_frame._cognitive_frame_section_cached) == a1
    assert _as(second, attention_frame._cognitive_frame_section_cached) == b1
    invalidate_owner_prompt_caches(first.user_id)
    assert _as(first, attention_frame._cognitive_frame_section_cached) != a1
    assert _as(second, attention_frame._cognitive_frame_section_cached) == b1


def test_shared_cognitive_cache_isolated_across_processes_and_legacy_key(isolated_runtime):
    import json
    import subprocess
    import sys

    from core.services import cognitive_state_assembly as csa
    from core.services import shared_cache

    first = Owner("synthetic-owner-a", "synthetic-ws-a", "", "")
    second = Owner("synthetic-owner-b", "synthetic-ws-b", "", "")
    csa.invalidate_cognitive_state_cache()
    first_key = _as(first, lambda: csa._cognitive_cache_key("visible_full"))
    second_key = _as(second, lambda: csa._cognitive_cache_key("visible_full"))
    assert first_key != second_key
    shared_cache.set(first_key, {"text": "owner-a-state"}, ttl_seconds=60)
    shared_cache.set(second_key, {"text": "owner-b-state"}, ttl_seconds=60)
    shared_cache.set("cognitive_state:visible_full", {"text": "legacy-state"}, ttl_seconds=60)
    assert _as(first, lambda: csa._get_cached_state("visible_full")) == "owner-a-state"
    assert _as(second, lambda: csa._get_cached_state("visible_full")) == "owner-b-state"

    from core.services.prompt_assembly_runtime import invalidate_owner_prompt_caches
    invalidate_owner_prompt_caches(first.user_id)
    assert _as(first, lambda: csa._get_cached_state("visible_full")) is None
    assert _as(second, lambda: csa._get_cached_state("visible_full")) == "owner-b-state"

    code = """
import json
import os
from pathlib import Path
from core.identity import workspace_context as wc
from core.runtime import db_core
from core.services import cognitive_state_assembly as csa
assert Path(db_core.DB_PATH).resolve().is_relative_to(Path(os.environ['HOME']).resolve())
out = []
for uid, workspace in [('synthetic-owner-a', 'synthetic-ws-a'), ('synthetic-owner-b', 'synthetic-ws-b')]:
    token = wc.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        out.append(csa._get_cached_state('visible_full'))
    finally:
        wc.reset_context(token)
print(json.dumps(out))
"""
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True,
        check=True, timeout=15,
    )
    assert json.loads(result.stdout.strip().splitlines()[-1]) == [None, "owner-b-state"]


def test_inflight_cognitive_build_cannot_rewarm_after_invalidation(isolated_runtime):
    from core.services import cognitive_state_assembly as csa
    from core.services import shared_cache
    from core.services.prompt_assembly_runtime import invalidate_owner_prompt_caches

    owner = Owner("synthetic-inflight-owner", "synthetic-inflight-ws", "", "")
    old_key = _as(owner, lambda: csa._cognitive_cache_key("visible_full"))
    shared_cache.set(old_key, {"text": "pre-deletion-stale"}, ttl_seconds=60)
    invalidate_owner_prompt_caches(owner.user_id)
    assert _as(owner, lambda: csa._get_cached_state(
        "visible_full", full_key=old_key,
    )) is None
    shared_cache.delete(old_key)
    _as(owner, lambda: csa._set_cached_state(
        "visible_full", "pre-deletion-stale", [], full_key=old_key,
    ))
    assert shared_cache.get(old_key) is None
    assert _as(owner, lambda: csa._get_cached_state("visible_full")) is None


def test_unknown_visible_cognitive_state_ignores_legacy_cache(isolated_runtime, monkeypatch):
    from core.services import cognitive_state_assembly as csa
    from core.services import prompt_assembly_runtime, prompt_assembly_telemetri
    from core.services import prompt_section_accounting, shared_cache

    shared_cache.set("cognitive_state:visible_full", {"text": "legacy-state"}, ttl_seconds=60)
    monkeypatch.setattr(prompt_assembly_telemetri, "rapporter_cache_lookup", lambda **kw: None)
    monkeypatch.setattr(prompt_section_accounting, "persist", lambda *a, **kw: None)
    unknown = Owner("", "synthetic-ws", "synthetic-session", "")
    result = _as(unknown, lambda: prompt_assembly_runtime.build_with_turn_cache(
        builder=lambda **kw: csa.build_cognitive_state_for_prompt(),
        latest_message_id=0, provider="deepseek", model="test",
        user_message="hej", session_id=unknown.session_id,
        name="default", runtime_self_report_context=None, caller_phase="initial",
    ))
    assert result is None
