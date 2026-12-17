"""Read-only routine pilot must not trust a role, workspace or requester hint."""


def test_readonly_pilot_requires_verified_owner_and_exact_workspace(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime import db_core, db_routines
    from core.services import attachment_authorization, keyring_store
    from core.tools import routine_readonly_tool

    monkeypatch.setattr(keyring_store, 'get_user_key', lambda owner: (owner.encode() + b'x' * 32)[:32])
    owner = user_db.create_user(email='routine-owner@example.test', name='Owner', password='password123')
    other = user_db.create_user(email='routine-other@example.test', name='Other', password='password123')
    def create(uid, workspace, name):
        return db_routines.create_routine(owner_user_id=uid, access_scope='user_private', name=name,
            instruction=b'SECRET_INSTRUCTION', capability_scope='chat', trigger_kind='manual',
            trigger_config={}, permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={},
            failure_policy={}, workspace_name=workspace)
    create(owner['user_id'], owner['workspace'], 'Egen rutine')
    create(owner['user_id'], '', 'UNKNOWN_WORKSPACE')
    create(other['user_id'], other['workspace'], 'FOREIGN_ROUTINE')
    unowned = create(owner['user_id'], owner['workspace'], 'UNOWNED_ROUTINE')
    with db_core.connect() as conn:
        conn.execute("UPDATE routines SET owner_user_id='' WHERE routine_id=?", (unowned['routine_id'],))
    from core.tools.tool_scoping import set_tool_scope, reset_tool_scope
    scope_token = set_tool_scope('chat')
    token = set_context(workspace_name=owner['workspace'], user_id=owner['user_id'], role='owner')
    monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: owner['user_id'])
    db_core.set_runtime_state_value('routine_card_pilot', True)
    try:
        output = routine_readonly_tool.list_routines({})
        assert output['status'] == 'ok'
        assert output['items'] == [{'name': 'Egen rutine', 'status': 'active'}]
        assert 'SECRET_INSTRUCTION' not in repr(output)
        monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: other['user_id'])
        assert routine_readonly_tool.list_routines({})['status'] != 'ok'
        monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: '')
        assert routine_readonly_tool.list_routines({})['status'] != 'ok'
        monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: owner['user_id'])
        from core.runtime.db_users import soft_delete_user_row
        assert soft_delete_user_row(owner['user_id'], deleted_at='2026-01-01T00:00:00+00:00')
        assert routine_readonly_tool.list_routines({})['status'] != 'ok'
    finally:
        reset_context(token)
        reset_tool_scope(scope_token)


def test_pilot_tool_uses_chat_gate_and_default_off(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime import db_core
    from core.services import attachment_authorization
    from core.tools import simple_tools
    from core.tools.tool_scoping import set_tool_scope, reset_tool_scope

    user = user_db.create_user(email='gate-routines@example.test', name='Gate', password='password123')
    monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: user['user_id'])
    identity = set_context(workspace_name=user['workspace'], user_id=user['user_id'], role='owner')
    scope = set_tool_scope('chat')
    try:
        names = lambda: {d['function']['name'] for d in simple_tools.get_tool_definitions(scope='chat')}
        assert 'list_my_routines' not in names()
        assert 'list_my_routines' not in {d['function']['name'] for d in simple_tools.get_tool_definitions(role='owner', scope='cowork')}
        assert simple_tools.execute_tool('list_my_routines', {})['status'] != 'ok'
        db_core.set_runtime_state_value('routine_card_pilot', True)
        assert 'list_my_routines' in names()
        assert simple_tools.execute_tool('list_my_routines', {})['status'] == 'ok'
        db_core.set_runtime_state_value('routine_card_pilot', False)
        assert 'list_my_routines' not in names()
        assert simple_tools.execute_tool('list_my_routines', {})['status'] != 'ok'
    finally:
        reset_tool_scope(scope)
        reset_context(identity)


def test_routine_card_http_through_real_auth_and_chat_tool_gate(isolated_runtime, monkeypatch):
    import json
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes.flade_deferred_turn import router
    from core.identity import user_db
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime import db_core, db_routines
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions, keyring_store

    monkeypatch.setenv('JARVISX_AUTH_REQUIRED', '1')
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'a' * 64)
    db_core.set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    monkeypatch.setattr(keyring_store, 'get_user_key', lambda owner: (owner.encode() + b'x' * 32)[:32])
    owner = user_db.create_user(email='card-routine@example.test', name='Owner', password='password123', role='owner')
    other = user_db.create_user(email='card-foreign@example.test', name='Other', password='password123', role='owner')
    def create(uid, workspace, name):
        return db_routines.create_routine(owner_user_id=uid, access_scope='user_private', name=name,
            instruction=b'SECRET_INSTRUCTION', capability_scope='chat', trigger_kind='manual',
            trigger_config={}, permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={},
            failure_policy={}, workspace_name=workspace)
    create(owner['user_id'], owner['workspace'], 'Daglig plan')
    create(owner['user_id'], '', 'UNKNOWN_WORKSPACE')
    create(other['user_id'], other['workspace'], 'FOREIGN_ROUTINE')
    ctx = set_context(workspace_name=owner['workspace'], user_id=owner['user_id'], role='owner')
    try:
        sid = chat_sessions.create_chat_session()['id']
        text = '```jarvis-ui\n' + json.dumps({'type': 'tool', 'tool': 'list_my_routines', 'arguments': {}, 'label': 'Vis rutiner'}) + '\n```'
        mid = chat_sessions.append_chat_message(session_id=sid, role='assistant', content=text)['id']
    finally:
        reset_context(ctx)
    from core.services import flade_action_receipt as _receipts
    _receipts.migrate()
    db_core.set_runtime_state_value('flade_action_manifest_pilot', True)
    db_core.set_runtime_state_value('routine_card_pilot', True)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(router)
    headers = {'Authorization': 'Bearer ' + issue_token(user_id=owner['user_id'], role='owner')['token']}
    address = {'conversationId': sid, 'sourceMessageId': mid, 'widgetInstanceId': 'client', 'contentRevision': 0}
    with db_core.connect() as conn:
        before = [tuple(row) for row in conn.execute('SELECT routine_id, status, version FROM routines ORDER BY routine_id')]
    with TestClient(app) as client:
        manifest = client.post('/chat/flade/action-manifest', headers=headers, json=address)
        assert manifest.status_code == 200, manifest.text
        body = {'address': {**address, 'widgetInstanceId': manifest.json()['id']}, 'actionId': 'routine-intent',
                'tool': 'list_my_routines', 'arguments': {}}
        response = client.post('/chat/flade/deferred-turn', headers=headers, json=body)
        assert response.status_code == 200, response.text
        assert response.json()['status'] == 'delivered'
        assert 'Daglig plan' in response.json()['result']
        assert 'SECRET_INSTRUCTION' not in response.text
        assert 'UNKNOWN_WORKSPACE' not in response.text
        assert 'FOREIGN_ROUTINE' not in response.text
        other_headers = {'Authorization': 'Bearer ' + issue_token(user_id=other['user_id'], role='owner')['token']}
        assert client.post('/chat/flade/action-manifest', headers=other_headers, json=address).status_code != 200
        from core.runtime.db_users import soft_delete_user_row
        assert soft_delete_user_row(owner['user_id'], deleted_at='2026-01-01T00:00:00+00:00')
        body['actionId'] = 'deleted-user-intent'
        deleted = client.post('/chat/flade/deferred-turn', headers=headers, json=body)
        assert deleted.status_code != 200 or deleted.json().get('status') != 'delivered'
    with db_core.connect() as conn:
        after = [tuple(row) for row in conn.execute('SELECT routine_id, status, version FROM routines ORDER BY routine_id')]
    assert after == before


def test_routine_tool_has_registered_schema():
    from core.tools import tool_schema_contract
    tool_schema_contract._nulstil_for_tests()
    assert tool_schema_contract.kendt('list_my_routines')
    assert tool_schema_contract.schema_version('list_my_routines').startswith('sha256:')


def test_code_catalogue_requires_both_pilots_and_does_not_expand_member_scope(isolated_runtime):
    from core.runtime import db_core
    from core.tools import simple_tools
    def names(role):
        return {d['function']['name'] for d in simple_tools.get_tool_definitions(role=role, scope='code')}
    db_core.set_runtime_state_value('routine_card_pilot', False)
    db_core.set_runtime_state_value('tool_client_projection_pilot', False)
    owner_before, member_before = names('owner'), names('member')
    for routine, projection in [(False, False), (True, False), (False, True), (True, True)]:
        db_core.set_runtime_state_value('routine_card_pilot', routine)
        db_core.set_runtime_state_value('tool_client_projection_pilot', projection)
        assert ('list_my_routines' in names('owner')) is (routine and projection)
        assert names('member') == member_before
        assert names('owner') - owner_before <= {'list_my_routines'}
