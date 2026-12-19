"""Projected history must revalidate attachment references on every read."""
import json


def test_owned_attachment_history_revalidates_before_304(isolated_runtime, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes.chat import router
    from core.identity import user_db, users, workspace_context
    from core.runtime import db_core
    from core.runtime.jarvisx_auth import issue_token
    from core.services import attachment_service, chat_sessions, keyring_store

    monkeypatch.setenv('JARVISX_AUTH_REQUIRED', '1')
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'a' * 64)
    user = user_db.create_user(email='history-image@example.test', name='A', password='password123')
    uid = user['user_id']
    users.add_user(discord_id=uid, name='A', workspace=user['workspace'])
    other = user_db.create_user(email='history-image-other@example.test', name='B', password='password123')
    users.add_user(discord_id=other['user_id'], name='B', workspace=other['workspace'])
    monkeypatch.setattr(keyring_store, 'get_user_key', lambda owner: (owner.encode() + b'x' * 32)[:32])
    db_core.set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    db_core.set_runtime_state_value('tool_client_projection_pilot', True)
    db_core.set_runtime_state_value('attachment_scope_pilot', True)
    other_ctx = workspace_context.set_context(workspace_name=other['workspace'], user_id=other['user_id'], role='owner')
    try:
        foreign_sid = chat_sessions.create_chat_session()['id']
        attachment_service._db_store(attachment_id='att-foreign', session_id=foreign_sid, channel_type='test',
            filename='foreign.png', mime_type='image/png', size_bytes=4, local_path='/foreign', source_url='')
    finally:
        workspace_context.reset_context(other_ctx)
    ctx = workspace_context.set_context(workspace_name=user['workspace'], user_id=uid, role='owner')
    try:
        sid = chat_sessions.create_chat_session()['id']
        attachment_service._db_store(attachment_id='att-owned', session_id=sid, channel_type='test',
            filename='picture.png', mime_type='image/png', size_bytes=4, local_path='/not/exposed', source_url='')
        blocks = [{'type': 'image', 'attachment_id': 'att-owned', 'filename': 'SENTINEL_UNCLASSIFIED',
                   'mime_type': 'image/png', 'internal': 'SENTINEL_UNCLASSIFIED'},
                  {'type': 'image', 'attachment_id': 'att-foreign', 'filename': 'SENTINEL_FOREIGN'}]
        chat_sessions.append_chat_message(session_id=sid, role='user', content='Image', content_json=json.dumps(blocks))
    finally:
        workspace_context.reset_context(ctx)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    app.include_router(router)
    headers = {'Authorization': 'Bearer ' + issue_token(user_id=uid, role='owner')['token']}
    with TestClient(app) as client:
        first = client.get(f'/chat/sessions/{sid}', headers=headers)
        assert first.status_code == 200 and 'att-owned' in first.text
        assert 'SENTINEL_' not in first.text and 'att-foreign' not in first.text
        db_core.set_runtime_state_value('attachment_scope_pilot', False)
        disabled = client.get(f'/chat/sessions/{sid}', headers={**headers, 'If-None-Match': first.headers['etag']})
        assert disabled.status_code == 200 and 'att-owned' not in disabled.text
        assert disabled.json()['session']['messages'][0]['content_json'][0] == {'type': 'text', 'text': 'Image'}
        assert 'ikke tilgængelig' in disabled.text
        db_core.set_runtime_state_value('attachment_scope_pilot', True)
        with db_core.connect() as conn:
            conn.execute('DELETE FROM channel_attachments WHERE attachment_id=?', ('att-owned',))
        revoked = client.get(f'/chat/sessions/{sid}', headers={**headers, 'If-None-Match': first.headers['etag']})
        assert revoked.status_code == 200 and 'att-owned' not in revoked.text
        assert 'ikke tilgængelig' in revoked.text
