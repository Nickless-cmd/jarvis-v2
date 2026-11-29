"""Regression tests for the visible agentic workflow prompt contract."""
from __future__ import annotations


def test_visible_prompt_assembly_injects_the_workflow_contract_in_its_tail() -> None:
    import inspect

    from core.services import prompt_contract

    source = inspect.getsource(prompt_contract._build_visible_chat_prompt_assembly_impl)

    assert "_dyn_tail.append(workflow_narration_contract())" in source


def test_turn_opening_is_not_subject_to_the_intermediate_length_budget() -> None:
    from core.services.prompt_workflow_contract import workflow_narration_contract

    contract = workflow_narration_contract()

    assert "opening of the turn is unrestricted" in contract
    assert "Do not apply a length judgment" in contract


def test_intermediate_synthesis_has_a_tight_meaningful_budget() -> None:
    from core.services.prompt_workflow_contract import workflow_narration_contract

    contract = workflow_narration_contract()

    assert "at most 2–3 rendered lines and 1–2 short sentences" in contract
    assert "finding, decision, blocker, or next action" in contract
    assert "Never narrate routine progress" in contract


def test_post_fold_round_budget_is_behavioral_and_safety_can_override_it() -> None:
    from core.services.prompt_workflow_contract import workflow_narration_contract

    contract = workflow_narration_contract()

    assert "aim to finish within 3–4 additional agentic rounds" in contract
    assert "normal upper behavioral bound, not a hard runtime limit" in contract
    assert "correctness or safety requires it" in contract
