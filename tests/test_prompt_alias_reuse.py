"""The prompt model is canonical on the first pass, the run may still hold its alias."""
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
