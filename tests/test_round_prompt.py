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


@pytest.fixture
def factual_desk(world, monkeypatch, tmp_path):
    from core.runtime import workspace_paths
    from core.services import prompt_assembly_runtime as runtime, workspace_crypto
    from core.services.visible_run_types import VisibleRun
    from core.services.visible_runs_sections.prompt_scope import capture_prompt_target

    run = VisibleRun(run_id="guard", lane="primary", provider="deepseek", model="deepseek-flash",
                     user_message="hvilken ip har serveren og hvilken sti bruger den?",
                     surface="desk", tool_scope="code", user_id="owner", session_id=world[3])
    monkeypatch.setattr(runtime, "latest_user_msg_id", lambda sid: 77)
    root = tmp_path / "owner"
    root.mkdir()
    memory = root / "MEMORY.md"
    memory.write_text("## ip og sti\nprivate-marker-1\n")
    monkeypatch.setattr(workspace_paths, "workspace_dir", lambda: root)
    monkeypatch.setattr(workspace_crypto, "read_text_for_path", lambda source: source.read_text())
    target = capture_prompt_target(run, "code")
    assert target is not None
    base = _messages("tail\n\n[AWARENESS]\nnoise\n\n⚖️ Before you answer")
    base[-1]["content"] = run.user_message
    base[2]["reasoning_content"] = "previous"
    return run, target, base, memory


@pytest.mark.asyncio
@pytest.mark.parametrize("with_inbox", [True, False])
async def test_real_guard_survives_rounds_and_reloads_without_changing_base(
        factual_desk, world, monkeypatch, caplog, with_inbox):
    from copy import deepcopy
    from core.services import hallucination_guard as guard, inbox_prompt_section as formatter
    from core.services.visible_runs_sections.round_prompt import _round_prompt

    run, target, base, memory = factual_desk
    if with_inbox:
        item = register(world, world[-1]())["post"]["id"]
        token = wc.set_session_id(run.session_id)
        try:
            inbox = formatter.inbox_prompt_section()
        finally:
            wc.reset_context(token)
        assert item in inbox
        base[-2]["content"] = base[-2]["content"].replace("noise", inbox)
    initial = guard.inject_memory_into_prompt(run.user_message, [base[-1]])[0]
    assert initial["role"] == "system" and "private-marker-1" in initial["content"]
    observations = []
    monkeypatch.setattr(guard, "_observe_guard_decision", lambda **kw: observations.append(kw))
    before = deepcopy(base)
    caplog.clear()
    caplog.set_level("INFO")
    for index in range(17):
        out = await _round_prompt(base, run, index, prompt_target=target, approval_snapshot=index == 0)
        assert out[-3] == initial and out.count(initial) == 1
        assert out[:3] == base[:3] and out[-1] == base[-1]
        if with_inbox:
            assert item in out[-2]["content"]
    memory.write_text("## ip og sti\nprivate-marker-2\n")
    newer = await _round_prompt(base, run, 17, prompt_target=target)
    assert "private-marker-2" in newer[-3]["content"] and initial not in newer
    memory.unlink()
    assert initial not in await _round_prompt(base, run, 18, prompt_target=target)
    assert base == before and not observations
    assert "prompt-guard-round" in caplog.text and "private-marker" not in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize("fault", ["target", "run", "member", "message", "autonomous", "workspace",
                                   "role", "unavailable", "casual", "mid_read", "no_tail"])
async def test_round_guard_requires_live_target(factual_desk, monkeypatch, fault):
    from dataclasses import replace
    from core.runtime import workspace_paths
    from core.services import prompt_assembly_runtime as runtime, workspace_crypto
    from core.services.visible_runs_sections.round_prompt import _round_prompt
    run, target, base, memory = factual_desk
    if fault == "target":
        target = None
    elif fault == "run":
        run.run_id += "-other"
    elif fault == "member":
        target = replace(target, role="member")
    elif fault == "message":
        monkeypatch.setattr(runtime, "latest_user_msg_id", lambda sid: 78)
    elif fault == "autonomous":
        run.autonomous = True
    elif fault == "workspace":
        monkeypatch.setattr(workspace_paths, "workspace_dir", lambda: memory.parent.parent)
    elif fault == "role":
        run.user_id = "other"
    elif fault == "unavailable":
        monkeypatch.setattr(workspace_paths, "workspace_dir", lambda: 1 / 0)
        monkeypatch.setattr(workspace_paths, "shared_dir", lambda: pytest.fail("shared fallback"))
    elif fault == "casual":
        run.user_message = base[-1]["content"] = "hej"
    elif fault == "mid_read":
        def revoke(path):
            monkeypatch.setattr(runtime, "latest_user_msg_id", lambda sid: 0)
            return path.read_text()
        monkeypatch.setattr(workspace_crypto, "read_text_for_path", revoke)
    else:
        del base[-2]
    result = await _round_prompt(base, run, 0, prompt_target=target)
    if fault == "no_tail":
        assert "private-marker-1" in result[-2]["content"] and result[:-2] == base[:-1]
    else:
        assert result == base


@pytest.mark.asyncio
async def test_real_deepseek_payload_keeps_same_factual_guard_and_replay(factual_desk, monkeypatch):
    from types import SimpleNamespace
    from core.services import provider_adapter as adapter, visible_chat_pragmatics, visible_model as visible
    from core.services.ollama_visible_prompt import serialize_ollama_chat_messages
    from core.services.visible_runs_sections.prompt_scope import _build_visible_input_with_scope
    from core.services.visible_runs_sections.round_prompt import _round_prompt

    run, target, base, _ = factual_desk
    run.model = "deepseek-v4-flash"
    args = dict(session_id=run.session_id, provider=run.provider, model=run.model)
    assembled = SimpleNamespace(text="instruction", transcript_messages=[*base[1:3], base[-1]])
    monkeypatch.setattr(visible, "_build_visible_prompt_assembly", lambda **kw: assembled)
    monkeypatch.setattr(visible, "_giv_modellen_oejne", lambda *a, **kw: None)
    monkeypatch.setattr(visible_chat_pragmatics, "build_chat_mode_dynamic_tail", lambda *a, **kw: "tail")
    first = visible._build_visible_chat_messages_for_github(run.user_message, **args)
    built = _build_visible_input_with_scope(run.tool_scope, run.user_message, **args,
                                            caller_phase="post_tool", run_user_id=run.user_id,
                                            prompt_target=target)
    raw = serialize_ollama_chat_messages(built)

    def send(messages):
        return adapter.adapt_messages_for_profile(
            messages, target_profile=adapter.resolve_profile(run.provider, run.model),
            has_tools=True, strict=False).messages

    expected = send(first)
    assert "private-marker-1" in expected[-3]["content"] and expected[2]["reasoning_content"] == "previous"
    assert send(raw) != expected
    for i in (0, 1, 16):
        snapshot = await _round_prompt(raw, run, i, prompt_target=target)
        assert send(snapshot) == expected
        assert send(snapshot) == expected  # retry
