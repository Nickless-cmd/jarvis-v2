"""One logical intervention per user, run and client key, across workers."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi import HTTPException


@pytest.fixture
def run(isolated_runtime):
    from core.services.visible_runs_sections.run_control_state import _set_visible_run_control
    for rid in ('run-a', 'run-b'):
        _set_visible_run_control(rid, {'run_id': rid, 'session_id': 's', 'active': True})
    return 'run-a'


def post(run, key, content='Fortsæt', actor='a'):
    from apps.api.jarvis_api.routes.chat import chat_steer_run
    from core.identity.workspace_context import set_context, reset_context
    token = set_context(workspace_name='local', role='owner', user_id=actor)
    try:
        return chat_steer_run(run, {'content': content, 'idempotency_key': key})
    finally:
        reset_context(token)


def consume(run):
    from core.services.visible_runs_sections.run_control_state import consume_visible_run_steers
    return consume_visible_run_steers(run)


def parallel(fn, n=6):
    ready = Barrier(n, timeout=10)
    def race(i):
        ready.wait()
        return fn(i)
    with ThreadPoolExecutor(max_workers=n) as pool:
        return list(pool.map(race, range(n)))


def test_same_retry_after_drain_stale_activity_and_end(run):
    from core.services.visible_runs_sections.run_control_state import _get_visible_run_control, _set_visible_run_control
    from core.services.visible_run_steers import append_real_user_steers
    from core.services.visible_followup_adapters import OllamaFollowupAdapter, OpenAICompatFollowupAdapter
    stale = dict(_get_visible_run_control(run))
    ack = {'ok': True, 'queued': True, 'run_id': run}
    assert parallel(lambda _: post(run, 'ask:one')) == [ack] * 6
    pre_drain = dict(_get_visible_run_control(run))
    _set_visible_run_control(run, {**stale, 'last_activity_at': 'now'})
    steers = [row for result in parallel(lambda _: consume(run)) for row in result]
    assert [s['content'] for s in steers] == ['Fortsæt']
    assert all(set(s) == {'content', 'at', 'consumed'} for s in steers)
    _set_visible_run_control(run, {**pre_drain, 'capability_id': 'example'})
    assert post(run, 'ask:one', ' Fortsæt ') == ack
    assert consume(run) == []
    exchanges = []
    append_real_user_steers(exchanges, steers)
    for adapter in (OllamaFollowupAdapter(), OpenAICompatFollowupAdapter(provider_id='local')):
        assert adapter._serialize_exchanges(exchanges) == [{'role': 'user', 'content': 'Fortsæt'}]
    _set_visible_run_control(run, {**stale, 'active': False})
    assert post(run, 'ask:one') == ack
    with pytest.raises(HTTPException) as exc:
        post(run, 'send:later')
    assert exc.value.status_code == 404


def test_key_conflicts_and_independent_messages(run):
    from apps.api.jarvis_api.routes.chat import chat_steer_run
    assert post(run, 'ask:one')['queued']
    with pytest.raises(HTTPException) as exc:
        post(run, 'ask:one', 'Luk')
    assert exc.value.status_code == 409
    assert post(run, 'ask:one', actor='b')['queued']
    assert post('run-b', 'ask:one')['queued']
    assert all(r['queued'] for r in parallel(lambda i: post(run, f'send:{i}')))
    assert [s['content'] for s in consume(run)] == ['Fortsæt'] * 8
    assert len(consume('run-b')) == 1
    with pytest.raises(HTTPException) as exc:
        post(run, 'ask:one', 'Luk')
    assert exc.value.status_code == 409
    for _ in range(2):
        assert chat_steer_run(run, {'content': 'Ældre klient'})['queued']
    assert len(consume(run)) == 2


def test_no_key_downgrade_or_body_owner_override(run):
    from apps.api.jarvis_api.routes.chat import chat_steer_run
    for key in ('', None, ' x', 'x\ny', 'x' * 257, 3, []):
        with pytest.raises(HTTPException) as exc:
            post(run, key)
        assert exc.value.status_code == 400
    with pytest.raises(HTTPException) as exc:
        chat_steer_run(run, {'idempotency_key': 'x', 'owner_user_id': 'a', 'content': 'Hej'})
    assert exc.value.status_code == 401
    assert consume(run) == []


def test_conflicting_decisions_race(run):
    def choose(i):
        content = 'Fortsæt' if i % 2 else 'Luk'
        try:
            assert post(run, 'ask:one', content)['queued']
            return content
        except HTTPException as error:
            assert error.status_code == 409
            return None

    winners = [value for value in parallel(choose) if value]
    assert len(winners) == 3
    assert len(set(winners)) == 1
    assert [s['content'] for s in consume(run)] == winners[:1]


def test_route_rechecks_access_before_ack_and_denies_missing_session(run, monkeypatch):
    from apps.api.jarvis_api.routes import chat
    from core.services.visible_runs_sections.run_control_state import _set_visible_run_control
    from core.identity.workspace_context import set_context, reset_context
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.include_router(chat.router)
    route = next(r.path for r in app.routes if getattr(r, 'endpoint', None) is chat.chat_steer_run)
    body = {'idempotency_key': 'ask:one', 'content': 'Fortsæt'}
    def deny(session):
        assert session == 's'
        raise HTTPException(403)

    token = set_context(workspace_name='local', role='owner', user_id='a')
    try:
        with TestClient(app) as client:
            def send(rid):
                return client.post(route.format(run_id=rid), json=body)
            assert send(run).json() == {'queued': True, 'run_id': run, 'ok': True}
            monkeypatch.setattr(chat, '_kraev_adgang', deny)
            assert send(run).status_code == 403
            assert send('run-b').status_code == 403
            assert consume('run-b') == []
            for sid in (None, '', '  '):
                _set_visible_run_control('no-session', {'session_id': sid, 'active': True})
                assert send('no-session').status_code == 404
                assert consume('no-session') == []
    finally:
        reset_context(token)


@pytest.mark.parametrize('terminal', [{'active': False}, {'cancelled': True}])
def test_old_heartbeat_cannot_reopen_turn_or_overwrite_a_new_registration(run, terminal):
    from core.services.visible_runs_sections.run_control_state import _set_visible_run_control
    initial = {'active': True, 'cancelled': False, 'session_id': 's', 'started_at': '2026-01-01'}
    _set_visible_run_control(run, initial)
    assert post(run, 'ask:one')['queued']
    _set_visible_run_control(run, {**initial, **terminal})
    _set_visible_run_control(run, {**initial, 'last_activity_at': 'late'})
    with pytest.raises(HTTPException) as exc:
        post(run, 'send:after')
    assert exc.value.status_code == 404
    assert post(run, 'ask:one')['queued']
    _set_visible_run_control(run, {**initial, 'started_at': '2026-01-02'})
    _set_visible_run_control(run, {**initial, **terminal})
    assert post(run, 'send:after')['queued']
    assert len(consume(run)) == 2


def test_new_session_cannot_inherit_queue_of_reused_run_id(run):
    from core.services.visible_runs_sections.run_control_state import _set_visible_run_control
    assert post(run, 'ask:one')['queued']
    _set_visible_run_control(run, {
        'run_id': run, 'active': True, 'session_id': 'other', 'started_at': '2026-02-01',
    })
    assert consume(run) == []
