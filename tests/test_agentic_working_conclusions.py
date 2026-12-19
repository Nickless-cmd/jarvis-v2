from __future__ import annotations

import importlib
import pytest


def test_working_conclusion_prompt_surfaces_next_step(isolated_runtime) -> None:
    conclusions = importlib.import_module("core.services.agentic_working_conclusions")
    conclusions = importlib.reload(conclusions)

    conclusions.update_working_conclusion(
        run_id="run-working",
        session_id="session-working",
        user_message="fix loop",
        round_index=3,
        observation="pytest failed because provider timeout is marked completed",
        next_step="change autonomous completion event to interrupted",
    )

    section = conclusions.working_conclusion_prompt_section("session-working")

    assert section is not None
    assert "round: 3" in section
    assert "provider timeout" in section
    assert "change autonomous completion" in section


def test_build_round_observation_falls_back_to_tool_results(isolated_runtime) -> None:
    conclusions = importlib.import_module("core.services.agentic_working_conclusions")
    conclusions = importlib.reload(conclusions)

    observation = conclusions.build_round_observation(
        text="",
        tool_names=["read_file"],
        result_texts=["important result"],
    )

    assert observation == "important result"


def test_classified_source_pilot_blocks_raw_conclusions_and_old_replay(isolated_runtime):
    from core.runtime import db_core
    from core.services import agentic_working_conclusions as conclusions
    sentinel = 'RAW_TOOL_RESULT_SENTINEL'
    db_core.set_runtime_state_value('tool_client_projection_pilot', False)
    db_core.set_runtime_state_value('routine_classified_source_pilot', False)
    conclusions.update_working_conclusion(run_id='old', session_id='session', user_message='user',
        round_index=1, observation=sentinel)
    assert sentinel in str(conclusions.working_conclusion_prompt_section('session'))
    db_core.set_runtime_state_value('routine_classified_source_pilot', True)
    assert sentinel not in str(conclusions.working_conclusion_prompt_section('session'))
    conclusions.update_working_conclusion(run_id='new', session_id='session', user_message='user',
        round_index=2, observation=sentinel, next_step=sentinel)
    assert sentinel not in repr(conclusions._load().get('new'))
    db_core.set_runtime_state_value('routine_classified_source_pilot', False)
    assert sentinel in str(conclusions.working_conclusion_prompt_section('session'))


def test_presentation_pilot_does_not_remove_model_access_to_conclusions(isolated_runtime):
    """Præsentationsflaget styrer klienten — modellen beholder sine autoriserede konklusioner."""
    from core.runtime import db_core
    from core.services import agentic_working_conclusions as conclusions
    sentinel = 'AUTHORIZED_CONCLUSION_SENTINEL'
    db_core.set_runtime_state_value('routine_classified_source_pilot', False)
    conclusions.update_working_conclusion(run_id='old', session_id='session', user_message='user',
        round_index=1, observation=sentinel)
    db_core.set_runtime_state_value('tool_client_projection_pilot', True)
    assert sentinel in str(conclusions.working_conclusion_prompt_section('session'))
