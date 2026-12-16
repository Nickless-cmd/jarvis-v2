"""Standardstien (pilot-flag OFF) gennem HTTP-ruten med rigtig SQLite og rigtige kvitteringer.

Acceptscenarier 55-58 i docs/analysis/2026-12-16-intelligent-ui-plan.md.
"""
from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

TOOL = {'type': 'tool', 'tool': 'weather', 'arguments': {'location': 'A'}, 'label': 'Hent'}


@pytest.fixture
def runtime(monkeypatch, tmp_path):
    from core.runtime import db_core
    from apps.api.jarvis_api.routes import flade_deferred_turn as route

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-standard-test-key-' * 3)
    monkeypatch.setattr(db_core, 'DB_PATH', tmp_path / 'standard.db')
    surface = {'type': 'box', 'children': [TOOL]}
    content = 'Her:\n```jarvis-ui\n' + json.dumps(surface) + '\n```\nSlut.'
    with db_core.connect() as conn:
        conn.execute('CREATE TABLE chat_sessions (session_id TEXT PRIMARY KEY)')
        # Tom flag-tabel: ruten læser selv pilot-flaget og finder det slået fra.
        conn.execute('CREATE TABLE runtime_state_kv (key TEXT PRIMARY KEY, value_json TEXT)')
        conn.execute('CREATE TABLE chat_messages (message_id TEXT PRIMARY KEY, session_id TEXT, '
                     'role TEXT, content TEXT, user_id TEXT, workspace_name TEXT)')
        conn.execute("INSERT INTO chat_messages VALUES ('m1', 'c1', 'assistant', ?, 'owner', 'ws')",
                     (content,))
    monkeypatch.setattr(route, '_current_user_id', lambda: 'owner')
    monkeypatch.setattr(route, '_current_workspace', lambda: 'ws')
    monkeypatch.setattr(route, '_kraev_adgang', lambda _: None)

    calls: list = []
    behaviour = {'run': lambda: {'status': 'ok'}}

    def execute(name, arguments):
        calls.append((name, arguments))
        return behaviour['run']()

    monkeypatch.setattr(route, 'get_tool_definitions',
                        lambda scope=None: [{'function': {'name': 'weather'}}])
    monkeypatch.setattr(route, 'execute_tool', execute)
    app = FastAPI()
    app.include_router(route.router)
    return TestClient(app), calls, behaviour


def press(client, revision=0, instance='w1', arguments=None, tool='weather'):
    return client.post('/chat/flade/deferred-turn', json={
        'address': {'conversationId': 'c1', 'sourceMessageId': 'm1',
                    'widgetInstanceId': instance, 'contentRevision': revision},
        'tool': tool, 'arguments': {'location': 'A'} if arguments is None else arguments})


def test_55_only_the_action_declared_in_the_message_can_run(runtime):
    client, calls, _ = runtime
    assert press(client, arguments={'location': 'B'}).status_code == 409
    assert press(client, tool='bash').status_code == 409
    assert calls == []
    assert press(client).json()['status'] == 'delivered'
    assert calls == [('weather', {'location': 'A'})]


def test_56_sequential_double_click_mutates_once_even_with_new_instance_id(runtime):
    client, calls, _ = runtime
    assert press(client).json()['status'] == 'delivered'
    second = press(client, instance='another-device').json()
    assert second['code'] == 'stale_revision'
    assert len(calls) == 1


def test_56_concurrent_double_click_mutates_once(runtime):
    client, calls, behaviour = runtime
    started, release = threading.Event(), threading.Event()

    def slow():
        started.set()
        assert release.wait(5)
        return {'status': 'ok'}

    behaviour['run'] = slow
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(press, client)
        assert started.wait(5)
        try:
            second = press(client).json()
        finally:
            release.set()
        assert first.result().json()['status'] == 'delivered'
    assert second['status'] == 'unknown'
    assert len(calls) == 1


def test_57_retry_after_ambiguous_timeout_never_reexecutes(runtime):
    client, calls, behaviour = runtime

    def timeout():
        raise TimeoutError('effect may have happened')

    behaviour['run'] = timeout
    assert press(client).json()['status'] == 'unknown'
    behaviour['run'] = lambda: {'status': 'ok'}
    retry = press(client).json()
    assert (retry['status'], retry['retryable']) == ('unknown', False)
    assert len(calls) == 1


def test_58_stale_and_forged_future_revisions_are_rejected(runtime):
    client, calls, _ = runtime
    assert press(client).json()['address']['contentRevision'] == 1
    assert press(client, revision=1).json()['address']['contentRevision'] == 2
    for revision in (0, 1, 7):
        rejected = press(client, revision=revision).json()
        assert rejected['code'] == 'stale_revision'
        assert rejected['address']['contentRevision'] == 2
    assert len(calls) == 2


def test_known_failure_advances_revision_so_only_a_new_press_runs(runtime):
    client, calls, behaviour = runtime
    behaviour['run'] = lambda: {'status': 'error', 'error': 'x'}
    failed = press(client).json()
    assert (failed['status'], failed['retryable']) == ('failed', False)
    assert failed['address']['contentRevision'] == 1
    assert press(client).json()['code'] == 'stale_revision'
    behaviour['run'] = lambda: {'status': 'ok'}
    assert press(client, revision=1).json()['status'] == 'delivered'
    assert len(calls) == 2


def test_pending_approval_is_not_registered_twice(runtime, monkeypatch):
    from apps.api.jarvis_api.routes import flade_deferred_turn as route
    client, calls, behaviour = runtime
    cards: list = []
    monkeypatch.setattr(route, '_register_approval', lambda *a: cards.append(a) or 'appr-1')
    behaviour['run'] = lambda: {'status': 'approval_needed'}
    assert press(client).json()['status'] == 'approval_required'
    assert press(client).json()['code'] == 'stale_revision'
    assert len(cards) == 1 and len(calls) == 1
