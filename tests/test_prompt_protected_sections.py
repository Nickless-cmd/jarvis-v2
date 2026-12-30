"""Lean-runder (≥2) skal bevare de navngivne never-drop-sektioner.

Regression: lean klippede alt fra første tekstmarkør og tabte dermed mandat,
adherence-gate, PTC-toolbox og code-turinstruksen (audit 2026-12-10, afsnit 3A).
"""

from __future__ import annotations

import time

import pytest

from core.services import visible_followup_lean as vl

_ANCHOR = "⚖️ Before you answer: never claim work without a tool call."
_MANDATE = "⚖️ MANDAT FRA BJORN (aktivt):\nDu har fuld mandat til testsagen."
_GATE = "DECISION-ADHERENCE: DU SKAL verificere før du svarer."
# Flere afsnit + en markør inde i teksten: må ikke klippes midt over.
_TOOLBOX = "🧰 **PTC-toolbox**\n\nKald: `tools.navn({...})`.\n\n- `read_file(path)` [ROUTING]"
_NOISE = "Rutinestøj der skal væk. " * 50


def _register(name: str, content: str) -> None:
    from core.services.prompt_protected_sections import register

    register(name, content)


def _lean(tail: str) -> str:
    messages = [
        {"role": "system", "content": "identitet"},
        {"role": "system", "content": tail},
        {"role": "user", "content": "opgaven"},
    ]
    out, metrics = vl.build_lean_base_messages(messages)
    assert metrics["changed"] is True
    return out[1]["content"]


def test_script_default_and_toolbox_survive_together_inside_the_lean_tail():
    from core.services.prompt_workflow_contract import workflow_narration_contract

    workflow = workflow_narration_contract()
    _register("workflow contract", workflow)
    _register("ptc toolbox", _TOOLBOX)
    lean = _lean("\n\n".join(["head", "[SELF-MONITOR]", _NOISE, workflow, _TOOLBOX, _ANCHOR]))
    assert _NOISE not in lean and _TOOLBOX in lean
    assert workflow in lean and "default to ONE short `run_code` script" in lean
    assert "direct tools when the count is two" not in lean


def test_protected_sections_survive_and_the_rest_is_still_cut():
    tail = "\n\n".join([
        "hoved",
        "[SELF-MONITOR]\n" + _NOISE,
        "[AWARENESS]\n" + _MANDATE,
        _GATE,
        "almindelig sektion: " + _NOISE,
        _TOOLBOX,
        "[MEMORY-RECALL]\nglemt minde",
        _ANCHOR,
    ])
    try:
        _register("mandat (Bjørn)", _MANDATE)
        _register("decision adherence gate", _GATE)
        _register("ptc toolbox", _TOOLBOX)
        _register("self-monitor warnings", _NOISE)  # ikke beskyttet → ignoreres
    except ImportError:
        pass  # gammel kode: asserts nedenfor skal fejle

    lean = _lean(tail)

    for kept in ("hoved", _MANDATE, _GATE, _TOOLBOX, _ANCHOR):
        assert lean.count(kept) == 1
    for cut in ("[SELF-MONITOR]", "Rutinestøj", "almindelig sektion", "glemt minde"):
        assert cut not in lean
    assert lean.index(_MANDATE) < lean.index(_GATE) < lean.index(_TOOLBOX)


@pytest.mark.parametrize("v2", ["1", "0"])
def test_code_turn_instruction_survives(monkeypatch, v2):
    from core.services import prompt_mode_layout, visible_chat_pragmatics
    from core.tools import tool_scoping

    monkeypatch.setattr(tool_scoping, "current_tool_scope", lambda: "code")
    monkeypatch.setattr(prompt_mode_layout, "mode_layout_v2_enabled", lambda: v2 == "1")
    base = "hoved\n\n[SELF-MONITOR]\n" + _NOISE + "\n\n" + _ANCHOR
    tail = visible_chat_pragmatics.build_chat_mode_dynamic_tail(
        base, message="ret fejlen", session_id=None,
    )
    instruction = tail[len(base):].strip()
    assert instruction

    lean = _lean(tail)

    assert instruction in lean
    assert "Rutinestøj" not in lean


def test_real_builder_registers_mandate_and_never_budgets_it_away(
    isolated_runtime, monkeypatch,
):
    from core.services import session_mandate

    # Større end hele awareness-budgettet: kun never-drop kan redde den.
    mandate = "⚖️ MANDAT FRA BJORN:\n" + "testmandat " * 2500
    mandate = mandate.strip()
    monkeypatch.setattr(session_mandate, "section", lambda *a, **k: mandate)
    pc = isolated_runtime.prompt_contract
    assembly = pc.build_visible_chat_prompt_assembly(
        provider="ollama", model="m", user_message="ret fejlen",
        session_id="s-lean",
    )
    assert mandate in assembly.text
    tail = assembly.text.split(pc.DYNAMIC_TAIL_SENTINEL, 1)[1].strip()

    lean = _lean(tail)

    assert mandate in lean
    assert len(lean) < len(tail)


def test_stemme_og_adhd_sektioner_er_beskyttede():
    """B0-split 26/12-2026: output style + personality drift var ubeskyttede,
    mens general response preferences var beskyttet."""
    from core.services.prompt_protected_sections import PROTECTED_SECTION_NAMES

    assert "output style preference" in PROTECTED_SECTION_NAMES
    assert "personality drift signal" in PROTECTED_SECTION_NAMES


def test_stemme_sektioner_overlever_lean_ordret():
    style = "Svarstil: kort, ADHD-venligt, konklusion foerst."
    drift = "Personligheds-drift: hold stemmen varm og direkte."
    tail = "\n\n".join([
        "hoved",
        "[SELF-MONITOR]\n" + _NOISE,
        style,
        drift,
        _ANCHOR,
    ])
    _register("output style preference", style)
    _register("personality drift signal", drift)
    lean = _lean(tail)
    assert lean.count(style) == 1
    assert lean.count(drift) == 1
    assert "Rutinestøj" not in lean


def test_full_budget_keeps_selected_cognitive_state_through_followups(
    isolated_runtime, monkeypatch,
):
    from types import SimpleNamespace
    from core.identity import users, workspace_context as wc
    from core.services import central_injection_registry as registry, session_mandate
    from core.tools.tool_scoping import reset_tool_scope, set_tool_scope

    pc = isolated_runtime.prompt_contract
    mandate = "⚖️ MANDAT\n" + "m" * 21000
    state = "[COGNITIVE STATE] synthetic bearing | unique-rhythm"
    monkeypatch.setattr(session_mandate, "section", lambda *a, **k: mandate)
    monkeypatch.setattr(users, "get_owner", lambda: SimpleNamespace(discord_id="u", workspace="w"))
    registry.set_injection_live("cognitive_state", True)
    registry.refresh_unit(registry.InjectionUnit(
        "cognitive_state", (), 0.5, 180, lambda: state,
    ), time.time())
    auth = wc.set_context(workspace_name="w", user_id="u", role="owner", session_id="s-cog")
    token = set_tool_scope("code")
    try:
        assert registry.read_injection("cognitive_state") == state
        assembly = pc.build_visible_chat_prompt_assembly(
            provider="deepseek", model="deepseek-flash", user_message="ret fejlen",
            session_id="s-cog",
        )
    finally:
        reset_tool_scope(token)
        wc.reset_context(auth)
    assert mandate in assembly.text
    assert assembly.text.count(state) == 1
    tail = assembly.text.split(pc.DYNAMIC_TAIL_SENTINEL, 1)[1]
    lean = _lean(tail)
    assert mandate in lean and lean.count(state) == 1
