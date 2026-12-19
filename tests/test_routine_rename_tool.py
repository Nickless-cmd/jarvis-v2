"""Række 01 (lukning e1): modellens værktøj `routine_change` er kaldestedet for present_routine_change.

Kører gennem produktionsvejen: get_tool_definitions(scope=chat) → execute_tool → RoutineService.update →
present_routine_change → remember_native → lookup_native → historik-projektion. Ægte DB, ingen mocks af kortet.
"""
from __future__ import annotations

import json

import pytest

from tests.test_intelligent_ui_lukning_d1_outcome import card_env, _run, _history_blocks  # noqa: F401


@pytest.fixture
def routine(card_env):
    from core.runtime import db_core, db_routines
    from core.identity import workspace_context
    uid, sid = card_env
    ws = workspace_context.current_workspace_name()
    rid = db_routines.create_routine(
        owner_user_id=uid, access_scope='user_private', name='Gammel', instruction=b'HEMMELIG INSTRUKTION',
        capability_scope='chat', trigger_kind='manual', trigger_config={}, permission_policy={},
        delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={}, workspace_name=ws)['routine_id']
    db_core.set_runtime_state_value('routine_card_pilot', True)
    return uid, sid, rid


def test_01_model_tool_is_advertised_and_emits_native_card_in_a_chat_turn(routine):
    from core.services import registered_tool_cards as rtc
    from core.services.tool_execution_trace import bind_execution
    from core.tools.simple_tools import execute_tool
    from core.tools.tool_definition_listing import get_tool_definitions
    from core.tools.tool_scoping import filter_tool_definitions  # noqa: F401

    uid, sid, rid = routine
    names = {d['function']['name'] for d in get_tool_definitions(scope='chat', role='owner')} \
        if 'role' in get_tool_definitions.__code__.co_varnames else {d['function']['name'] for d in get_tool_definitions(scope='chat')}
    assert 'routine_change' in names
    run = _run('a')
    with bind_execution('c01-real', None, run_id=run, session_id=sid, tool_name='routine_change'):
        result = execute_tool('routine_change', {'routine_id': rid, 'name': 'Morgenrutine'})
    assert result['status'] == 'ok' and result['name'] == 'Morgenrutine' and result['verified'] is True
    card = rtc.lookup_native(session_id=sid, run_id=run, call_id='c01-real')
    assert card and card['tool'] == 'routine_change' and card['text'].startswith('Morgenrutine')
    dump = json.dumps(_history_blocks(card, sid), ensure_ascii=False)
    assert 'HEMMELIG' not in dump
    from core.runtime import db_routines
    assert db_routines.get_routine(rid, decrypt_for=uid).get('name') == 'Morgenrutine'


def test_01_tool_is_hidden_and_refuses_without_pilot_or_for_foreign_routine(routine):
    from core.runtime import db_core, db_routines
    from core.services import registered_tool_cards as rtc
    from core.services.tool_execution_trace import bind_execution
    from core.tools.routine_rename_tool import rename_routine
    from core.tools.tool_definition_listing import get_tool_definitions

    uid, sid, rid = routine
    # Skjult i code-scope og for member-rolle
    assert 'routine_change' not in {d['function']['name'] for d in get_tool_definitions(scope='code', role='owner')}
    assert 'routine_change' not in {d['function']['name'] for d in get_tool_definitions(scope='chat', role='member')}

    # Fremmed rutine (tilhører anden ejer i DB) afvises uden kort
    from core.identity import workspace_context
    ws = workspace_context.current_workspace_name()
    foreign_rid = db_routines.create_routine(
        owner_user_id='anden-ejer', access_scope='user_private', name='Andens', instruction=b'PRIVAT',
        capability_scope='chat', trigger_kind='manual', trigger_config={}, permission_policy={},
        delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={}, workspace_name=ws)['routine_id']
    run_f = _run('f')
    with bind_execution('c01-foreign', None, run_id=run_f, session_id=sid, tool_name='routine_change'):
        assert rename_routine({'routine_id': foreign_rid, 'name': 'Kapret'})['status'] == 'error'
    assert rtc.lookup_native(session_id=sid, run_id=run_f, call_id='c01-foreign') is None
    assert db_routines.get_routine(foreign_rid, decrypt_for='anden-ejer').get('name') == 'Andens'

    assert rename_routine({'routine_id': 'findes-ikke', 'name': 'X'})['status'] == 'error'
    assert rename_routine({'routine_id': rid, 'name': 'X', 'extra': 1})['status'] == 'error'
    db_core.set_runtime_state_value('routine_card_pilot', False)
    assert 'routine_change' not in {d['function']['name'] for d in get_tool_definitions(scope='chat', role='owner')}
    assert rename_routine({'routine_id': rid, 'name': 'X'})['status'] == 'error'
    assert db_routines.get_routine(rid, decrypt_for=uid).get('name') == 'Gammel'


@pytest.mark.asyncio
async def test_01_routine_change_emits_projected_sse_card_without_leaking_secrets(routine):
    from core.services import registered_tool_cards as rtc
    from core.services.projected_sse_output import project_sse_stream
    from core.services.tool_execution_trace import bind_execution
    from core.tools.simple_tools import execute_tool

    uid, sid, rid = routine
    run = _run('b')
    with bind_execution('c01-sse', None, run_id=run, session_id=sid, tool_name='routine_change'):
        result = execute_tool('routine_change', {'routine_id': rid, 'name': 'Aftenrutine'})
    assert result['status'] == 'ok' and result['verified'] is True
    card = rtc.lookup_native(session_id=sid, run_id=run, call_id='c01-sse')
    assert card is not None
    sealed = rtc.seal_delivery(card, index=1, run_id=run)
    raw_frame = (
        'event: system_event\ndata: '
        + json.dumps({'type': 'system_event', 'kind': 'registered_tool_card', 'payload': sealed})
        + '\n\n'
    )

    async def _gen():
        yield raw_frame

    delivered = ''.join([f async for f in project_sse_stream(_gen(), trusted_run_id=run, trusted_session_id=sid)])
    assert delivered.count('registered_tool_card') == 1
    assert 'Aftenrutine' in delivered
    assert 'HEMMELIG' not in delivered and 'proof' not in delivered
