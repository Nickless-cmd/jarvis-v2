"""Visible-run request identity dataclass."""
from core.services.visible_run_types import VisibleRun


def test_defaults_and_fields():
    run = VisibleRun(run_id="r1", lane="primary", provider="deepseek", model="m",
                     user_message="hej", session_id="s1")
    assert run.autonomous is False
    assert run.consent_text is None
    assert run.trust_all is False
    assert run.thinking_mode == "think"
    assert run.origin == ""
    assert run.surface == ""
    assert run.tool_scope == ""


def test_module_path_is_preserved_for_serialized_objects():
    assert VisibleRun.__module__ == "core.services.visible_runs"


def test_constructor_accepts_optional_fields():
    run = VisibleRun(run_id="r1", lane="primary", provider="p", model="m",
                     user_message="hej", session_id=None, autonomous=True,
                     consent_text="hej", trust_all=True, thinking_mode="deep",
                     origin="heartbeat", surface="desk", tool_scope="code")
    assert run.autonomous is True
    assert run.tool_scope == "code"
