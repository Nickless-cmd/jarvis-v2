from __future__ import annotations

import importlib
import pytest
from dataclasses import dataclass


@dataclass
class Result:
    tool_call_id: str
    tool_name: str
    content: str


@dataclass
class Exchange:
    text: str
    tool_calls: list[dict]
    results: list[Result]


def test_agentic_checkpoint_prompt_surfaces_last_round_state(isolated_runtime) -> None:
    checkpoints = importlib.import_module("core.services.agentic_checkpoints")
    checkpoints = importlib.reload(checkpoints)

    checkpoints.save_checkpoint(
        run_id="run-checkpoint",
        session_id="session-checkpoint",
        user_message="fix interrupted loop",
        provider="github-copilot",
        model="gpt-4o-mini",
        round_index=2,
        phase="round-complete",
        exchanges=[
            Exchange(
                text="read the files",
                tool_calls=[
                    {
                        "id": "call-1",
                        "type": "function",
                        "function": {"name": "read_file", "arguments": {"path": "README.md"}},
                    }
                ],
                results=[Result("call-1", "read_file", "README content")],
            )
        ],
        partial_text="I found the likely cause.",
    )

    section = checkpoints.checkpoint_prompt_section("session-checkpoint")

    assert section is not None
    assert "run-checkpoint" in section
    assert "round: 2" in section
    assert "read_file" in section
    assert "README content" in section
    assert "I found the likely cause" in section


def test_source_dependent_checkpoint_does_not_store_or_replay_derived_content(isolated_runtime):
    from core.services import agentic_checkpoints as checkpoints
    from core.services.visible_followup_events import ToolExchange, ToolResult
    sentinel = 'CLASSIFIED_CHECKPOINT_SENTINEL'
    exchanges = [ToolExchange(text='', tool_calls=[], results=[
        ToolResult(tool_call_id='call', tool_name='list_my_routines', content=sentinel,
                   source_ref={'proof': 'PRIVATE_SOURCE_SENTINEL'})]),
        ToolExchange(text=sentinel, tool_calls=[{'id': 'two', 'function': {
            'name': 'tool', 'arguments': {'query': sentinel}}}], results=[])]
    checkpoints.save_checkpoint(run_id='classified', session_id='session', user_message='user',
        provider='mock', model='mock', round_index=1, phase='round', exchanges=exchanges,
        partial_text=sentinel, exit_reason=sentinel, evidence={'detail': sentinel})
    assert sentinel not in repr(checkpoints._load()['classified'])
    assert 'PRIVATE_SOURCE_SENTINEL' not in repr(checkpoints._load()['classified'])
    assert sentinel not in str(checkpoints.checkpoint_prompt_section('session'))
    # Later rounds can drop old exchanges; dependence remains sticky.
    checkpoints.save_checkpoint(run_id='classified', session_id='session', user_message='user',
        provider='mock', model='mock', round_index=25, phase='round', exchanges=[],
        partial_text=sentinel, exit_reason=sentinel, evidence={'detail': sentinel})
    assert sentinel not in repr(checkpoints._load()['classified'])


def test_source_pilot_neutralizes_checkpoint_even_if_old_source_marker_was_lost(isolated_runtime):
    from core.runtime import db_core
    from core.services import agentic_checkpoints as checkpoints
    db_core.set_runtime_state_value('routine_classified_source_pilot', True)
    secret = 'DERIVED_AFTER_SOURCE_WAS_DROPPED'
    checkpoints.save_checkpoint(run_id='lost-source', session_id='session', user_message='user',
        provider='mock', model='mock', round_index=25, phase='round',
        exchanges=[Exchange(text=secret, tool_calls=[], results=[])], partial_text=secret,
        evidence={'detail': secret})
    assert secret not in repr(checkpoints._load()['lost-source'])


@pytest.mark.parametrize("flag", ["tool_client_projection_pilot", "routine_classified_source_pilot"])
def test_source_pilot_does_not_replay_legacy_unclassified_checkpoint(isolated_runtime, flag):
    from core.runtime import db_core
    from core.services import agentic_checkpoints as checkpoints
    secret = 'OLDER_CHECKPOINT_SENTINEL'
    db_core.set_runtime_state_value('routine_classified_source_pilot', False)
    db_core.set_runtime_state_value('tool_client_projection_pilot', False)
    checkpoints.save_checkpoint(run_id='older', session_id='session', user_message='user',
        provider='mock', model='mock', round_index=1, phase='round',
        exchanges=[Exchange(text=secret, tool_calls=[], results=[])], partial_text=secret)
    assert secret in str(checkpoints.checkpoint_prompt_section('session'))
    db_core.set_runtime_state_value(flag, True)
    assert secret not in str(checkpoints.latest_for_session('session'))
    assert secret not in str(checkpoints.checkpoint_prompt_section('session'))
    db_core.set_runtime_state_value(flag, False)
    assert secret in str(checkpoints.checkpoint_prompt_section('session'))


def test_invalid_source_pilot_flag_fails_closed(isolated_runtime):
    from core.runtime import db_core
    from core.services import agentic_checkpoints as checkpoints
    db_core.set_runtime_state_value('tool_client_projection_pilot', False)
    db_core.set_runtime_state_value('routine_classified_source_pilot', 'invalid')
    checkpoints.save_checkpoint(run_id='bad-flag', session_id='session', user_message='user',
        provider='mock', model='mock', round_index=1, phase='round', exchanges=[],
        partial_text='BAD_FLAG_SENTINEL')
    assert 'BAD_FLAG_SENTINEL' not in repr(checkpoints._load()['bad-flag'])
    assert checkpoints.latest_for_session('session') is None
