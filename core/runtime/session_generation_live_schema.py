"""Experimental event-table fence. It is never installed automatically.

This covers only session_events. It must not be used to release the migration
stop: deletion, retention, projection and all other writers remain unfenced.
"""
from __future__ import annotations


def install_event_fence(conn):
    if not conn.in_transaction:
        raise ValueError('caller transaction required')
    expected = {'session_generation_event_insert', 'session_generation_event_update', 'session_generation_event_delete'}
    existing = {str(row[0]) for row in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
    if expected & existing:
        raise RuntimeError('reserved event fence exists')
    cols = {str(row[1]) for row in conn.execute('PRAGMA table_info(session_events)')}
    if not {'session_id', 'session_generation', 'session_owner', 'session_workspace'} <= cols:
        raise RuntimeError('session event scope unavailable')
    conn.execute('''CREATE TRIGGER session_generation_event_insert BEFORE INSERT ON session_events
                    WHEN jarvis_session_write_allowed('session_events','INSERT',NEW.session_id,
                            NEW.session_generation,NEW.session_owner,NEW.session_workspace) != 1
                         OR NOT EXISTS (
                             SELECT 1 FROM chat_sessions s JOIN users u ON u.user_id=s.owner_user_id
                             WHERE s.session_id=NEW.session_id AND s.id=NEW.session_generation
                               AND s.owner_user_id=NEW.session_owner AND u.workspace=NEW.session_workspace
                               AND u.deleted_at IS NULL)
                    BEGIN SELECT RAISE(ABORT, 'session event fenced'); END''')
    for operation in ('UPDATE', 'DELETE'):
        name = 'session_generation_event_' + operation.lower()
        conn.execute(f'''CREATE TRIGGER {name} BEFORE {operation} ON session_events
                         BEGIN SELECT RAISE(ABORT, 'session event fenced'); END''')
