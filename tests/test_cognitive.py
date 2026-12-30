import time
from types import SimpleNamespace

import pytest


@pytest.mark.parametrize("age,uid,workspace,role,expected", [
    (10, "u", "w", "owner", True), (181, "u", "w", "owner", False),
    (-10, "u", "w", "owner", False), (10, "u", "other", "owner", False),
    (10, "other", "w", "owner", False), (10, "u", "w", "member", False),
])
def test_central_snapshot_requires_fresh_owner_and_workspace(
    isolated_runtime, monkeypatch, age, uid, workspace, role, expected,
):
    from core.identity import users, workspace_context as wc
    from core.services import central_injection_registry as reg
    from core.services.prompt_owner_cache_epoch import bump_owner_prompt_cache_epoch

    monkeypatch.setattr(users, "get_owner", lambda: SimpleNamespace(discord_id="u", workspace="w"))
    token = wc.set_context(workspace_name=workspace, user_id=uid, role=role, session_id="s")
    try:
        unit = reg.InjectionUnit("cognitive_state", (), 0.5, 180, lambda: "[COGNITIVE STATE] test")
        reg.refresh_unit(unit, time.time() - age)
        assert bool(reg.read_injection("cognitive_state")) == expected
        bump_owner_prompt_cache_epoch("u")
        assert not reg.read_injection("cognitive_state")
    finally:
        wc.reset_context(token)


def test_invalidation_during_refresh_cannot_publish_revoked_text(isolated_runtime, monkeypatch):
    from core.identity import users, workspace_context as wc
    from core.services import central_injection_registry as reg
    from core.services.prompt_owner_cache_epoch import bump_owner_prompt_cache_epoch

    monkeypatch.setattr(users, "get_owner", lambda: SimpleNamespace(discord_id="u", workspace="w"))

    def invalidate():
        bump_owner_prompt_cache_epoch("u")
        return "[COGNITIVE STATE] before deletion"

    unit = reg.InjectionUnit("cognitive_state", (), 0.5, 180, invalidate)
    token = wc.set_context(workspace_name="w", user_id="u", role="owner")
    try:
        reg.refresh_unit(unit, time.time())
        assert not reg.read_injection(unit.key)
        assert reg.is_dirty(unit, time.time())
        unit.compose_fn = lambda: "[COGNITIVE STATE] after deletion"
        reg.refresh_unit(unit, time.time())
        assert reg.read_injection(unit.key) == "[COGNITIVE STATE] after deletion"
    finally:
        wc.reset_context(token)


def test_cold_fallback_does_not_read_the_stale_section_cache(monkeypatch):
    from core.services import cognitive_state_assembly, prompt_section_stale_cache
    from core.services.prompt_sections.cognitive import _safe_build_cognitive_state_for_prompt

    key = prompt_section_stale_cache.context_key("cognitive_state", session_id="s", variant="full")
    prompt_section_stale_cache.get_or_refresh(key, lambda: "old")
    monkeypatch.setattr(cognitive_state_assembly, "build_cognitive_state_for_prompt",
                        lambda *, compact, force: "fresh" if force and not compact else None)
    try:
        assert _safe_build_cognitive_state_for_prompt(compact=False, session_id="s", fresh=True) == "fresh"
    finally:
        prompt_section_stale_cache.clear()


def test_changed_nerve_during_build_does_not_certify_old_text(isolated_runtime, monkeypatch):
    from core.identity import users, workspace_context as wc
    from core.services import central_injection_registry as reg

    monkeypatch.setattr(users, "get_owner", lambda: SimpleNamespace(discord_id="u", workspace="w"))
    signal = {"x": 0.1}
    monkeypatch.setattr(reg, "_nerve_latest", signal.get)

    def compose():
        signal["x"] = 0.9
        return "[COGNITIVE STATE] before change"

    unit = reg.InjectionUnit("cognitive_state", ("x",), 0.5, 180, compose)
    token = wc.set_context(workspace_name="w", user_id="u", role="owner")
    try:
        reg.refresh_unit(unit, time.time())
        assert reg.is_dirty(unit, time.time())
        assert not reg.read_injection(unit.key)
    finally:
        wc.reset_context(token)
