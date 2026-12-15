"""Unclassified approvals must not disclose or execute under projection."""


def test_pending_approvals_fail_closed_until_decision_contract_exists(isolated_runtime, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes import chat
    from core.identity import user_db, users, workspace_context
    from core.runtime import db_core
    from core.runtime.jarvisx_auth import issue_token
    from core.services import approval_runtime, chat_sessions
    monkeypatch.setenv('JARVISX_AUTH_REQUIRED', '1')
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'a' * 64)
    user = user_db.create_user(email='approval-proj@example.test', name='A', password='password123')
    uid = user['user_id']
    users.add_user(discord_id=uid, name='A', workspace=user['workspace'])
    other = user_db.create_user(email='approval-proj-other@example.test', name='B', password='password123')
    users.add_user(discord_id=other['user_id'], name='B', workspace=other['workspace'])
    context = workspace_context.set_context(workspace_name=user['workspace'], user_id=uid, role='owner')
    try:
        sid = chat_sessions.create_chat_session()['id']
    finally:
        workspace_context.reset_context(context)
    pending = {'approval_id': 'approval-123', 'tool_name': 'bash', 'arguments': {'secret': 'APPROVAL_INTERNAL_SENTINEL'},
               'session_id': sid, 'owner_user_id': uid, 'run_id': 'run', 'created_at': ''}
    monkeypatch.setattr(approval_runtime, 'pending_for_owner', lambda *_: pending)
    monkeypatch.setattr(approval_runtime, 'pending_for_session', lambda *_: pending)
    calls = []
    monkeypatch.setattr(chat, 'resolve_pending_approval', lambda *args, **kwargs: calls.append(args) or {'ok': True})
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(chat.router)
    headers = {'Authorization': 'Bearer ' + issue_token(user_id=uid, role='owner')['token']}
    db_core.set_runtime_state_value('tool_client_projection_pilot', True)
    with TestClient(app) as client:
        for path in ('/chat/approvals/pending', f'/chat/sessions/{sid}/pending-approval'):
            response = client.get(path, headers=headers)
            assert response.status_code == 200 and 'APPROVAL_INTERNAL_SENTINEL' not in response.text
            assert response.json()['approval_unavailable'] is True
        for decision in ('approve', 'deny'):
            response = client.post(f'/chat/approvals/approval-123/{decision}', headers=headers)
            assert response.status_code == 503
        assert not calls
        foreign_headers = {'Authorization': 'Bearer ' + issue_token(user_id=other['user_id'], role='owner')['token']}
        foreign = client.get(f'/chat/sessions/{sid}/pending-approval', headers=foreign_headers)
        assert foreign.status_code == 403 and 'APPROVAL_INTERNAL_SENTINEL' not in foreign.text
        db_core.set_runtime_state_value('tool_client_projection_pilot', False)
        legacy = client.get('/chat/approvals/pending', headers=headers)
        assert legacy.status_code == 200 and 'APPROVAL_INTERNAL_SENTINEL' in legacy.text
        assert client.post('/chat/approvals/approval-123/approve', headers=headers).status_code == 200
        assert len(calls) == 1


def test_shared_legacy_resolver_cannot_dispatch_when_projection_enabled(isolated_runtime, monkeypatch):
    from core.runtime import db_core
    from core.services import visible_runs_approvals as approvals
    touched = []
    monkeypatch.setattr(approvals._vr, 'fjern_godkendelse', lambda aid: touched.append(aid) or None)
    db_core.set_runtime_state_value('tool_client_projection_pilot', True)
    result = approvals.resolve_pending_approval('unclassified', approved=True, answered_by='owner')
    assert result['status'] == 'error' and not touched
