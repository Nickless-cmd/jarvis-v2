from __future__ import annotations


def test_visible_prompt_surfaces_tool_calling_instructions(isolated_runtime) -> None:
    """Den AKTIVE gren skal bære værktøjs-kontrakten.

    Målt 5/11-2026: testen krævede legacy-ordlyden («Runtime tool calling:»,
    «auto-approved», «user approval»), som kun findes i den gren
    `mode_layout_v2_enabled()` erstattede (commit 4f5f722a2). Den målte altså
    kode der ikke kører. Kravene nedenfor er dem v2-grenen faktisk garanterer.
    """
    prompt_contract = isolated_runtime.prompt_contract

    instruction = prompt_contract._visible_capability_truth_instruction(compact=False)

    assert instruction is not None
    assert "Runtime capability truth:" in instruction
    assert "native tools exposed in this request are authoritative" in instruction
    assert "never simulate a tool call in prose" in instruction
    assert "is not success" in instruction


def test_legacy_capability_instruction_still_carries_its_contract() -> None:
    """Legacy must remain honest about the actual request catalog and gates."""
    from core.services.prompt_sections.visible_capability_truth import (
        _legacy_capability_truth_instruction,
    )

    text = _legacy_capability_truth_instruction(compact=False)

    assert "Runtime capability truth:" in text
    assert "native tools exposed in this request are authoritative" in text
    assert "approval gates still apply" in text
    assert "Do not infer shell" in text
    assert "auto-approved" not in text
    assert "never need to ask the user" not in text
    assert "Continue autonomously instead of asking permission" not in text


def test_legacy_capability_summary_does_not_invent_a_tool_catalog(monkeypatch) -> None:
    monkeypatch.setenv("JARVIS_PROMPT_MODE_LAYOUT_V2", "0")

    from core.services.prompt_sections.visible_capability_truth import (
        _visible_capability_id_summary,
    )

    text = _visible_capability_id_summary() or ""

    assert "exactly the native functions exposed" in text
    assert "read_file" not in text
    assert "bash" not in text
    assert "approval gates remain in force" in text


def test_visible_prompt_assembly_uses_request_capability_truth(isolated_runtime) -> None:
    assembly = isolated_runtime.prompt_contract.build_visible_chat_prompt_assembly(
        provider="openai",
        model="gpt-5",
        user_message="Kan du bruge tools her?",
        session_id=None,
    )

    assert "Runtime capability truth:" in assembly.text
    assert "native tools exposed in this request are authoritative" in assembly.text
    assert "Available tools: read_file" not in assembly.text


def test_code_mode_does_not_infer_tools_from_mode_name(monkeypatch) -> None:
    from core.services.prompt_sections import visible_capability_truth as section

    monkeypatch.setattr(section, "mode_layout_v2_enabled", lambda: True)
    monkeypatch.setattr(section.tool_scoping, "current_tool_scope", lambda: "code")

    text = section._visible_capability_truth_instruction(compact=False) or ""
    summary = section._visible_capability_id_summary() or ""

    assert "CODE MODE does not itself grant tools" in text
    assert "actually exposed in this request" in text
    assert "never infer one from the mode name" in text
    assert "use only capabilities actually exposed in this request" in summary
    assert "CODE MODE tools: use" not in summary
