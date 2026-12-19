"""Late ledger projections must never outlive their session authority."""
import hashlib

import pytest
from core.services.canonical_token_authority import active_generation

from core.services.flade_render_ack_state import RunScope, Ticket


@pytest.mark.parametrize('change', ['owner', 'recreated'])
def test_shadow_late_event_replay_cannot_write_after_authority_change(isolated_runtime, monkeypatch, change):
    from core.identity import user_db, users, workspace_context
    from core.runtime import db_core, db_session_ledger
    from core.runtime.jarvisx_auth import issue_token
    from core.services import chat_sessions, projection_chat_messages
    from core.services.flade_late_tickets import capture_generation, initialize, issue, finish
    from core.services.flade_late_followup import deliver

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    first = user_db.create_user(email='late-projection-a@example.test', name='A', password='synthetic-password')
    second = user_db.create_user(email='late-projection-b@example.test', name='B', password='synthetic-password')
    users.add_user(discord_id=first['user_id'], name='A', workspace=first['workspace'])
    context = workspace_context.set_context(workspace_name=first['workspace'], user_id=first['user_id'], role='member')
    try:
        sid = chat_sessions.create_chat_session(title='Synthetic')['id']
        assert db_session_ledger.advance_storage_mode(sid, to='shadow')
        surface = '```jarvis-ui\n{"type":"stats","items":[{"label":"Tal","value":"42"}]}\n```'
        chat_sessions.append_chat_message(session_id=sid, role='assistant', content=surface, run_id='run')
        scope = RunScope(first['user_id'], first['workspace'], sid, 'run')
        ticket = Ticket('surface', 1, 'synthetic-nonce')
        initialize()
        assert issue(scope, 'connection', ticket, hashlib.sha256(surface.encode()).hexdigest(), expected_generation=capture_generation(scope))
        assert finish(scope, 'connection', terminal=True)
        authorization = 'Bearer ' + issue_token(user_id=first['user_id'], role='member', canonical_generation=active_generation(first['user_id']))['token']
        assert deliver(authorization, scope, 'connection', ticket) == 'accepted'
        late = next(e for e in db_session_ledger.read_session_events(sid) if e['event_id'].startswith('message-render-'))
        with db_core.connect() as conn:
            conn.execute('DELETE FROM chat_messages WHERE message_id=?', (late['event_id'],))
            if change == 'owner':
                conn.execute('UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?', (second['user_id'], sid))
            else:
                row = conn.execute('SELECT title,created_at,updated_at,owner_user_id FROM chat_sessions WHERE session_id=?', (sid,)).fetchone()
                conn.execute('DELETE FROM chat_sessions WHERE session_id=?', (sid,))
                conn.execute('INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?,?,?,?,?)', (sid, *row))
        with pytest.raises(RuntimeError, match='late render projection unavailable'):
            projection_chat_messages.fold(projection_chat_messages.start(), late)
        with db_core.connect() as conn:
            assert conn.execute('SELECT COUNT(*) FROM chat_messages WHERE message_id=?', (late['event_id'],)).fetchone()[0] == 0
        from core.services import projection_runtime
        projection_chat_messages.register()
        projection_runtime._gem_checkpoint(sid, projection_chat_messages.PROJEKTION,
                                          projection_chat_messages.VERSION, late['seq'] - 1)
        with pytest.raises(RuntimeError, match='late render projection unavailable'):
            projection_runtime.project(sid, projection_chat_messages.PROJEKTION)
        assert projection_runtime.checkpoint(sid, projection_chat_messages.PROJEKTION)['as_of_seq'] == late['seq'] - 1
    finally:
        workspace_context.reset_context(context)
