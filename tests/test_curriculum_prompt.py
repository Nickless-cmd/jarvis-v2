"""Regression: det genererede curriculum skal naa den synlige prompt."""

from __future__ import annotations

import json


def test_klassificeret_curriculum_naaar_den_byggede_prompt(isolated_runtime) -> None:
    fejl = (
        "Konkluderer at processerne kører som det skal ud fra "
        "proces-tilstedeværelse alene"
    )
    isolated_runtime.db.upsert_cognitive_personality_vector(
        confidence_by_domain=json.dumps({}),
        recurring_mistakes=json.dumps([fejl], ensure_ascii=False),
    )

    assembly = isolated_runtime.prompt_contract.build_visible_chat_prompt_assembly(
        provider="openai",
        model="gpt-5",
        user_message="Hvad skal du være særligt opmærksom på?",
        session_id="curriculum-prompt-regression",
    )

    assert "[LEARNING CURRICULUM]" in assembly.text
    assert "konkluderer-uden-bevis" in assembly.text
