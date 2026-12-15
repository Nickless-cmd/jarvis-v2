import pytest


@pytest.mark.parametrize('flag', ['tool_client_projection_pilot', 'routine_classified_source_pilot'])
def test_model_history_omits_raw_tools_and_unclassified_compact_summary(isolated_runtime, monkeypatch, flag):
    from core.runtime import db_core
    from core.services import prompt_contract as pc
    db_core.set_runtime_state_value('tool_client_projection_pilot', False)
    db_core.set_runtime_state_value('routine_classified_source_pilot', False)
    history = [{'role': 'user', 'content': 'Question'},
               {'role': 'tool', 'content': 'TOOL_HISTORY_SENTINEL'}]
    monkeypatch.setattr(pc, 'chat_session_messages_since_last_compact', lambda *args, **kwargs: history)
    monkeypatch.setattr(pc, '_get_compact_marker_for_transcript', lambda sid: 'COMPACT_SECRET_SENTINEL')
    calls = []
    monkeypatch.setattr(pc, '_maybe_auto_compact_session', lambda *args: calls.append(args))
    db_core.set_runtime_state_value(flag, True)
    structured = pc._build_structured_transcript_messages('session-x', limit=10, include=True)
    flat = pc._recent_transcript_section('session-x', limit=10, include=True)
    assert 'TOOL_HISTORY_SENTINEL' not in repr(structured) + str(flat)
    assert 'COMPACT_SECRET_SENTINEL' not in repr(structured)
    assert not calls
    db_core.set_runtime_state_value(flag, False)
    legacy = pc._build_structured_transcript_messages('session-x', limit=10, include=True)
    assert 'COMPACT_SECRET_SENTINEL' in repr(legacy)
    assert calls


@pytest.mark.parametrize('flag', ['tool_client_projection_pilot', 'routine_classified_source_pilot'])
def test_model_history_redacts_approval_arguments_under_either_security_pilot(isolated_runtime, monkeypatch, flag):
    from core.runtime import db_core
    from core.services import prompt_contract as pc
    db_core.set_runtime_state_value('tool_client_projection_pilot', False)
    db_core.set_runtime_state_value('routine_classified_source_pilot', False)
    history = [{'role': 'user', 'content': 'Question'},
               {'role': 'approval_request', 'content': 'Afvist: private-tool ARGUMENT_SENTINEL'}]
    monkeypatch.setattr(pc, 'chat_session_messages_since_last_compact', lambda *args, **kwargs: history)
    monkeypatch.setattr(pc, '_get_compact_marker_for_transcript', lambda sid: None)
    monkeypatch.setattr(pc, '_maybe_auto_compact_session', lambda *args: None)
    db_core.set_runtime_state_value(flag, True)
    structured = pc._build_structured_transcript_messages('session-x', limit=10, include=True)
    flat = pc._recent_transcript_section('session-x', limit=10, include=True)
    assert 'ARGUMENT_SENTINEL' not in repr(structured) + str(flat)
    assert 'godkendelsesudfald' in repr(structured).lower()
    db_core.set_runtime_state_value(flag, False)
    assert 'ARGUMENT_SENTINEL' in repr(pc._build_structured_transcript_messages('session-x', limit=10, include=True))


def test_model_history_does_not_replay_unclassified_assistant_derivatives(isolated_runtime, monkeypatch):
    from core.runtime import db_core
    from core.services import prompt_contract as pc
    db_core.set_runtime_state_value('tool_client_projection_pilot', False)
    db_core.set_runtime_state_value('routine_classified_source_pilot', False)
    history = [{'role': 'user', 'content': 'Question'},
               {'role': 'assistant', 'content': 'ASSISTANT_DERIVED_SENTINEL',
                'reasoning_content': 'REASONING_DERIVED_SENTINEL'}]
    monkeypatch.setattr(pc, 'chat_session_messages_since_last_compact', lambda *args, **kwargs: history)
    monkeypatch.setattr(pc, '_get_compact_marker_for_transcript', lambda sid: None)
    monkeypatch.setattr(pc, '_maybe_auto_compact_session', lambda *args: None)
    db_core.set_runtime_state_value('tool_client_projection_pilot', True)
    structured = pc._build_structured_transcript_messages('session-x', limit=10, include=True)
    flat = pc._recent_transcript_section('session-x', limit=10, include=True)
    assert 'ASSISTANT_DERIVED_SENTINEL' not in repr(structured) + str(flat)
    assert 'REASONING_DERIVED_SENTINEL' not in repr(structured)
    db_core.set_runtime_state_value('tool_client_projection_pilot', False)
    assert 'ASSISTANT_DERIVED_SENTINEL' in repr(pc._build_structured_transcript_messages('session-x', limit=10, include=True))


@pytest.mark.parametrize('flag', ['tool_client_projection_pilot', 'routine_classified_source_pilot'])
def test_other_prompt_builders_block_unclassified_tool_and_member_history(isolated_runtime, monkeypatch, tmp_path, flag):
    from types import SimpleNamespace
    from core.runtime import db_core, workspace_paths
    from core.identity import users, session_access
    from core.services import chat_sessions
    from core.services.prompt_sections import memory_recall
    from core.services.visible_member_prompt import build_member_prompt
    db_core.set_runtime_state_value('tool_client_projection_pilot', False)
    db_core.set_runtime_state_value('routine_classified_source_pilot', False)
    monkeypatch.setattr(memory_recall, 'recent_chat_tool_messages',
                        lambda *args, **kwargs: [{'content': 'TOOL_RECALL_SENTINEL'}])
    member = SimpleNamespace(role='member', workspace='member-ws', name='Member')
    monkeypatch.setattr(users, 'find_user_by_discord_id', lambda uid: member)
    monkeypatch.setattr(session_access, 'arbejdsrum_for', lambda uid: 'member-ws')
    monkeypatch.setattr(workspace_paths, 'workspace_dir', lambda uid: tmp_path)
    monkeypatch.setattr(chat_sessions, 'get_session_owner', lambda sid: 'member-id')
    monkeypatch.setattr(chat_sessions, 'recent_chat_session_messages', lambda sid, limit: [
        {'role': 'user', 'content': 'User text'},
        {'role': 'assistant', 'content': 'MEMBER_ASSISTANT_SENTINEL',
         'created_at': '2026-12-01T12:00:00+00:00'}])
    db_core.set_runtime_state_value(flag, True)
    assert 'TOOL_RECALL_SENTINEL' not in repr(memory_recall._recent_tool_recall_lines('session', limit=3))
    prompt = build_member_prompt(user_id='member-id', session_id='session')
    assert 'MEMBER_ASSISTANT_SENTINEL' not in repr(prompt.transcript_messages)
    assert 'User text' in repr(prompt.transcript_messages)
    db_core.set_runtime_state_value(flag, False)
    assert 'TOOL_RECALL_SENTINEL' in repr(memory_recall._recent_tool_recall_lines('session', limit=3))
    assert 'MEMBER_ASSISTANT_SENTINEL' in repr(build_member_prompt(user_id='member-id', session_id='session').transcript_messages)
