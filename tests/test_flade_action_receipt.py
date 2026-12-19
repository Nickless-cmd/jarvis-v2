from __future__ import annotations

import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import HTTPException


@pytest.fixture(autouse=True)
def synthetic_receipt_key(monkeypatch):
    # Also inherited by the process-restart test; never reads a real runtime key.
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-receipt-test-key-' * 3)


@pytest.fixture
def route_env(monkeypatch, tmp_path):
    from core.runtime import db_core
    from apps.api.jarvis_api.routes import flade_deferred_turn as route

    monkeypatch.setattr(db_core, 'DB_PATH', tmp_path / 'actions.db')
    with db_core.connect() as conn:
        conn.execute('CREATE TABLE chat_sessions (session_id TEXT PRIMARY KEY)')
    monkeypatch.setattr(route, '_current_user_id', lambda: 'owner')
    monkeypatch.setattr(route, '_current_workspace', lambda: 'workspace', raising=False)
    from core.services import flade_action_receipt as _receipts
    _receipts.migrate()
    monkeypatch.setattr(route, '_kraev_adgang', lambda _: None)
    monkeypatch.setattr(route, '_source_message_belongs', lambda *_: True)
    monkeypatch.setattr(route, '_authorise_manifest', lambda *_: None)
    monkeypatch.setattr(route, '_revalidate_token', lambda *_: None)
    from core.services import flade_action_manifest
    monkeypatch.setattr(flade_action_manifest, 'enabled', lambda: True)
    return route


async def invoke(route, body):
    from types import SimpleNamespace
    state = SimpleNamespace(jarvis_user_id='owner',
                            jarvis_token_metadata={'status': 'verified', 'principal': 'owner'})
    return await route.flade_deferred_tool_turn(body, SimpleNamespace(state=state))


def request(route, key='a-123', location='A'):
    return route.DeferredToolTurnBody(
        actionId=key,
        address={'conversationId': 'c1', 'sourceMessageId': 'm1',
                 'widgetInstanceId': 'w1', 'contentRevision': 0},
        tool='weather', arguments={'location': location},
    )


def test_duplicate_and_changed_payload_do_not_dispatch(route_env, monkeypatch):
    route = route_env
    calls = []
    monkeypatch.setattr(route, '_execute_chat_tool', lambda *args: (calls.append(args) or {'status': 'ok'}, {'weather'}))
    first = asyncio.run(invoke(route, request(route)))
    second = asyncio.run(invoke(route, request(route)))
    assert first['status'] == 'delivered'
    assert second['status'] == 'recorded'
    assert second['outcome'] == 'delivered'
    assert len(calls) == 1
    with pytest.raises(HTTPException) as exc:
        asyncio.run(invoke(route, request(route, location='B')))
    assert exc.value.status_code == 409
    assert len(calls) == 1


def test_concurrent_duplicate_and_lost_response_do_not_dispatch_twice(route_env, monkeypatch):
    route = route_env
    started, release = threading.Event(), threading.Event()
    calls = []
    def execute(*args):
        calls.append(args)
        started.set()
        assert release.wait(5)
        return {'status': 'ok'}, {'weather'}
    monkeypatch.setattr(route, '_execute_chat_tool', execute)
    with ThreadPoolExecutor() as pool:
        first = pool.submit(lambda: asyncio.run(invoke(route, request(route))))
        assert started.wait(5)
        duplicate = asyncio.run(invoke(route, request(route)))
        release.set()
        first.result(timeout=5)
    assert duplicate['status'] == 'unknown'
    assert len(calls) == 1
    assert asyncio.run(invoke(route, request(route)))['status'] == 'recorded'
    assert len(calls) == 1


def test_crashed_dispatch_stays_unknown_and_cannot_retry(route_env, monkeypatch):
    route = route_env
    calls = []
    def crash(*args):
        calls.append(args)
        raise RuntimeError('uncertain side effect')
    monkeypatch.setattr(route, '_execute_chat_tool', crash)
    first = asyncio.run(invoke(route, request(route)))
    second = asyncio.run(invoke(route, request(route)))
    assert first['status'] == second['status'] == 'unknown'
    assert first['retryable'] is False
    assert len(calls) == 1


def test_missing_principal_rejected_before_execution(route_env, monkeypatch):
    route = route_env
    monkeypatch.setattr(route, '_current_user_id', lambda: '')
    monkeypatch.setattr(route, '_execute_chat_tool', lambda *_: pytest.fail('dispatched'))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(invoke(route, request(route)))
    assert exc.value.status_code == 401


@pytest.mark.parametrize('status', ['blocked', 'pending', 'partial', 'unknown'])
def test_non_success_status_is_not_delivered(route_env, monkeypatch, status):
    route = route_env
    monkeypatch.setattr(route, '_execute_chat_tool', lambda *_: ({'status': status}, {'weather'}))
    result = asyncio.run(invoke(route, request(route, key=status)))
    assert result['status'] != 'delivered'
    assert result['retryable'] is False


def test_missing_action_id_is_rejected_with_clear_fallback(route_env, monkeypatch):
    route = route_env
    monkeypatch.setattr(route, '_execute_chat_tool', lambda *_: pytest.fail('dispatched'))
    body = route.DeferredToolTurnBody(address={'conversationId': 'c', 'sourceMessageId': 'm',
                                              'widgetInstanceId': 'w'}, tool='weather')
    with pytest.raises(HTTPException) as exc:
        asyncio.run(invoke(route, body))
    assert exc.value.status_code == 409
    assert 'opdat' in exc.value.detail.lower()


def test_same_action_id_in_another_workspace_is_not_redispatched(route_env, monkeypatch):
    route = route_env
    calls = []
    monkeypatch.setattr(route, '_execute_chat_tool', lambda *_: (calls.append(1) or {'status': 'ok'}, {'weather'}))
    asyncio.run(invoke(route, request(route)))
    monkeypatch.setattr(route, '_current_workspace', lambda: 'other')
    with pytest.raises(HTTPException) as exc:
        asyncio.run(invoke(route, request(route)))
    assert exc.value.status_code == 409
    assert calls == [1]



def test_workspace_required_before_dispatch(route_env, monkeypatch):
    route = route_env
    monkeypatch.setattr(route, '_current_workspace', lambda: '')
    monkeypatch.setattr(route, '_execute_chat_tool', lambda *_: pytest.fail('dispatched'))
    with pytest.raises(HTTPException):
        asyncio.run(invoke(route, request(route)))


def test_receipt_does_not_store_result_or_errors(route_env, monkeypatch):
    from core.runtime import db_core
    route = route_env
    monkeypatch.setattr(route, '_execute_chat_tool', lambda *_: ({'status': 'ok', 'secret': 'sentinel-secret'}, {'weather'}))
    result = asyncio.run(invoke(route, request(route)))
    assert result['status'] == 'delivered'
    with db_core.connect() as conn:
        rows = list(conn.execute('SELECT * FROM flade_action_receipts'))
    assert 'sentinel-secret' not in repr(rows)
    assert 'sentinel-secret' not in repr(asyncio.run(invoke(route, request(route))))


def test_claim_survives_process_restart_and_receipt_contains_no_payload(route_env):
    import subprocess
    import sys
    from core.runtime import db_core
    from core.services import flade_action_receipt as receipts
    payload = {'tool': 'weather', 'secret': 'private-result-sentinel'}
    assert receipts.claim('owner', 'workspace', 'c1', 'id-process', payload)[0] == 'claimed'
    code = '''
import sys
from pathlib import Path
from core.runtime import db_core
from core.services import flade_action_receipt as r
db_core.DB_PATH = Path(sys.argv[1])
print(r.claim("owner", "workspace", "c1", "id-process", {"tool":"weather", "secret":"private-result-sentinel"})[0])
'''
    result = subprocess.run([sys.executable, '-c', code, str(db_core.DB_PATH)],
                            capture_output=True, text=True, check=True)
    assert result.stdout.strip() == 'unknown'
    with db_core.connect() as conn:
        assert 'private-result-sentinel' not in repr(list(conn.execute('SELECT * FROM flade_action_receipts')))


def test_legacy_unverified_principal_cannot_dispatch(route_env, monkeypatch):
    from types import SimpleNamespace
    route = route_env
    monkeypatch.setattr(route, '_execute_chat_tool', lambda *_: pytest.fail('dispatched'))
    request_state = SimpleNamespace(state=SimpleNamespace(jarvis_user_id='owner',
                                    jarvis_token_metadata={'status': 'unknown'}))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(route.flade_deferred_tool_turn(request(route), request_state))
    assert exc.value.status_code == 403


def test_http_middleware_rejects_legacy_header_and_binds_verified_token(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes import flade_deferred_turn as route
    from core.runtime import db_core
    from core.runtime.jarvisx_auth import issue_token

    monkeypatch.setenv('JARVISX_AUTH_REQUIRED', '0')
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'a' * 64)
    monkeypatch.setattr(db_core, 'DB_PATH', tmp_path / 'http.db')
    with db_core.connect() as conn:
        conn.execute("CREATE TABLE runtime_state_kv (key TEXT PRIMARY KEY, value_json TEXT NOT NULL, updated_at TEXT NOT NULL)")
        conn.execute('CREATE TABLE chat_sessions (session_id TEXT PRIMARY KEY)')
    from core.services import flade_action_receipt as _receipts
    _receipts.migrate()
    monkeypatch.setattr(route, '_kraev_adgang', lambda _: None)
    monkeypatch.setattr(route, '_source_message_belongs', lambda *_: True)
    monkeypatch.setattr(route, '_authorise_manifest', lambda *_: None)
    from core.services import flade_action_manifest
    monkeypatch.setattr(flade_action_manifest, 'enabled', lambda: True)
    calls = []
    monkeypatch.setattr(route, '_execute_chat_tool', lambda *_: (calls.append(1) or {'status': 'ok'}, {'weather'}))
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(route.router)
    body = {'actionId': 'one', 'address': {'conversationId': 'c1', 'sourceMessageId': 'm1',
            'widgetInstanceId': 'w1', 'contentRevision': 0}, 'tool': 'weather', 'arguments': {}}
    with TestClient(app) as client:
        response = client.post('/chat/flade/deferred-turn', json=body, headers={'X-JarvisX-User': 'owner'})
        assert response.status_code == 403
        token = issue_token(user_id='owner', role='owner')['token']
        response = client.post('/chat/flade/deferred-turn', json=body, headers={'Authorization': f'Bearer {token}'})
        assert response.status_code == 200
        assert response.json()['status'] == 'delivered'
    assert calls == [1]


def test_first_response_never_exposes_unclassified_result_or_error(route_env, monkeypatch):
    route = route_env
    monkeypatch.setattr(route, '_execute_chat_tool', lambda *_: ({'status': 'ok', 'secret': 'private-result-sentinel'}, {'weather'}))
    result = asyncio.run(invoke(route, request(route, key='success')))
    assert result['status'] == 'delivered'
    assert 'private-result-sentinel' not in repr(result)
    monkeypatch.setattr(route, '_execute_chat_tool', lambda *_: ({'status': 'error', 'error': 'private-error-sentinel'}, {'weather'}))
    result = asyncio.run(invoke(route, request(route, key='failure')))
    assert result['status'] == 'failed'
    assert 'private-error-sentinel' not in repr(result)


def test_approval_id_from_same_session_cannot_be_queried_without_action_binding(route_env, monkeypatch):
    from types import SimpleNamespace
    route = route_env
    body = route.DeferredApprovalStatusBody(address={
        'conversationId': 'c1', 'sourceMessageId': 'm1', 'widgetInstanceId': 'foreign',
        'contentRevision': 0,
    }, approvalId='stolen-same-session')
    import core.services.visible_runs as visible_runs
    monkeypatch.setattr(visible_runs, '_get_visible_approval_state', lambda *_: {
        'session_id': 'c1', 'status': 'approved', 'result_text': 'private-result-sentinel',
    })
    state = SimpleNamespace(jarvis_user_id='owner',
                            jarvis_token_metadata={'status': 'verified', 'principal': 'owner'})
    with pytest.raises(HTTPException) as exc:
        asyncio.run(route.flade_deferred_tool_status(body, SimpleNamespace(state=state)))
    assert exc.value.status_code == 403


def test_incompatible_existing_receipt_schema_fails_closed(route_env, monkeypatch):
    from core.runtime import db_core
    route = route_env
    with db_core.connect() as conn:
        conn.execute('DROP TABLE flade_action_receipts')
        conn.execute('CREATE TABLE flade_action_receipts (principal TEXT)')
    monkeypatch.setattr(route, '_execute_chat_tool', lambda *_: pytest.fail('dispatched without valid schema'))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(invoke(route, request(route)))
    assert exc.value.status_code == 503


def test_receipt_survives_deletion_and_reuse_of_named_session(isolated_runtime):
    from core.services import chat_sessions, flade_action_receipt as receipts

    sid = 'routine-reused-session'
    chat_sessions.get_or_create_named_session(sid, 'Routine')
    payload = {'tool': 'example_mutation', 'arguments': {'version': 1}}
    assert receipts.claim('owner', 'workspace', sid, 'same-intent', payload)[0] == 'claimed'
    receipts.finish('owner', 'workspace', sid, 'same-intent', 'delivered')
    chat_sessions.delete_chat_session(sid)
    chat_sessions.get_or_create_named_session(sid, 'Routine again')
    state, receipt = receipts.claim('owner', 'workspace', sid, 'same-intent', payload)
    assert state == 'complete'
    assert receipt['outcome'] == 'delivered'


def test_new_claim_removes_old_delete_trigger_before_dispatch(isolated_runtime):
    from core.runtime import db_core
    from core.services import chat_sessions, flade_action_receipt as receipts

    sid = 'old-trigger-session'
    chat_sessions.get_or_create_named_session(sid, 'Routine')
    with db_core.connect() as conn:
        receipts._schema(conn)
        conn.execute('DROP TRIGGER IF EXISTS flade_action_receipts_session_delete')
        conn.execute('''CREATE TRIGGER flade_action_receipts_session_delete
            AFTER DELETE ON chat_sessions BEGIN
                DELETE FROM flade_action_receipts WHERE conversation = OLD.session_id;
            END''')
    payload = {'tool': 'example_mutation'}
    assert receipts.claim('owner', 'workspace', sid, 'intent', payload)[0] == 'claimed'
    chat_sessions.delete_chat_session(sid)
    chat_sessions.get_or_create_named_session(sid, 'Routine')
    assert receipts.claim('owner', 'workspace', sid, 'intent', payload)[0] == 'unknown'


def test_legacy_worker_cannot_reinstall_destructive_trigger_after_new_claim(isolated_runtime):
    from core.runtime import db_core
    from core.services import chat_sessions, flade_action_receipt as receipts

    sid = 'mixed-worker-session'
    chat_sessions.get_or_create_named_session(sid, 'Routine')
    payload = {'tool': 'example_mutation'}
    assert receipts.claim('owner', 'workspace', sid, 'intent', payload)[0] == 'claimed'
    receipts.finish('owner', 'workspace', sid, 'intent', 'delivered')
    # Exact schema operation used by the former worker on every claim.
    with db_core.connect() as conn:
        conn.execute('''CREATE TRIGGER IF NOT EXISTS flade_action_receipts_session_delete
            AFTER DELETE ON chat_sessions BEGIN
                DELETE FROM flade_action_receipts WHERE conversation = OLD.session_id;
            END''')
    chat_sessions.delete_chat_session(sid)
    chat_sessions.get_or_create_named_session(sid, 'Routine')
    assert receipts.claim('owner', 'workspace', sid, 'intent', payload)[0] == 'complete'


def test_offline_migration_protects_existing_receipts_before_first_new_claim(isolated_runtime):
    from core.runtime import db_core
    from core.services import chat_sessions, flade_action_receipt as receipts

    sid = 'offline-migration'
    chat_sessions.get_or_create_named_session(sid, 'Routine')
    with db_core.connect() as conn:
        receipts._schema(conn)
        conn.execute("INSERT INTO flade_action_receipts VALUES ('owner', 'workspace', ?, 'id', 'hash', 'delivered')", (sid,))
        conn.execute('DROP TRIGGER flade_action_receipts_session_delete')
        conn.execute('''CREATE TRIGGER flade_action_receipts_session_delete
            AFTER DELETE ON chat_sessions BEGIN
                DELETE FROM flade_action_receipts WHERE conversation = OLD.session_id;
            END''')
    receipts.migrate()
    chat_sessions.delete_chat_session(sid)
    with db_core.connect() as conn:
        assert conn.execute("SELECT outcome FROM flade_action_receipts WHERE conversation=?", (sid,)).fetchone()[0] == 'delivered'


def test_one_hundred_simulated_mutations_remain_at_most_once_on_replay(isolated_runtime):
    from core.services import chat_sessions, flade_action_receipt as receipts

    sid = 'hundred-intentions'
    chat_sessions.get_or_create_named_session(sid, 'Routine')
    effects = []
    for i in range(100):
        action, payload = f'intent-{i}', {'version': i, 'operation': 'simulated'}
        if receipts.claim('owner', 'workspace', sid, action, payload)[0] == 'claimed':
            effects.append(i)  # Simulated effect; no external tool is dispatched.
            if i % 2:
                receipts.finish('owner', 'workspace', sid, action, 'delivered')
        if i % 10 == 0:
            chat_sessions.delete_chat_session(sid)
            chat_sessions.get_or_create_named_session(sid, 'Routine')
        expected = 'complete' if i % 2 else 'unknown'
        for _ in range(3):
            assert receipts.claim('owner', 'workspace', sid, action, payload)[0] == expected
            assert receipts.claim('owner', 'workspace', sid, action, {'version': -1})[0] == 'conflict'
    assert effects == list(range(100))


def _unmigrated_route(monkeypatch, tmp_path):
    """Route + schema without the migration marker, as before ``migrate()`` ran."""
    from core.runtime import db_core
    from apps.api.jarvis_api.routes import flade_deferred_turn as route

    monkeypatch.setattr(db_core, 'DB_PATH', tmp_path / 'unmigrated.db')
    with db_core.connect() as conn:
        conn.execute('CREATE TABLE chat_sessions (session_id TEXT PRIMARY KEY)')
    monkeypatch.setattr(route, '_current_user_id', lambda: 'owner')
    monkeypatch.setattr(route, '_current_workspace', lambda: 'workspace', raising=False)
    monkeypatch.setattr(route, '_kraev_adgang', lambda _: None)
    monkeypatch.setattr(route, '_source_message_belongs', lambda *_: True)
    monkeypatch.setattr(route, '_authorise_manifest', lambda *_: None)
    monkeypatch.setattr(route, '_revalidate_token', lambda *_: None)
    from core.services import flade_action_manifest
    monkeypatch.setattr(flade_action_manifest, 'enabled', lambda: True)
    return route


def test_route_refuses_traffic_before_migration_marker_exists(monkeypatch, tmp_path):
    """A database where migrate() never ran must not admit an effect."""
    route = _unmigrated_route(monkeypatch, tmp_path)
    from core.services import flade_action_receipt as receipts

    assert receipts.migration_verified() is False
    dispatched: list = []
    monkeypatch.setattr(route, '_execute_chat_tool',
                        lambda *args: (dispatched.append(args) or {'status': 'ok'}, {'weather'}))
    with pytest.raises(HTTPException) as refused:
        asyncio.run(invoke(route, request(route)))
    assert refused.value.status_code == 503
    assert dispatched == []


def test_migration_marker_persists_across_restart(monkeypatch, tmp_path):
    """The marker is durable: a reloaded module and a new connection still see it."""
    from core.runtime import db_core
    from core.services import flade_action_receipt as receipts
    import importlib

    monkeypatch.setattr(db_core, 'DB_PATH', tmp_path / 'restart.db')
    with db_core.connect() as conn:
        conn.execute('CREATE TABLE chat_sessions (session_id TEXT PRIMARY KEY)')
    receipts.migrate()
    assert receipts.migration_verified() is True

    reloaded = importlib.reload(receipts)
    try:
        assert reloaded.migration_verified() is True
        reloaded.migrate()  # a second startup must be a no-op, not a duplicate row
        with db_core.connect() as conn:
            rows = conn.execute('SELECT COUNT(*) FROM flade_action_receipt_migration').fetchone()[0]
        assert rows == 1
    finally:
        importlib.reload(receipts)


def test_restart_without_marker_still_refuses(monkeypatch, tmp_path):
    """Restarting an unmigrated database does not silently open the gate."""
    import importlib
    from core.services import flade_action_receipt as receipts

    route = _unmigrated_route(monkeypatch, tmp_path)
    reloaded = importlib.reload(receipts)
    try:
        assert reloaded.migration_verified() is False
        with pytest.raises(HTTPException) as refused:
            asyncio.run(invoke(route, request(route)))
        assert refused.value.status_code == 503
    finally:
        importlib.reload(receipts)
