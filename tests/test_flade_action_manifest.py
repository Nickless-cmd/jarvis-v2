from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException


def context():
    return SimpleNamespace(state=SimpleNamespace(jarvis_user_id='owner', jarvis_role='owner',
        jarvis_token_metadata={'status': 'verified', 'principal': 'owner'}))


@pytest.fixture
def setup_manifest(tmp_path, monkeypatch):
    from core.runtime import db_core
    from core.services import flade_action_manifest as manifest
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-manifest-test-key-' * 3)
    monkeypatch.setattr(db_core, 'DB_PATH', tmp_path / 'manifest.db')
    monkeypatch.setattr(manifest, 'enabled', lambda: True)
    monkeypatch.setattr(manifest, '_revalidate_authority', lambda *_: None)
    from core.runtime import db
    from core.services import routine_migration
    monkeypatch.setattr(db, 'get_user_row', lambda uid: {'user_id': uid})
    monkeypatch.setattr(routine_migration, 'resolve_canonical_identity', lambda uid: uid)
    with db_core.connect() as conn:
        conn.execute('CREATE TABLE chat_sessions (session_id TEXT PRIMARY KEY, owner_user_id TEXT)')
        conn.execute('CREATE TABLE chat_messages (message_id TEXT PRIMARY KEY, session_id TEXT, role TEXT, content TEXT, user_id TEXT, workspace_name TEXT)')
        conn.execute('INSERT INTO chat_sessions VALUES (?, ?)', ('c1', 'owner'))
        content = '```jarvis-ui\n' + json.dumps({'type': 'tool', 'tool': 'list_side_tasks', 'arguments': {}, 'label': 'Vis sideopgaver'}) + '\n```'
        conn.execute('INSERT INTO chat_messages (message_id, session_id, role, content, user_id, workspace_name) VALUES (?, ?, ?, ?, ?, ?)', ('m1', 'c1', 'assistant', content, 'owner', 'workspace'))
    from core.services import flade_action_receipt as _receipts
    _receipts.migrate()
    return manifest


def test_manifest_is_server_derived_repeatable_and_bound_to_current_content(setup_manifest):
    from core.runtime import db_core
    manifest = setup_manifest
    first = manifest.resolve(context(), 'workspace', 'c1', 'm1')
    assert first['tool'] == 'list_side_tasks'
    assert first['arguments'] == {}
    assert manifest.resolve(context(), 'workspace', 'c1', 'm1') == first
    with db_core.connect() as conn:
        conn.execute("UPDATE chat_messages SET content = content || ' ' WHERE message_id='m1'")
    assert manifest.resolve(context(), 'workspace', 'c1', 'm1')['id'] != first['id']


def test_manifest_denies_unregistered_and_unowned_content(setup_manifest):
    from core.runtime import db_core
    manifest = setup_manifest
    with db_core.connect() as conn:
        conn.execute("UPDATE chat_messages SET content = ? WHERE message_id='m1'", ('```jarvis-ui\n{"type":"tool","tool":"bash","arguments":{},"label":"x"}\n```',))
    with pytest.raises(HTTPException):
        manifest.resolve(context(), 'workspace', 'c1', 'm1')
    state = context()
    state.state.jarvis_role = 'member'
    with pytest.raises(HTTPException):
        manifest.resolve(state, 'workspace', 'c1', 'm1')


def test_legacy_or_forged_action_cannot_dispatch(setup_manifest, monkeypatch):
    import asyncio
    from apps.api.jarvis_api.routes import flade_deferred_turn as route
    monkeypatch.setattr(route, '_current_user_id', lambda: 'owner')
    monkeypatch.setattr(route, '_current_workspace', lambda: 'workspace')
    monkeypatch.setattr(route, '_kraev_adgang', lambda _: None)
    monkeypatch.setattr(route, '_execute_chat_tool', lambda *_: pytest.fail('dispatched forged action'))
    body = route.DeferredToolTurnBody(actionId='forged', address={
        'conversationId': 'c1', 'sourceMessageId': 'm1', 'widgetInstanceId': 'untrusted',
        'contentRevision': 0}, tool='bash', arguments={})
    with pytest.raises(HTTPException):
        asyncio.run(route.flade_deferred_tool_turn(body, context()))


def test_pilot_projection_only_exposes_title_and_registered_status():
    from core.services.flade_action_manifest import project
    text = project({'status': 'ok', 'side_tasks': [
        {'owner_user_id': 'owner', 'title': 'Kontrollér projektet', 'status': 'running', 'prompt': 'private-prompt',
         'evidence': 'private-evidence', 'id': 'private-id'},
    ]}, principal='owner')
    assert 'Kontrollér projektet' in text
    assert 'running' in text
    assert 'private-' not in text



def test_projection_requires_exact_owner_and_never_uses_unowned_or_foreign_rows():
    from core.services.flade_action_manifest import project
    rows = {'status': 'ok', 'side_tasks': [
        {'owner_user_id': 'owner', 'title': 'Min opgave', 'status': 'running', 'evidence': 'SECRET'},
        {'owner_user_id': 'other', 'title': 'OTHER_SECRET', 'status': 'running'},
        {'title': 'UNOWNED_SECRET', 'status': 'pending'},
    ]}
    text = project(rows, principal='owner')
    assert 'Min opgave' in text
    assert 'SECRET' not in text
    assert 'Min opgave' not in project(rows, principal='other')
    assert 'Min opgave' not in project(rows, principal='')

def test_pilot_http_roundtrip_real_auth_session_gate_and_tool(isolated_runtime, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes.flade_deferred_turn import router
    from core.identity import user_db
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime import db_core
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions, side_tasks

    monkeypatch.setenv('JARVISX_AUTH_REQUIRED', '1')
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'a' * 64)
    user = user_db.create_user(email='pilot@example.test', name='Pilot', password='password123', role='owner')
    uid, workspace = user['user_id'], user['workspace']
    db_core.set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    token = set_context(workspace_name=workspace, user_id=uid, role='owner')
    try:
        sid = str(chat_sessions.create_chat_session(title='Pilot')['id'])
        content = '```jarvis-ui\n' + json.dumps({'type': 'tool', 'tool': 'list_side_tasks', 'arguments': {}, 'label': 'Vis sideopgaver'}) + '\n```'
        mid = str(chat_sessions.append_chat_message(session_id=sid, role='assistant', content=content)['id'])
        side_tasks.flag(title='Kontrollér projektet', prompt='private-prompt', evidence='private-evidence', owner_user_id=uid)
        side_tasks.flag(title='FOREIGN_SECRET', prompt='private-prompt', owner_user_id='other')
    finally:
        reset_context(token)
    from core.services import flade_action_receipt as _receipts
    _receipts.migrate()
    db_core.set_runtime_state_value('flade_action_manifest_pilot', True)
    calls = []
    original_list_open = side_tasks.list_open
    def recorded_list_open():
        calls.append(1)
        return [*original_list_open(), {'title': 'UNOWNED_SECRET', 'status': 'pending'}]
    monkeypatch.setattr(side_tasks, 'list_open', recorded_list_open)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(router)
    headers = {'Authorization': 'Bearer ' + issue_token(user_id=uid, role='owner')['token']}
    address = {'conversationId': sid, 'sourceMessageId': mid, 'widgetInstanceId': 'react-id', 'contentRevision': 0}
    with TestClient(app) as client:
        for owner_stamp, workspace_stamp in [('other', workspace), (uid, 'foreign-workspace'), ('', workspace), (uid, '')]:
            with db_core.connect() as conn:
                conn.execute('UPDATE chat_messages SET user_id=?,workspace_name=?,content=? WHERE message_id=?', (owner_stamp, workspace_stamp, content, mid))
            assert client.post('/chat/flade/action-manifest', headers=headers, json=address).status_code == 403
        with db_core.connect() as conn:
            conn.execute('UPDATE chat_messages SET user_id=?,workspace_name=? WHERE message_id=?', (uid, workspace, mid))
        from core.services import chat_crypto
        from core.identity.user_db import _REVOKED_KEY
        from core.runtime.jarvisx_auth import verify_token
        original_decrypt = chat_crypto.dekrypter_sessionsraekker
        def revoke_during_decrypt(*args, **kwargs):
            result = original_decrypt(*args, **kwargs)
            db_core.set_runtime_state_value(_REVOKED_KEY, [verify_token(headers['Authorization'])['jti']])
            return result
        with monkeypatch.context() as revoked:
            revoked.setattr(chat_crypto, 'dekrypter_sessionsraekker', revoke_during_decrypt)
            assert client.post('/chat/flade/action-manifest', headers=headers, json=address).status_code == 403
        db_core.set_runtime_state_value(_REVOKED_KEY, [])
        def change_during_decrypt(*args, **kwargs):
            result = original_decrypt(*args, **kwargs)
            with db_core.connect() as conn:
                conn.execute('UPDATE chat_messages SET workspace_name=? WHERE message_id=?', ('foreign-workspace', mid))
            return result
        with monkeypatch.context() as changed:
            changed.setattr(chat_crypto, 'dekrypter_sessionsraekker', change_during_decrypt)
            assert client.post('/chat/flade/action-manifest', headers=headers, json=address).status_code == 403
        with db_core.connect() as conn:
            conn.execute('UPDATE chat_messages SET workspace_name=? WHERE message_id=?', (workspace, mid))
        response = client.post('/chat/flade/action-manifest', headers=headers, json=address)
        assert response.status_code == 200, response.text
        manifest = response.json()
        body = {'address': {**address, 'widgetInstanceId': manifest['id']}, 'actionId': manifest['id'],
                'tool': 'list_side_tasks', 'arguments': {}}
        result = client.post('/chat/flade/deferred-turn', headers=headers, json=body)
        assert result.status_code == 200, result.text
        assert result.json()['status'] == 'delivered'
        assert 'Kontrollér projektet' in result.json()['result']
        assert 'private-' not in result.text
        assert 'FOREIGN_SECRET' not in result.text
        assert 'UNOWNED_SECRET' not in result.text
        assert client.post('/chat/flade/deferred-turn', headers=headers, json=body).json()['status'] == 'recorded'
    assert calls == [1]


def test_pilot_rechecks_revocation_after_claim_before_dispatch(setup_manifest, monkeypatch):
    import asyncio
    from apps.api.jarvis_api.routes import flade_deferred_turn as route
    from core.services import flade_action_receipt
    manifest = setup_manifest
    monkeypatch.setattr(route, '_current_user_id', lambda: 'owner')
    monkeypatch.setattr(route, '_current_workspace', lambda: 'workspace')
    monkeypatch.setattr(route, '_kraev_adgang', lambda _: None)
    identity = manifest.resolve(context(), 'workspace', 'c1', 'm1')['id']
    body = route.DeferredToolTurnBody(actionId=identity, address={
        'conversationId': 'c1', 'sourceMessageId': 'm1', 'widgetInstanceId': identity,
        'contentRevision': 0}, tool='list_side_tasks', arguments={})
    original = flade_action_receipt.claim_effect
    def claim_then_revoke(*args):
        result = original(*args)
        monkeypatch.setattr(manifest, 'enabled', lambda: False)
        return result
    monkeypatch.setattr(flade_action_receipt, 'claim_effect', claim_then_revoke)
    monkeypatch.setattr(route, '_execute_chat_tool', lambda *_: pytest.fail('dispatched after revocation'))
    outcome = asyncio.run(route.flade_deferred_tool_turn(body, context()))
    assert outcome['status'] != 'delivered'


def test_flag_off_and_foreign_session_cannot_produce_manifest(setup_manifest, monkeypatch):
    manifest = setup_manifest
    monkeypatch.setattr(manifest, 'enabled', lambda: False)
    with pytest.raises(HTTPException):
        manifest.resolve(context(), 'workspace', 'c1', 'm1')
    monkeypatch.setattr(manifest, 'enabled', lambda: True)
    foreign = context()
    foreign.state.jarvis_user_id = 'other'
    foreign.state.jarvis_token_metadata['principal'] = 'other'
    with pytest.raises(HTTPException):
        manifest.resolve(foreign, 'workspace', 'c1', 'm1')


def test_changed_message_invalidates_prior_manifest_before_dispatch(setup_manifest, monkeypatch):
    import asyncio
    from apps.api.jarvis_api.routes import flade_deferred_turn as route
    from core.runtime import db_core
    manifest = setup_manifest
    monkeypatch.setattr(route, '_current_user_id', lambda: 'owner')
    monkeypatch.setattr(route, '_current_workspace', lambda: 'workspace')
    monkeypatch.setattr(route, '_kraev_adgang', lambda _: None)
    old = manifest.resolve(context(), 'workspace', 'c1', 'm1')['id']
    with db_core.connect() as conn:
        conn.execute("UPDATE chat_messages SET content = content || ' ' WHERE message_id='m1'")
    body = route.DeferredToolTurnBody(actionId=old, address={
        'conversationId': 'c1', 'sourceMessageId': 'm1', 'widgetInstanceId': old,
        'contentRevision': 0}, tool='list_side_tasks', arguments={})
    monkeypatch.setattr(route, '_execute_chat_tool', lambda *_: pytest.fail('dispatched stale action'))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(route.flade_deferred_tool_turn(body, context()))
    assert exc.value.status_code == 409


def test_new_completed_intent_can_refresh_same_verified_surface(setup_manifest, monkeypatch):
    import asyncio
    from apps.api.jarvis_api.routes import flade_deferred_turn as route
    manifest = setup_manifest
    monkeypatch.setattr(route, '_current_user_id', lambda: 'owner')
    monkeypatch.setattr(route, '_current_workspace', lambda: 'workspace')
    monkeypatch.setattr(route, '_kraev_adgang', lambda _: None)
    monkeypatch.setattr(route, '_revalidate_token', lambda *_: None)
    surface_id = manifest.resolve(context(), 'workspace', 'c1', 'm1')['id']
    calls = []
    monkeypatch.setattr(route, '_execute_chat_tool', lambda *_: (calls.append(1) or {'status': 'ok', 'side_tasks': []}, {'list_side_tasks'}))
    def body(key, revision=0):
        return route.DeferredToolTurnBody(actionId=key, address={
            'conversationId': 'c1', 'sourceMessageId': 'm1', 'widgetInstanceId': surface_id,
            'contentRevision': revision}, tool='list_side_tasks', arguments={})
    first = asyncio.run(route.flade_deferred_tool_turn(body('intent-one'), context()))
    assert (first['status'], first['address']['contentRevision']) == ('delivered', 1)
    assert asyncio.run(route.flade_deferred_tool_turn(body('intent-one'), context()))['status'] == 'recorded'
    # Et nyt transport-id alene er ikke en ny hensigt; den viste revision er.
    assert asyncio.run(route.flade_deferred_tool_turn(body('intent-two'), context()))['code'] == 'stale_revision'
    assert asyncio.run(route.flade_deferred_tool_turn(body('intent-two', 1), context()))['status'] == 'delivered'
    assert calls == [1, 1]


def test_receipt_is_retained_with_session_deletion_to_prevent_replay(setup_manifest):
    from core.runtime import db_core
    from core.services import flade_action_receipt
    flade_action_receipt.claim('owner', 'workspace', 'c1', 'intent', {'tool': 'read'})
    with db_core.connect() as conn:
        assert conn.execute('SELECT count(*) FROM flade_action_receipts').fetchone()[0] == 1
        conn.execute("DELETE FROM chat_sessions WHERE session_id='c1'")
        assert conn.execute('SELECT count(*) FROM flade_action_receipts').fetchone()[0] == 1


def test_pilot_flag_rechecks_db_without_stale_runtime_cache(isolated_runtime):
    from core.runtime import db_core
    from core.services import flade_action_manifest
    from core.services import flade_action_receipt as _receipts
    _receipts.migrate()
    db_core.set_runtime_state_value('flade_action_manifest_pilot', True)
    assert flade_action_manifest.enabled() is True
    with db_core.connect() as conn:
        conn.execute("UPDATE runtime_state_kv SET value_json='false' WHERE key='flade_action_manifest_pilot'")
    assert flade_action_manifest.enabled() is False


def test_pilot_rechecks_revoked_token_before_dispatch(setup_manifest, monkeypatch):
    import asyncio
    from apps.api.jarvis_api.routes import flade_deferred_turn as route
    from core.services import flade_action_receipt
    from core.runtime import jarvisx_auth
    manifest = setup_manifest
    monkeypatch.setattr(route, '_current_user_id', lambda: 'owner')
    monkeypatch.setattr(route, '_current_workspace', lambda: 'workspace')
    monkeypatch.setattr(route, '_kraev_adgang', lambda _: None)
    identity = manifest.resolve(context(), 'workspace', 'c1', 'm1')['id']
    body = route.DeferredToolTurnBody(actionId='intent-revoked', address={
        'conversationId': 'c1', 'sourceMessageId': 'm1', 'widgetInstanceId': identity,
        'contentRevision': 0}, tool='list_side_tasks', arguments={})
    req = context()
    req.headers = {'authorization': 'Bearer example'}
    monkeypatch.setattr(jarvisx_auth, 'verify_token', lambda _token: (_ for _ in ()).throw(ValueError('revoked')))
    monkeypatch.setattr(route, '_execute_chat_tool', lambda *_: pytest.fail('revoked token dispatched'))
    result = asyncio.run(route.flade_deferred_tool_turn(body, req))
    assert result['status'] != 'delivered'


def test_pilot_does_not_invent_or_reset_content_revision(setup_manifest, monkeypatch):
    import asyncio
    from apps.api.jarvis_api.routes import flade_deferred_turn as route
    manifest = setup_manifest
    monkeypatch.setattr(route, '_current_user_id', lambda: 'owner')
    monkeypatch.setattr(route, '_current_workspace', lambda: 'workspace')
    monkeypatch.setattr(route, '_kraev_adgang', lambda _: None)
    monkeypatch.setattr(route, '_revalidate_token', lambda *_: None, raising=False)
    monkeypatch.setattr(route, '_execute_chat_tool', lambda *_: ({'status': 'ok', 'side_tasks': []}, {'list_side_tasks'}))
    identity = manifest.resolve(context(), 'workspace', 'c1', 'm1')['id']
    body = route.DeferredToolTurnBody(actionId='intent-revision', address={
        'conversationId': 'c1', 'sourceMessageId': 'm1', 'widgetInstanceId': identity,
        'contentRevision': 7}, tool='list_side_tasks', arguments={})
    monkeypatch.setattr(route, '_execute_chat_tool', lambda *_: pytest.fail('dispatched invented revision'))
    result = asyncio.run(route.flade_deferred_tool_turn(body, context()))
    assert (result['code'], result['address']['contentRevision']) == ('stale_revision', 0)


def test_pilot_revalidation_bypasses_cached_token_revocation(isolated_runtime, monkeypatch):
    from apps.api.jarvis_api.routes import flade_deferred_turn as route
    from core.runtime import db_core, jarvisx_auth
    from core.identity import user_db
    req = context()
    req.headers = {'authorization': 'Bearer example'}
    monkeypatch.setattr(jarvisx_auth, 'verify_token', lambda _: {'sub': 'owner', 'jti': 'j1'})
    db_core.set_runtime_state_value(user_db._REVOKED_KEY, [])
    with db_core.connect() as conn:
        conn.execute('UPDATE runtime_state_kv SET value_json=? WHERE key=?', ('["j1"]', user_db._REVOKED_KEY))
    with pytest.raises(HTTPException):
        route._revalidate_token(req, 'owner')


def test_invalid_flag_state_does_not_activate_legacy_dispatch(isolated_runtime, monkeypatch):
    import asyncio
    from core.runtime import db_core
    from apps.api.jarvis_api.routes import flade_deferred_turn as route
    from core.services import flade_action_receipt as _receipts
    _receipts.migrate()
    db_core.set_runtime_state_value('flade_action_manifest_pilot', 'invalid')
    monkeypatch.setattr(route, '_execute_chat_tool', lambda *_: pytest.fail('invalid flag downgraded'))
    body = route.DeferredToolTurnBody(address={'conversationId': 'c', 'sourceMessageId': 'm',
                                              'widgetInstanceId': 'w'}, tool='weather')
    with pytest.raises(HTTPException) as exc:
        asyncio.run(route.flade_deferred_tool_turn(body, context()))
    assert exc.value.status_code == 503


def test_pilot_scopes_side_task_result_before_model_via_real_tool_gate(isolated_runtime, monkeypatch):
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime import db_core
    from core.services import attachment_authorization, side_tasks
    from core.tools.simple_tools import execute_tool
    from core.tools.tool_scoping import set_tool_scope, reset_tool_scope

    monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: 'owner')
    monkeypatch.setattr(side_tasks, 'list_open', lambda: [
        {'owner_user_id': 'owner', 'title': 'Egen', 'status': 'pending'},
        {'owner_user_id': 'other', 'title': 'FOREIGN_SENTINEL', 'status': 'pending'},
        {'title': 'UNOWNED_SENTINEL', 'status': 'pending'},
    ])
    ctx = set_context(user_id='owner', workspace_name='workspace', role='owner')
    scope = set_tool_scope('chat')
    try:
        from core.services import flade_action_receipt as _receipts
        _receipts.migrate()
        db_core.set_runtime_state_value('flade_action_manifest_pilot', True)
        result = execute_tool('list_side_tasks', {})
        assert result['status'] == 'ok'
        assert 'Egen' in str(result)
        assert 'FOREIGN_SENTINEL' not in str(result)
        assert 'UNOWNED_SENTINEL' not in str(result)
        monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: '')
        assert execute_tool('list_side_tasks', {})['status'] != 'ok'
        from core.services import flade_action_receipt as _receipts
        _receipts.migrate()
        db_core.set_runtime_state_value('flade_action_manifest_pilot', False)
        assert 'FOREIGN_SENTINEL' in str(execute_tool('list_side_tasks', {}))
    finally:
        reset_tool_scope(scope)
        reset_context(ctx)


@pytest.mark.parametrize('scope_name', ['chat', 'code'])
@pytest.mark.parametrize('action_enabled', [False, True])
@pytest.mark.parametrize('routine_enabled', [False, True])
@pytest.mark.parametrize('projection_enabled', [False, True])
def test_action_and_routine_flag_matrix_keeps_side_task_gate_consistent(isolated_runtime, monkeypatch, action_enabled, routine_enabled, projection_enabled, scope_name):
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime import db_core
    from core.services import attachment_authorization, side_tasks
    from core.tools.simple_tools import execute_tool
    from core.tools.tool_scoping import set_tool_scope, reset_tool_scope

    monkeypatch.setattr(attachment_authorization, 'current_verified_principal', lambda: 'owner')
    monkeypatch.setattr(side_tasks, 'list_open', lambda: [
        {'owner_user_id': 'owner', 'title': 'Egen', 'status': 'pending'},
        {'owner_user_id': 'other', 'title': 'FOREIGN_SENTINEL', 'status': 'pending'},
    ])
    from core.services import flade_action_receipt as _receipts
    _receipts.migrate()
    db_core.set_runtime_state_value('flade_action_manifest_pilot', action_enabled)
    db_core.set_runtime_state_value('routine_card_pilot', routine_enabled)
    db_core.set_runtime_state_value('tool_client_projection_pilot', projection_enabled)
    ctx = set_context(user_id='owner', workspace_name='workspace', role='owner')
    scope = set_tool_scope(scope_name)
    try:
        result = execute_tool('list_side_tasks', {})
        assert ('FOREIGN_SENTINEL' not in str(result)) is (projection_enabled or (scope_name == 'chat' and action_enabled))
    finally:
        reset_tool_scope(scope)
        reset_context(ctx)
