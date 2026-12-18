"""tool_client_projection — klientprojektion af værktøjsfelter og historik.

Dækker flag-læsningen, de tre felt-projektioner og kort-grenen i
historik-projektionen: et verificeret kort bærer registrets eget label, og
et kort uden label (eller uden gyldig signatur) udelades.
"""
from __future__ import annotations

import pytest


def test_enabled_reads_the_flag_and_defaults_off(isolated_runtime):
    from core.runtime import db_core
    from core.services import tool_client_projection as tcp

    db_core.set_runtime_state_value('tool_client_projection_pilot', False)
    assert tcp._enabled() is False
    db_core.set_runtime_state_value('tool_client_projection_pilot', True)
    assert tcp._enabled() is True


def test_enabled_is_conservative_on_an_unreadable_flag(isolated_runtime, monkeypatch):
    from core.services import tool_client_projection as tcp

    def boom(*args, **kwargs):
        raise RuntimeError('db nede')

    monkeypatch.setattr('core.runtime.db_core.connect', boom)
    assert tcp._enabled() is True


def test_project_tool_result_redacts_only_when_restricted(monkeypatch):
    from core.services import agentic_checkpoints, tool_client_projection as tcp

    monkeypatch.setattr(agentic_checkpoints, '_unclassified_checkpoint_restricted', lambda: False)
    assert tcp.project_tool_result('rå tekst', 'ok') == 'rå tekst'
    monkeypatch.setattr(agentic_checkpoints, '_unclassified_checkpoint_restricted', lambda: True)
    assert tcp.project_tool_result('rå tekst', 'ok') == tcp.REDACTED_RESULT


def test_project_tool_arguments_and_trace_follow_the_same_gate(monkeypatch):
    from core.services import agentic_checkpoints, tool_client_projection as tcp

    monkeypatch.setattr(agentic_checkpoints, '_unclassified_checkpoint_restricted', lambda: False)
    assert tcp.project_tool_arguments({'a': 1}) == {'a': 1}
    assert tcp.project_visible_trace({'type': 'trace', 'steps': []}) == {'type': 'trace', 'steps': []}
    monkeypatch.setattr(agentic_checkpoints, '_unclassified_checkpoint_restricted', lambda: True)
    assert tcp.project_tool_arguments({'a': 1}) == {}
    assert tcp.project_visible_trace({'type': 'trace', 'steps': []}) == {'type': 'trace'}


def test_is_timestamp_accepts_iso_and_rejects_junk():
    from core.services.tool_client_projection import _is_timestamp

    assert _is_timestamp('2026-01-01T10:00:00Z') is True
    assert _is_timestamp('ikke et tidsstempel') is False
    assert _is_timestamp('x' * 41) is False
    assert _is_timestamp(None) is False


@pytest.mark.parametrize('label_expected', ['Sideopgaver'])
def test_history_card_carries_the_registry_label(isolated_runtime, monkeypatch, label_expected):
    import json

    from core.identity import user_db, workspace_context
    from core.services import attachment_authorization, chat_sessions, keyring_store, tool_client_projection
    from core.services.registered_tool_cards import remember_native, lookup_native
    from core.services.tool_execution_trace import bind_execution
    from core.services.visible_followup_events import ToolResult
    from core.services.visible_turn_accumulator import TurnAccumulator
    from core.tools.tool_scoping import reset_tool_scope, set_tool_scope

    user = user_db.create_user(email='projection-label@example.test', name='A', password='password123')
    uid = user['user_id']
    monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: uid)
    monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *args, **kwargs: b'k' * 32)
    monkeypatch.setattr(tool_client_projection, '_enabled', lambda: True)
    ctx = workspace_context.set_context(workspace_name=user['workspace'], user_id=uid, role='owner')
    scope = set_tool_scope('chat')
    try:
        sid = chat_sessions.create_chat_session()['id']
        workspace_context.set_session_id(sid)
        run = 'visible-' + '4' * 32
        raw = {'status': 'ok', 'side_tasks': [{'owner_user_id': uid, 'title': 'Min opgave', 'status': 'queued'}]}
        with bind_execution('call-4', None, run_id=run, session_id=sid, tool_name='list_side_tasks'):
            remember_native('list_side_tasks', raw)
        turn = TurnAccumulator(content_protocol=True)
        calls = [{'id': 'call-4', 'function': {'name': 'list_side_tasks', 'arguments': '{}'}}]
        results = [ToolResult(tool_call_id='call-4', tool_name='list_side_tasks', content=json.dumps(raw), status='ok',
                              client_card=lookup_native(session_id=sid, run_id=run, call_id='call-4'))]
        turn.add_tools(calls, results)
        blocks = turn.build_blocks('Done')
        session = {'messages': [{'id': 'message-' + 'b' * 32, 'role': 'assistant', 'content': 'Done', 'content_json': blocks}]}
        shown = tool_client_projection.project_historical_session(session, session_id=sid)
        cards = [b for b in shown['messages'][0]['content_json'] if b.get('type') == 'registered_presentation']
        assert cards, 'det verificerede kort skal bære igennem historik-projektionen'
        assert cards[0]['label'] == label_expected
        assert cards[0]['name'] == 'list_side_tasks'
        assert cards[0]['catalog_version'] == 1
        fallback = tool_client_projection.project_historical_session(session, session_id=sid, client_catalog='99')
        fallback_blocks = fallback['messages'][0]['content_json']
        assert not any(b['type'] == 'registered_presentation' for b in fallback_blocks)
        assert any(b['type'] == 'text' and 'Min opgave' in b['text'] for b in fallback_blocks)
    finally:
        reset_tool_scope(scope)
        workspace_context.reset_context(ctx)


def test_history_card_without_a_registered_label_is_omitted(isolated_runtime, monkeypatch):
    from core.services import tool_client_projection

    block = {'type': 'tool_result', 'registered_card': {
        'type': 'registered_tool_card', 'version': 1, 'schema': 'x', 'id': 'a' * 32, 'session_id': 's1',
        'run_id': 'visible-' + 'b' * 32, 'tool': 'ukendt_værktøj', 'text': 'SKJULT', 'proof': 'c' * 64}}
    session = {'messages': [{'id': 'message-' + 'c' * 32, 'role': 'assistant', 'content': 'x',
                             'content_json': [block]}]}
    shown = tool_client_projection.project_historical_session(session, session_id='s1')
    assert 'SKJULT' not in str(shown)
    assert not [b for b in shown['messages'][0]['content_json'] if b.get('type') == 'registered_presentation']
