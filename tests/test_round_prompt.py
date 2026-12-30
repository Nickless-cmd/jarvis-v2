"""Operational inbox status and data must survive all visible tool rounds."""
import pytest

from core.identity import workspace_context as wc
from core.services import prompt_protected_sections as protected
from core.services.visible_followup_lean import build_lean_base_messages
from tests.inbox_admission_support import register, world  # noqa: F401


def _messages(tail):
    return [
        {"role": "system", "content": "Core"},
        {"role": "user", "content": "Previous question"},
        {"role": "assistant", "content": "Previous reply"},
        {"role": "system", "content": tail},
        {"role": "user", "content": "Current question"},
    ]


@pytest.mark.parametrize("mode", ["code", "chat"])
def test_scoped_inbox_survives_actual_assembly_and_long_turn(world, isolated_runtime, mode):
    from core.services import inbox_prompt_section as formatter
    from core.tools.tool_scoping import reset_tool_scope, set_tool_scope

    _, _, _, code, chat, _, add = world
    sid = code if mode == "code" else chat
    item = register(world, add(kind="ci_svar", sid=sid))["post"]["id"]
    foreign = register(world, add(kind="ci_svar", sid=chat if sid == code else code,
                                  source="elsewhere", occurrence="other"))["post"]["id"]
    pc = isolated_runtime.prompt_contract
    auth = wc.set_session_id(sid)
    scope = set_tool_scope(mode)
    try:
        expected = formatter.inbox_prompt_section()
        assert item in expected and foreign not in expected
        assembly = pc.build_visible_chat_prompt_assembly(
            provider="deepseek", model="deepseek-flash", user_message="hej", session_id=sid,
        )
    finally:
        reset_tool_scope(scope)
        wc.reset_context(auth)
    tail = assembly.text.split(pc.DYNAMIC_TAIL_SENTINEL, 1)[1]
    assert tail.count(expected) == 1
    base = _messages(tail)
    for _ in range(3):
        lean, metrics = build_lean_base_messages(base)
        assert metrics["changed"]
        assert lean[-2]["content"].count(expected) == 1
        assert foreign not in lean[-2]["content"]
        assert lean[:-2] == base[:-2] and lean[-1] == base[-1]
        assert base[-2]["content"] == tail


@pytest.mark.parametrize("status", ["delvis", "ukendt"])
def test_warning_kept_after_registry_rotation_without_adjacent_noise(status, monkeypatch):
    from collections import OrderedDict
    from core.services.inbox_prompt_section import _unknown_notice

    monkeypatch.setattr(protected, "_contents", OrderedDict())
    warning = _unknown_notice("test", status=status)
    protected.register("indbakke", warning)
    for index in range(520):
        protected.register("workflow contract", f"other-{index}")
    base = _messages("head\n\n[AWARENESS]\n" + warning + "\n\nnoise\n\n⚖️ Before you answer")
    out, metrics = build_lean_base_messages(base)
    assert metrics["changed"]
    assert out[-2]["content"].count(warning) == 1
    assert "noise" not in out[-2]["content"]
    assert "other-" not in out[-2]["content"]


@pytest.mark.asyncio
async def test_approval_refresh_clears_old_items_on_failure_without_changing_user_text(world, monkeypatch):
    from core.services import inbox_prompt_section as formatter
    from core.services.visible_run_types import VisibleRun
    from core.services.visible_runs_sections.round_prompt import _round_prompt

    sid = world[3]
    item = register(world, world[-1]())["post"]["id"]
    token = wc.set_session_id(sid)
    try:
        prior = formatter.inbox_prompt_section()
    finally:
        wc.reset_context(token)
    assert item in prior
    base = _messages("[AWARENESS]\n" + prior + "\n\nsurrounding text")
    base[-1]["content"] = "Example from a user\n\n" + prior
    run = VisibleRun(run_id="approval-inbox", user_id="owner", session_id=sid, user_message="hej",
                     provider="deepseek", model="deepseek-flash", lane="primary")

    def unavailable():
        raise OSError("projection unavailable")

    monkeypatch.setattr(formatter, "inbox_prompt_section", unavailable)
    out = await _round_prompt(base, run, 0, approval_snapshot=True)
    assert item not in out[-2]["content"]
    assert "ukendt" in out[-2]["content"] and "surrounding text" in out[-2]["content"]
    assert out[-1] == base[-1] and item in base[-2]["content"]
    monkeypatch.setattr(formatter, "inbox_prompt_section", lambda: None)
    clean = await _round_prompt(base, run, 0, approval_snapshot=True)
    assert clean[-2]["content"] == "surrounding text"
    assert clean[-1] == base[-1]


@pytest.mark.asyncio
async def test_round_reports_inbox_retention_after_shortening_without_disclosing_text(world, monkeypatch, caplog):
    import logging
    from core.services import inbox_prompt_section as formatter
    from core.services.visible_run_types import VisibleRun
    from core.services.visible_runs_sections.round_prompt import _round_prompt

    sid = world[3]
    item = register(world, world[-1]())["post"]["id"]
    run = VisibleRun(run_id="round-test", user_id="owner", session_id=sid, user_message="hej",
                     provider="deepseek", model="deepseek-flash", lane="primary")
    token = wc.set_session_id(sid)
    try:
        prior = formatter.inbox_prompt_section()
    finally:
        wc.reset_context(token)
    base = _messages("[AWARENESS]\n" + prior + "\n\nnoise\n\n⚖️ Before you answer")
    monkeypatch.setenv("JARVIS_AGENTIC_LEAN_PROMPT", "1")
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        for i in range(3):
            output = await _round_prompt(base, run, i)
            assert item in output[-2]["content"]
            assert ("noise" in output[-2]["content"]) == (i == 0)
    reports = [line for line in caplog.messages if line.startswith("prompt-inbox-round ")]
    assert len(reports) == 3
    for i, line in enumerate(reports, 1):
        assert f"round={i} " in line and "retained=1" in line
        assert item not in line and sid not in line and "read this inbox" not in line


def test_unrelated_registered_fragment_must_not_split_an_inbox_entry(monkeypatch):
    from collections import OrderedDict
    from core.services.inbox_prompt_section import _unknown_notice

    monkeypatch.setattr(protected, "_contents", OrderedDict())
    warning = _unknown_notice("sag-137")
    protected.register("output style preference", "sag-137")
    base = _messages("[AWARENESS]\n" + warning + "\n\nnoise\n\n⚖️ Before you answer")
    result, _ = build_lean_base_messages(base)
    assert result[-2]["content"].count(warning) == 1
