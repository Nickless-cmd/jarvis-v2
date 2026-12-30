"""The prompt model is canonical on the first pass, the run may still hold its alias."""
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace

import pytest

from core.services import prompt_assembly_runtime as runtime
from core.services import prompt_assembly_turn_cache as cache
from core.tools.tool_scoping import reset_tool_scope, set_tool_scope


@pytest.fixture
def turn(isolated_runtime, monkeypatch):
    from core.identity import workspace_context as wc

    monkeypatch.setattr(wc, "current_user_id", lambda: "test-owner")
    monkeypatch.setattr(wc, "current_role", lambda: "owner")
    cache.clear()
    monkeypatch.setenv("JARVIS_PROMPT_ALIAS_REUSE", "1")

    def build(**kwargs):
        return dict(kwargs)

    def call(phase="post_tool", **changes):
        args = dict(builder=build, latest_message_id=7, provider="deepseek",
                    model="deepseek-v4-flash" if phase == "post_tool" else "deepseek-flash",
                    session_id="session", user_message="spørgsmål", name="default",
                    runtime_self_report_context=None, caller_phase=phase)
        return runtime.build_with_turn_cache(**{**args, **changes})

    yield call
    cache.clear()


@pytest.mark.parametrize("scope", ["chat", "code"])
def test_flash_post_tool_reuses_first_prompt_only_for_same_turn(turn, scope):
    token = set_tool_scope(scope)
    try:
        initial = turn("initial")
        assert turn() is initial
        assert turn(latest_message_id=8) is not initial
        assert turn(session_id="other") is not initial
        assert turn(user_message="ændret undervejs") is not initial
        assert turn(model="deepseek-v4-pro") is not initial
        assert turn(model="deepseek-v4-flash-vision-exp") is not initial
        assert turn(model="deepseek-reasoner") is not initial
        assert turn(provider="ollama")["model"] == "deepseek-v4-flash"
        assert turn("initial", model="deepseek-v4-flash") is not initial
        runtime.invalidate_owner_prompt_caches("test-owner")
        assert turn() is not initial
    finally:
        reset_tool_scope(token)


def test_alias_does_not_restore_revoked_binding_or_expired_prompt(turn, monkeypatch):
    from core.services import ptc_native_bash
    token = set_tool_scope("code")
    try:
        monkeypatch.setattr(ptc_native_bash, "available", lambda *a, **k: True)
        initial = turn("initial")
        assert turn() is initial
        monkeypatch.setattr(ptc_native_bash, "available", lambda *a, **k: False)
        assert turn() is not initial
        for key, (t, value) in list(cache._CACHE.items()):
            cache.store(key, value, now=t - cache.TTL_S - 1)
        monkeypatch.setattr(ptc_native_bash, "available", lambda *a, **k: True)
        assert turn() is not initial
    finally:
        reset_tool_scope(token)


def test_legacy_cold_path_and_opt_out_do_not_relabel_the_build(turn, monkeypatch):
    assert turn()["model"] == "deepseek-v4-flash"
    cache.clear()
    monkeypatch.setenv("JARVIS_PROMPT_ALIAS_REUSE", "0")
    first = turn("initial")
    assert turn() is not first


def test_readiness_and_owner_epoch_checked_again_before_alias_hit(turn, monkeypatch):
    first = turn("initial")
    assert turn(runtime_self_report_context={"auth_ready": False}) is not first
    epochs = iter(["", "new"])
    monkeypatch.setattr(runtime, "owner_prompt_cache_epoch", lambda uid: next(epochs, "new"))
    assert turn() is not first


def test_dynamic_rebuild_remains_the_default_until_live_equivalence_is_known(turn, monkeypatch):
    monkeypatch.delenv("JARVIS_PROMPT_ALIAS_REUSE", raising=False)
    initial = turn("initial")
    assert turn() is not initial


def test_concurrent_scopes_keep_their_own_prompt_and_only_revoke_the_target_user(isolated_runtime, monkeypatch):
    from core.identity import users
    from core.identity import workspace_context as wc
    from core.services import central_injection_registry as reg
    from core.services.prompt_owner_cache_epoch import bump_owner_prompt_cache_epoch
    from core.tools.tool_scoping import tool_scope

    monkeypatch.setattr(users, "get_owner", lambda: SimpleNamespace(discord_id="u", workspace="w"))
    monkeypatch.setenv("JARVIS_PROMPT_ALIAS_REUSE", "1")
    unit = reg.InjectionUnit("cognitive_state", (), 0.5, 180, lambda: "[COGNITIVE STATE] synthetic")
    token = wc.set_context(workspace_name="w", user_id="u", role="owner", session_id="common")
    try:
        reg.refresh_unit(unit, time.time())
        assert reg.read_injection(unit.key)
    finally:
        wc.reset_context(token)
    cache.clear()
    rows = [
        ("u", "w", "owner", "common", "chat"),
        ("v", "w", "member", "common", "chat"),
        ("u", "w", "owner", "other", "chat"),
        ("u", "w", "owner", "common", "code"),
        ("u", "other", "owner", "common", "chat"),
        ("u", "w", "member", "common", "chat"),
    ]
    barrier = Barrier(len(rows), timeout=10)

    def run(row):
        uid, space, role, sid, mode = row
        token = wc.set_context(workspace_name=space, user_id=uid, role=role, session_id=sid)
        try:
            with tool_scope(mode):

                def build(**kwargs):
                    return SimpleNamespace(origin=row)

                def call(after):
                    return runtime.build_with_turn_cache(
                        builder=build,
                        latest_message_id=7,
                        provider="deepseek",
                        model="deepseek-v4-flash" if after else "deepseek-flash",
                        session_id=sid,
                        user_message="samme",
                        name="default",
                        runtime_self_report_context=None,
                        caller_phase="post_tool" if after else "initial",
                    )

                barrier.wait()
                first = call(False)
                barrier.wait()
                assert first.origin == row
                assert bool(reg.read_injection(unit.key)) == (row[:3] == ("u", "w", "owner"))
                assert call(True) is first
                barrier.wait()
                if row == rows[0]:
                    bump_owner_prompt_cache_epoch("u")
                barrier.wait()
                assert not reg.read_injection(unit.key)
                follow = call(True)
                assert follow.origin == row and (follow is first) == (uid == "v")
        finally:
            wc.reset_context(token)

    try:
        with ThreadPoolExecutor(len(rows)) as pool:
            list(pool.map(run, rows))
    finally:
        cache.clear()
