"""A stale handle must not append to a recreated session generation."""
import pytest
import json
import subprocess
import sys
import threading
import os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor


def test_old_handle_cannot_append_after_delete_and_recreate(isolated_runtime):
    from core.runtime.db import connect
    from core.runtime.session_handle import open_for_write
    from core.runtime.db_session_ledger import LeaseLost
    sid = 'synthetic-generation-race'
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at) VALUES (?, 'old', 'old', 'old')", (sid,))
    handle = open_for_write(sid, owner='old-worker', ttl_s=30)
    assert handle.writable
    try:
        with connect() as conn:
            original_generation = conn.execute('SELECT id FROM chat_sessions WHERE session_id=?', (sid,)).fetchone()[0]
            assert handle.session_generation == original_generation
            conn.execute('DELETE FROM chat_sessions WHERE session_id=?', (sid,))
            conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at) VALUES (?, 'new', 'new', 'new')", (sid,))
        assert handle.session_generation == original_generation
        handle.append({'event_id': 'old-event', 'kind': 'message', 'payload': {'role': 'assistant', 'content': 'old facts'}})
        with pytest.raises(LeaseLost):
            handle.flush()
        with connect() as conn:
            assert conn.execute('SELECT COUNT(*) FROM session_events WHERE session_id=?', (sid,)).fetchone()[0] == 0
    finally:
        handle._pending.clear()
        handle.close()


def test_recreate_after_precheck_is_rejected_inside_append_transaction(isolated_runtime, monkeypatch):
    from core.runtime.db import connect
    from core.runtime import db_session_ledger as ledger
    from core.runtime.session_handle import open_for_write
    sid = 'synthetic-generation-between-checks'
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at) VALUES (?, 'old', 'old', 'old')", (sid,))
    handle = open_for_write(sid, owner='old-worker', ttl_s=30)
    prepare = ledger.prepare_event_keys

    def replace_after_precheck(session_id, events):
        prepared = prepare(session_id, events)
        with connect() as conn:
            conn.execute('DELETE FROM chat_sessions WHERE session_id=?', (sid,))
            conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at) VALUES (?, 'new', 'new', 'new')", (sid,))
        return prepared

    monkeypatch.setattr(ledger, 'prepare_event_keys', replace_after_precheck)
    try:
        handle.append({'event_id': 'old-event', 'kind': 'message', 'payload': {'role': 'assistant', 'content': 'old facts'}})
        with pytest.raises(ledger.LeaseLost, match='session generation changed'):
            handle.flush()
        with connect() as conn:
            assert conn.execute('SELECT COUNT(*) FROM session_events WHERE session_id=?', (sid,)).fetchone()[0] == 0
    finally:
        handle._pending.clear()
        handle.close()


def test_handle_opened_without_a_session_cannot_write_into_a_later_session(isolated_runtime):
    from core.runtime.db import connect
    from core.runtime.session_handle import open_for_write
    from core.runtime.db_session_ledger import LeaseLost
    sid = 'synthetic-created-after-open'
    handle = open_for_write(sid, owner='old-worker', ttl_s=30)
    try:
        with connect() as conn:
            conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at) VALUES (?, 'new', 'new', 'new')", (sid,))
        handle.append({'event_id': 'old-event', 'kind': 'message', 'payload': {'role': 'assistant', 'content': 'old facts'}})
        with pytest.raises(LeaseLost, match='session generation changed'):
            handle.flush()
    finally:
        handle._pending.clear()
        handle.close()


def test_other_process_recreates_session_while_handle_waits_for_sqlite_lock(isolated_runtime, monkeypatch):
    from core.runtime import db_core, db_session_ledger
    from core.runtime.db import connect
    from core.runtime.session_handle import open_for_write
    from core.runtime.db_session_ledger import LeaseLost
    sid = 'synthetic-cross-process-generation'
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at) VALUES (?, 'old', 'old', 'old')", (sid,))
    handle = open_for_write(sid, owner='old-worker', ttl_s=30)
    ready = threading.Event()
    prepare = db_session_ledger.prepare_event_keys
    def signal_prepared(*args, **kwargs):
        result = prepare(*args, **kwargs)
        ready.set()
        return result
    monkeypatch.setattr(db_session_ledger, 'prepare_event_keys', signal_prepared)
    script = '''import sqlite3,sys
conn=sqlite3.connect(sys.argv[1], timeout=5, isolation_level=None)
conn.execute('BEGIN IMMEDIATE')
print('locked', flush=True)
sys.stdin.readline()
conn.execute('DELETE FROM chat_sessions WHERE session_id=?', (sys.argv[2],))
conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at) VALUES (?, 'new', 'new', 'new')", (sys.argv[2],))
conn.execute('COMMIT')
'''
    proc = subprocess.Popen([sys.executable, '-c', script, str(db_core.DB_PATH), sid],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        assert proc.stdout.readline().strip() == 'locked'
        handle.append({'event_id': 'old-event', 'kind': 'message', 'payload': {'role': 'assistant', 'content': 'old facts'}})
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(handle.flush)
            assert ready.wait(timeout=5)
            assert not future.done()
            proc.stdin.write('continue\n')
            proc.stdin.flush()
            assert proc.wait(timeout=5) == 0
            with pytest.raises(LeaseLost, match='session generation changed'):
                future.result(timeout=5)
        with connect() as conn:
            assert conn.execute('SELECT COUNT(*) FROM session_events WHERE session_id=?', (sid,)).fetchone()[0] == 0
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        handle._pending.clear()
        handle.close()


def test_handle_event_records_its_origin_while_legacy_event_remains_unknown(isolated_runtime):
    from core.runtime.db import connect
    from core.runtime.session_handle import open_for_write
    from core.runtime import db_session_ledger as ledger
    sid = 'synthetic-origin-generation'
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at) VALUES (?, 'x', 'x', 'x')", (sid,))
    with open_for_write(sid, owner='new-worker') as handle:
        generation = handle.session_generation
        handle.append({'event_id': 'new-event', 'kind': 'synthetic', 'payload': {}})
    token = ledger.acquire_write_lease(sid, owner='legacy-worker')
    ledger.append_session_events(sid, owner='legacy-worker', token=token,
                                 events=[{'event_id': 'legacy-event', 'kind': 'synthetic', 'payload': {}}])
    with connect() as conn:
        rows = conn.execute('SELECT event_id, session_generation FROM session_events WHERE session_id=? ORDER BY seq', (sid,)).fetchall()
    assert [tuple(row) for row in rows] == [('new-event', generation), ('legacy-event', None)]
    events = ledger.read_session_events(sid)
    assert [event['session_generation'] for event in events] == [generation, None]


def test_stale_known_generation_cannot_project_into_recreated_session(isolated_runtime):
    from core.runtime.db import connect
    from core.runtime.session_handle import open_for_write
    from core.runtime.db_session_ledger import read_session_events
    from core.services import projection_chat_messages
    sid = 'synthetic-projector-generation'
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at) VALUES (?, 'old', 'old', 'old')", (sid,))
    with open_for_write(sid, owner='old-worker') as handle:
        handle.append({'event_id': 'old-event', 'kind': 'message', 'payload': {'role': 'assistant', 'content': 'old facts'}})
    event = read_session_events(sid)[0]
    with connect() as conn:
        conn.execute('DELETE FROM chat_sessions WHERE session_id=?', (sid,))
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at) VALUES (?, 'new', 'new', 'new')", (sid,))
    with pytest.raises(RuntimeError, match='session generation changed'):
        projection_chat_messages.fold(projection_chat_messages.start(), event)
    with connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM chat_messages WHERE session_id=?', (sid,)).fetchone()[0] == 0


def test_handle_cannot_append_after_owner_change_in_same_session_row(isolated_runtime):
    from core.runtime.db import connect
    from core.runtime.session_handle import open_for_write
    from core.runtime.db_session_ledger import LeaseLost
    sid = 'synthetic-owner-generation'
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'x', 'x', 'x', 'old-owner')", (sid,))
    handle = open_for_write(sid, owner='old-worker', ttl_s=30)
    try:
        with connect() as conn:
            conn.execute("UPDATE chat_sessions SET owner_user_id='new-owner' WHERE session_id=?", (sid,))
        handle.append({'event_id': 'old-event', 'kind': 'message', 'payload': {'role': 'assistant', 'content': 'old facts'}})
        with pytest.raises(LeaseLost):
            handle.flush()
    finally:
        handle._pending.clear()
        handle.close()


def test_stale_known_generation_cannot_project_router_decision(isolated_runtime):
    from core.runtime.db import connect
    from core.runtime.session_handle import open_for_write
    from core.runtime.db_session_ledger import read_session_events
    from core.services import projection_tool_router
    sid = 'synthetic-router-generation'
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'x', 'x', 'x', 'old-owner')", (sid,))
    with open_for_write(sid, owner='old-worker') as handle:
        handle.append({'event_id': 'old-decision', 'kind': 'tool_router_decision',
                       'payload': {'lane': 'chat', 'selected_names': ['synthetic']}})
    event = read_session_events(sid)[0]
    with connect() as conn:
        conn.execute("UPDATE chat_sessions SET owner_user_id='new-owner' WHERE session_id=?", (sid,))
    with pytest.raises(RuntimeError, match='session generation changed'):
        projection_tool_router.fold(projection_tool_router.start(), event)
    with connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM tool_router_decisions WHERE session_id=?', (sid,)).fetchone()[0] == 0


@pytest.mark.parametrize('kind', ['message', 'tool_router_decision'])
def test_stamped_projector_rejects_changed_payload(isolated_runtime, kind):
    from core.runtime.db import connect
    from core.runtime.session_handle import open_for_write
    from core.runtime.db_session_ledger import read_session_events
    from core.services import projection_chat_messages, projection_tool_router
    sid = 'synthetic-tampered-' + kind
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at) VALUES (?, 'x', 'x', 'x')", (sid,))
    payload = {'role': 'assistant', 'content': 'original'} if kind == 'message' else {'lane': 'chat', 'selected_names': ['original']}
    with open_for_write(sid, owner='worker') as handle:
        handle.append({'event_id': 'event', 'kind': kind, 'payload': payload})
    event = read_session_events(sid)[0]
    event['payload'] = {**event['payload'], 'content' if kind == 'message' else 'lane': 'changed'}
    projector = projection_chat_messages if kind == 'message' else projection_tool_router
    with pytest.raises(RuntimeError, match='session event changed'):
        projector.fold(projector.start(), event)


def test_checkpoint_does_not_advance_after_owner_changes_during_fold(isolated_runtime):
    from core.runtime.db import connect
    from core.runtime.session_handle import open_for_write
    from core.services import projection_runtime
    sid, name = 'synthetic-checkpoint-generation', 'synthetic-scope-check'
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'x', 'x', 'x', 'old-owner')", (sid,))
    with open_for_write(sid, owner='worker') as handle:
        handle.append({'event_id': 'event', 'kind': 'synthetic', 'payload': {}})
    def fold(state, event):
        with connect() as conn:
            conn.execute("UPDATE chat_sessions SET owner_user_id='new-owner' WHERE session_id=?", (sid,))
        return state
    projection_runtime.register(name, version='1', fold=fold)
    try:
        with pytest.raises(RuntimeError, match='session generation changed'):
            projection_runtime.project(sid, name)
        assert projection_runtime.checkpoint(sid, name) is None
    finally:
        projection_runtime._REGISTER.pop(name, None)


def test_stamped_checkpoint_cannot_be_reused_after_owner_change(isolated_runtime):
    from core.runtime.db import connect
    from core.runtime.session_handle import open_for_write
    from core.services import projection_runtime
    sid, name = 'synthetic-checkpoint-reuse', 'synthetic-checkpoint-reuse'
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'x', 'x', 'x', 'old-owner')", (sid,))
    with open_for_write(sid, owner='worker') as handle:
        generation = handle.session_generation
        handle.append({'event_id': 'event', 'kind': 'synthetic', 'payload': {}})
    projection_runtime.register(name, version='1', fold=lambda state, event: state)
    try:
        projection_runtime.project(sid, name)
        cp = projection_runtime.checkpoint(sid, name)
        assert (cp['session_generation'], cp['session_owner']) == (generation, 'old-owner')
        with connect() as conn:
            conn.execute("UPDATE chat_sessions SET owner_user_id='new-owner' WHERE session_id=?", (sid,))
        with pytest.raises(RuntimeError, match='session generation changed'):
            projection_runtime.project(sid, name)
    finally:
        projection_runtime._REGISTER.pop(name, None)


@pytest.mark.parametrize('change', ['deactivate', 'workspace', 'erasure_job'])
def test_stamped_projection_rejects_changed_canonical_authority(isolated_runtime, change, monkeypatch):
    from core.identity import user_db, users
    from core.runtime.db import connect
    from core.runtime.session_handle import open_for_write
    from core.runtime.db_session_ledger import read_session_events
    from core.services import projection_chat_messages, keyring_store
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', '01' * 32)
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='synthetic-deactivated-projector@example.test', name='S', password='synthetic-password')
    users.add_user(discord_id=user['user_id'], name='S', workspace=user['workspace'])
    sid = 'synthetic-deactivated-projector'
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'x', 'x', 'x', ?)", (sid, user['user_id']))
    with open_for_write(sid, owner='worker') as handle:
        handle.append({'event_id': 'event', 'kind': 'message', 'payload': {'role': 'assistant', 'content': 'private', 'user_id': user['user_id'], 'workspace_name': user['workspace']}})
    event = read_session_events(sid, safe_stamped=True)[0]
    if change == 'erasure_job':
        from core.services.user_erasure_jobs import block_for_unknown_keys
        block_for_unknown_keys(user['user_id'])
    else:
        with connect() as conn:
            if change == 'deactivate':
                conn.execute("UPDATE users SET deleted_at='synthetic' WHERE user_id=?", (user['user_id'],))
            else:
                conn.execute("UPDATE users SET workspace='other-workspace' WHERE user_id=?", (user['user_id'],))
    with pytest.raises(RuntimeError, match='session authority changed'):
        projection_chat_messages.fold(projection_chat_messages.start(), event)
    with connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM chat_messages WHERE session_id=?', (sid,)).fetchone()[0] == 0


def test_stamped_checkpoint_rejects_deactivated_owner_without_new_events(isolated_runtime):
    from core.identity import user_db
    from core.runtime.db import connect
    from core.runtime.session_handle import open_for_write
    from core.services import projection_runtime
    user = user_db.create_user(email='synthetic-deactivated-cp@example.test', name='S', password='synthetic-password')
    sid, name = 'synthetic-deactivated-cp', 'synthetic-deactivated-cp'
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'x', 'x', 'x', ?)", (sid, user['user_id']))
    with open_for_write(sid, owner='worker') as handle:
        handle.append({'event_id': 'event', 'kind': 'synthetic', 'payload': {}})
    projection_runtime.register(name, version='1', fold=lambda state, event: state)
    try:
        projection_runtime.project(sid, name)
        assert projection_runtime.checkpoint(sid, name)['session_workspace'] == user['workspace']
        with connect() as conn:
            conn.execute("UPDATE users SET deleted_at='synthetic' WHERE user_id=?", (user['user_id'],))
        with pytest.raises(RuntimeError, match='session authority changed'):
            projection_runtime.project(sid, name)
    finally:
        projection_runtime._REGISTER.pop(name, None)


def test_erasure_between_projection_read_and_write_is_rejected(isolated_runtime, monkeypatch):
    from core.identity import user_db, users
    from core.runtime import db_core
    from core.runtime.db import connect
    from core.runtime.session_handle import open_for_write
    from core.runtime.db_session_ledger import read_session_events
    from core.services import keyring_store, projection_chat_messages, session_projection_scope
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', '01' * 32)
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='synthetic-erasure-race@example.test', name='S', password='synthetic-password')
    users.add_user(discord_id=user['user_id'], name='S', workspace=user['workspace'])
    sid = 'synthetic-erasure-race'
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'x', 'x', 'x', ?)", (sid, user['user_id']))
    with open_for_write(sid, owner='worker') as handle:
        handle.append({'event_id': 'event', 'kind': 'message', 'payload': {'role': 'assistant', 'content': 'private', 'user_id': user['user_id'], 'workspace_name': user['workspace']}})
    event = read_session_events(sid, safe_stamped=True)[0]
    prepare = session_projection_scope.prepare_current_event
    def erase_after_read(row, **kwargs):
        result = prepare(row, **kwargs)
        script = "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute(\"UPDATE users SET deleted_at='synthetic' WHERE user_id=?\", (sys.argv[2],)); c.commit()"
        subprocess.run([sys.executable, '-c', script, str(db_core.DB_PATH), user['user_id']], check=True, timeout=5)
        return result
    monkeypatch.setattr(session_projection_scope, 'prepare_current_event', erase_after_read)
    with pytest.raises(RuntimeError, match='session authority changed'):
        projection_chat_messages.fold(projection_chat_messages.start(), event)
    with connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM chat_messages WHERE session_id=?', (sid,)).fetchone()[0] == 0


def test_unknown_legacy_checkpoint_is_never_relabelled_as_known(isolated_runtime):
    from core.runtime.db import connect
    from core.runtime import db_session_ledger as ledger
    from core.runtime.session_handle import open_for_write
    from core.services import projection_runtime
    sid, name = 'synthetic-unknown-cp', 'synthetic-unknown-cp'
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at) VALUES (?, 'x', 'x', 'x')", (sid,))
    token = ledger.acquire_write_lease(sid, owner='old')
    ledger.append_session_events(sid, owner='old', token=token,
                                 events=[{'event_id': 'old', 'kind': 'synthetic', 'payload': {}}])
    ledger.release_write_lease(sid, owner='old', token=token)
    projection_runtime.register(name, version='1', fold=lambda state, event: state)
    try:
        projection_runtime.project(sid, name)
        assert projection_runtime.checkpoint(sid, name)['session_generation'] is None
        with open_for_write(sid, owner='new') as handle:
            handle.append({'event_id': 'new', 'kind': 'synthetic', 'payload': {}})
        projection_runtime.project(sid, name)
        assert projection_runtime.checkpoint(sid, name)['session_generation'] is None
    finally:
        projection_runtime._REGISTER.pop(name, None)


def test_real_erasure_job_blocks_existing_handle_append(isolated_runtime):
    from core.identity import user_db
    from core.runtime.db import connect
    from core.runtime.session_handle import open_for_write
    from core.runtime.db_session_ledger import LeaseLost
    from core.services.user_erasure_jobs import block_for_unknown_keys
    user = user_db.create_user(email='synthetic-erasure-append@example.test', name='S', password='synthetic-password')
    sid = 'synthetic-erasure-append'
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'x', 'x', 'x', ?)", (sid, user['user_id']))
    handle = open_for_write(sid, owner='old-worker', ttl_s=30)
    try:
        block_for_unknown_keys(user['user_id'])
        handle.append({'event_id': 'event', 'kind': 'message', 'payload': {'role': 'assistant', 'content': 'private'}})
        with pytest.raises(LeaseLost, match='session authority changed'):
            handle.flush()
        with connect() as conn:
            assert conn.execute('SELECT COUNT(*) FROM session_events WHERE session_id=?', (sid,)).fetchone()[0] == 0
    finally:
        handle._pending.clear()
        handle.close()


def test_strict_projection_refuses_unknown_legacy_before_any_fold(isolated_runtime):
    from core.runtime.db import connect
    from core.runtime import db_session_ledger as ledger
    from core.services import projection_runtime
    sid, name = 'synthetic-strict-legacy', 'synthetic-strict-legacy'
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at) VALUES (?, 'x', 'x', 'x')", (sid,))
    token = ledger.acquire_write_lease(sid, owner='old')
    ledger.append_session_events(sid, owner='old', token=token,
                                 events=[{'event_id': 'old', 'kind': 'synthetic', 'payload': {}}])
    folded = []
    projection_runtime.register(name, version='1', fold=lambda state, event: folded.append(event) or state)
    try:
        with pytest.raises(RuntimeError, match='session provenance unknown'):
            projection_runtime.project(sid, name, require_known_scope=True)
        assert not folded
        assert projection_runtime.checkpoint(sid, name) is None
    finally:
        projection_runtime._REGISTER.pop(name, None)


def test_strict_projection_refuses_corrupt_payload_without_advancing(isolated_runtime):
    from core.identity import user_db
    from core.runtime.db import connect
    from core.runtime.session_handle import open_for_write
    from core.services import projection_runtime
    user = user_db.create_user(email='synthetic-corrupt@example.test', name='S', password='synthetic-password')
    sid, name = 'synthetic-corrupt', 'synthetic-corrupt'
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'x', 'x', 'x', ?)", (sid, user['user_id']))
    with open_for_write(sid, owner='worker') as handle:
        handle.append({'event_id': 'event', 'kind': 'synthetic', 'payload': {'value': 1}})
    with connect() as conn:
        conn.execute("UPDATE session_events SET payload_json='{' WHERE session_id=?", (sid,))
    folded = []
    projection_runtime.register(name, version='1', fold=lambda state, event: folded.append(event) or state)
    try:
        with pytest.raises(RuntimeError, match='session payload invalid'):
            projection_runtime.project(sid, name, require_known_scope=True)
        assert not folded
        assert projection_runtime.checkpoint(sid, name) is None
    finally:
        projection_runtime._REGISTER.pop(name, None)


def test_stamped_projector_rejects_message_id_owned_by_another_session(isolated_runtime, monkeypatch):
    from core.identity import user_db, users as user_aliases
    from core.runtime.db import connect
    from core.runtime.session_handle import open_for_write
    from core.runtime.db_session_ledger import read_session_events
    from core.services import keyring_store, projection_chat_messages
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', '01' * 32)
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    users = [user_db.create_user(email=f'synthetic-collision-{i}@example.test', name='S', password='synthetic-password') for i in range(2)]
    sids = ['synthetic-collision-a', 'synthetic-collision-b']
    for sid, user in zip(sids, users):
        user_aliases.add_user(discord_id=user['user_id'], name='S', workspace=user['workspace'])
        with connect() as conn:
            conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'x', 'x', 'x', ?)", (sid, user['user_id']))
        with open_for_write(sid, owner='worker') as handle:
            handle.append({'event_id': 'event', 'kind': 'message', 'payload': {
                'message_id': 'synthetic-shared-id', 'role': 'assistant', 'content': sid,
                'user_id': user['user_id'], 'workspace_name': user['workspace']}})
    first, second = [read_session_events(sid, safe_stamped=True)[0] for sid in sids]
    projection_chat_messages.fold(projection_chat_messages.start(), first)
    with connect() as conn:
        original = tuple(conn.execute('SELECT session_id,content FROM chat_messages WHERE message_id=?', ('synthetic-shared-id',)).fetchone())
    with pytest.raises(RuntimeError, match='projection identity collision'):
        projection_chat_messages.fold(projection_chat_messages.start(), second)
    with connect() as conn:
        row = conn.execute('SELECT session_id,content FROM chat_messages WHERE message_id=?', ('synthetic-shared-id',)).fetchone()
    assert tuple(row) == original and row[0] == sids[0]


def test_stamped_projection_missing_key_never_recreates_key_or_advances_checkpoint(isolated_runtime, monkeypatch):
    from core.identity import user_db, users, workspace_context
    from core.runtime.db import connect
    from core.runtime.session_handle import open_for_write
    from core.services import keyring_store, projection_chat_messages, projection_runtime
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', '01' * 32)
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='synthetic-key-lost@example.test', name='S', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='S', workspace=workspace)
    sid = 'synthetic-key-lost'
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'x', 'x', 'x', ?)", (sid, uid))
    context = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    try:
        with open_for_write(sid, owner='worker') as handle:
            handle.append({'event_id': 'event', 'kind': 'message', 'payload': {
                'role': 'assistant', 'content': 'private', 'user_id': uid, 'workspace_name': workspace}})
        with connect() as conn:
            assert conn.execute('SELECT value_json FROM runtime_state_kv WHERE key=?', ('user_dek:' + uid,)).fetchone()
            conn.execute('DELETE FROM runtime_state_kv WHERE key=?', ('user_dek:' + uid,))
        if projection_chat_messages.PROJEKTION not in projection_runtime.registered():
            projection_chat_messages.register()
        with pytest.raises(RuntimeError, match='session key unavailable'):
            projection_runtime.project(sid, projection_chat_messages.PROJEKTION, force_refold=True)
        with connect() as conn:
            assert conn.execute('SELECT value_json FROM runtime_state_kv WHERE key=?', ('user_dek:' + uid,)).fetchone() is None
            assert conn.execute('SELECT COUNT(*) FROM chat_messages WHERE session_id=?', (sid,)).fetchone()[0] == 0
        assert projection_runtime.checkpoint(sid, projection_chat_messages.PROJEKTION) is None
        handle = open_for_write(sid, owner='new-worker')
        try:
            handle.append({'event_id': 'later', 'kind': 'message', 'payload': {
                'role': 'assistant', 'content': 'private again', 'user_id': uid, 'workspace_name': workspace}})
            with pytest.raises(RuntimeError, match='session key unavailable'):
                handle.flush()
            with connect() as conn:
                assert conn.execute('SELECT value_json FROM runtime_state_kv WHERE key=?', ('user_dek:' + uid,)).fetchone() is None
        finally:
            handle._pending.clear()
            handle.close()
    finally:
        workspace_context.reset_context(context)


def test_stamped_owner_rejects_foreign_payload_before_key_lookup(isolated_runtime, monkeypatch):
    from core.identity import user_db, users, workspace_context
    from core.runtime.db import connect
    from core.runtime.db_session_ledger import LeaseLost
    from core.runtime.session_handle import open_for_write
    from core.services import keyring_store
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', '01' * 32)
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    owner = user_db.create_user(email='synthetic-owner-scope@example.test', name='O', password='synthetic-password', role='owner')
    foreign = user_db.create_user(email='synthetic-owner-foreign@example.test', name='F', password='synthetic-password')
    users.add_user(discord_id=foreign['user_id'], name='F', workspace=foreign['workspace'])
    sid = 'synthetic-owner-scope'
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'x', 'x', 'x', ?)", (sid, owner['user_id']))
        conn.execute('DELETE FROM runtime_state_kv WHERE key=?', ('user_dek:' + foreign['user_id'],))
    context = workspace_context.set_context(workspace_name=owner['workspace'], user_id=owner['user_id'], role='owner')
    handle = open_for_write(sid, owner='worker')
    try:
        handle.append({'event_id': 'event', 'kind': 'message', 'payload': {
            'role': 'assistant', 'content': 'private', 'user_id': foreign['user_id'], 'workspace_name': foreign['workspace']}})
        with pytest.raises(LeaseLost, match='session encryption identity'):
            handle.flush()
        with connect() as conn:
            assert conn.execute('SELECT COUNT(*) FROM session_events WHERE session_id=?', (sid,)).fetchone()[0] == 0
            assert conn.execute('SELECT 1 FROM runtime_state_kv WHERE key=?', ('user_dek:' + foreign['user_id'],)).fetchone() is None
        handle._pending.clear()
        handle.append({'event_id': 'valid', 'kind': 'message', 'payload': {'role': 'assistant', 'content': 'private'}})
        handle.flush()
        with connect() as conn:
            conn.execute('UPDATE session_events SET payload_json=? WHERE session_id=?',
                         (json.dumps({'role': 'assistant', 'content': 'private', 'user_id': foreign['user_id'],
                                      'workspace_name': foreign['workspace']}), sid))
        from core.runtime.db_session_ledger import read_session_events
        from core.services import projection_chat_messages
        event = read_session_events(sid, safe_stamped=True)[0]
        with pytest.raises(RuntimeError, match='session encryption identity'):
            projection_chat_messages.fold(projection_chat_messages.start(), event)
        with connect() as conn:
            assert conn.execute('SELECT COUNT(*) FROM chat_messages WHERE session_id=?', (sid,)).fetchone()[0] == 0
            assert conn.execute('SELECT 1 FROM runtime_state_kv WHERE key=?', ('user_dek:' + foreign['user_id'],)).fetchone() is None
    finally:
        handle._pending.clear()
        handle.close()
        workspace_context.reset_context(context)


def test_stamped_append_rejects_key_deleted_after_preparation(isolated_runtime, monkeypatch):
    from core.identity import user_db, users, workspace_context
    from core.runtime import db_session_ledger
    from core.runtime.db import connect
    from core.runtime.session_handle import open_for_write
    from core.services import keyring_store
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', '01' * 32)
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='synthetic-key-race@example.test', name='S', password='synthetic-password')
    uid, workspace = user['user_id'], user['workspace']
    users.add_user(discord_id=uid, name='S', workspace=workspace)
    sid = 'synthetic-key-race'
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'x', 'x', 'x', ?)", (sid, uid))
    original = db_session_ledger.prepare_event_keys
    def remove_after_prepare(*args, **kwargs):
        result = original(*args, **kwargs)
        with connect() as conn:
            conn.execute('DELETE FROM runtime_state_kv WHERE key=?', ('user_dek:' + uid,))
        return result
    monkeypatch.setattr(db_session_ledger, 'prepare_event_keys', remove_after_prepare)
    context = workspace_context.set_context(workspace_name=workspace, user_id=uid, role='member')
    handle = open_for_write(sid, owner='worker')
    try:
        handle.append({'event_id': 'event', 'kind': 'message', 'payload': {
            'role': 'assistant', 'content': 'private', 'user_id': uid, 'workspace_name': workspace}})
        with pytest.raises(RuntimeError, match='session key unavailable'):
            handle.flush()
        with connect() as conn:
            assert conn.execute('SELECT COUNT(*) FROM session_events WHERE session_id=?', (sid,)).fetchone()[0] == 0
            assert conn.execute('SELECT 1 FROM runtime_state_kv WHERE key=?', ('user_dek:' + uid,)).fetchone() is None
    finally:
        handle._pending.clear()
        handle.close()
        workspace_context.reset_context(context)


@pytest.mark.parametrize('identity', ['matching', 'missing', 'foreign'])
def test_stamped_member_projection_never_uses_ambient_or_foreign_encryption_identity(isolated_runtime, monkeypatch, identity):
    from core.identity import user_db, users, workspace_context
    from core.runtime.db import connect
    from core.runtime.session_handle import open_for_write
    from core.runtime.db_session_ledger import read_session_events
    from core.services import keyring_store, projection_chat_messages
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', '01' * 32)
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='synthetic-projection-owner@example.test', name='S', password='synthetic-password')
    foreign = user_db.create_user(email='synthetic-projection-foreign@example.test', name='T', password='synthetic-password')
    for member in (user, foreign):
        users.add_user(discord_id=member['user_id'], name='S', workspace=member['workspace'])
    sid = 'synthetic-projection-owner'
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'x', 'x', 'x', ?)", (sid, user['user_id']))
    fields = ({'user_id': user['user_id'], 'workspace_name': user['workspace']} if identity == 'matching' else
              {'user_id': foreign['user_id'], 'workspace_name': foreign['workspace']} if identity == 'foreign' else {})
    with connect() as conn:
        conn.execute('DELETE FROM runtime_state_kv WHERE key=?', ('user_dek:' + foreign['user_id'],))
    context = workspace_context.set_context(workspace_name='owner', user_id='owner', role='owner')
    try:
        handle = open_for_write(sid, owner='worker')
        try:
            handle.append({'event_id': 'event', 'kind': 'message', 'payload': {'role': 'assistant', 'content': 'private facts', **fields}})
            if identity != 'matching':
                from core.runtime.db_session_ledger import LeaseLost
                with pytest.raises(LeaseLost, match='session encryption identity'):
                    handle.flush()
                handle._pending.clear()
                with connect() as conn:
                    assert conn.execute('SELECT COUNT(*) FROM session_events WHERE session_id=?', (sid,)).fetchone()[0] == 0
                    assert conn.execute('SELECT 1 FROM runtime_state_kv WHERE key=?', ('user_dek:' + foreign['user_id'],)).fetchone() is None
            else:
                handle.flush()
        finally:
            handle._pending.clear()
            handle.close()
        if identity != 'matching':
            return
        if identity == 'matching':
            monkeypatch.setattr(keyring_store, '_keyring', lambda: (_ for _ in ()).throw(AssertionError('keyring must not be probed')))
        event = read_session_events(sid, safe_stamped=True)[0]
        projection_chat_messages.fold(projection_chat_messages.start(), event)
        with connect() as conn:
            row = conn.execute('SELECT content,encrypted FROM chat_messages WHERE session_id=?', (sid,)).fetchone()
        assert row[1] == 1 and str(row[0]).startswith('enc:v1:') and 'private facts' not in row[0]
    finally:
        workspace_context.reset_context(context)


def test_slow_projector_cannot_regress_a_newer_checkpoint(isolated_runtime):
    from core.runtime.db import connect
    from core.runtime.session_handle import open_for_write
    from core.services import projection_runtime
    sid, name = 'synthetic-checkpoint-race', 'synthetic-checkpoint-race'
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at) VALUES (?, 'x', 'x', 'x')", (sid,))
    with open_for_write(sid, owner='worker') as handle:
        handle.append({'event_id': 'first', 'kind': 'synthetic', 'payload': {}})
    waiting, proceed = threading.Event(), threading.Event()
    main_thread = threading.get_ident()
    def fold(state, event):
        if threading.get_ident() != main_thread:
            waiting.set()
            assert proceed.wait(timeout=5)
        return state
    projection_runtime.register(name, version='1', fold=fold)
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            old = pool.submit(projection_runtime.project, sid, name)
            assert waiting.wait(timeout=5)
            with open_for_write(sid, owner='worker') as handle:
                handle.append({'event_id': 'second', 'kind': 'synthetic', 'payload': {}})
            assert projection_runtime.project(sid, name)['as_of_seq'] == 2
            proceed.set()
            with pytest.raises(RuntimeError, match='checkpoint changed'):
                old.result(timeout=5)
        assert projection_runtime.checkpoint(sid, name)['as_of_seq'] == 2
    finally:
        proceed.set()
        projection_runtime._REGISTER.pop(name, None)


def test_stamped_member_projection_preserves_existing_canonical_v2_ciphertext(isolated_runtime, monkeypatch):
    from core.identity import user_db, workspace_context
    from core.runtime.db import connect
    from core.runtime.session_handle import open_for_write
    from core.runtime.db_session_ledger import read_session_events
    from core.services import keyring_store, projection_chat_messages
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', '01' * 32)
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='synthetic-v2-projection@example.test', name='S', password='synthetic-password')
    sid = 'synthetic-v2-projection'
    with connect() as conn:
        conn.execute("INSERT OR REPLACE INTO runtime_state_kv (key,value_json,updated_at) VALUES ('chat_crypto_v2_write_pilot','true','synthetic')")
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at,owner_user_id) VALUES (?, 'x', 'x', 'x', ?)", (sid, user['user_id']))
    context = workspace_context.set_context(workspace_name=user['workspace'], user_id=user['user_id'], role='member')
    try:
        with open_for_write(sid, owner='worker') as handle:
            handle.append({'event_id': 'event', 'kind': 'message', 'payload': {
                'role': 'assistant', 'content': 'private facts', 'user_id': user['user_id'], 'workspace_name': user['workspace']}})
        event = read_session_events(sid, safe_stamped=True)[0]
        projection_chat_messages.fold(projection_chat_messages.start(), event)
        with connect() as conn:
            row = conn.execute('SELECT content,encrypted FROM chat_messages WHERE session_id=?', (sid,)).fetchone()
        assert row[1] == 1 and str(row[0]).startswith('enc:v2:' + user['user_id'] + ':')
    finally:
        workspace_context.reset_context(context)


def test_slow_projector_cannot_regress_checkpoint_written_by_other_process(isolated_runtime, tmp_path):
    from core.runtime import db_core
    from core.runtime.db import connect
    from core.runtime.session_handle import open_for_write
    from core.services import projection_runtime
    sid, name = 'synthetic-cross-process-cas', 'synthetic-cross-process-cas'
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at) VALUES (?, 'x', 'x', 'x')", (sid,))
    with open_for_write(sid, owner='worker') as handle:
        handle.append({'event_id': 'first', 'kind': 'synthetic', 'payload': {}})
    waiting, proceed = threading.Event(), threading.Event()
    def fold(state, event):
        waiting.set()
        assert proceed.wait(timeout=10)
        return state
    projection_runtime.register(name, version='1', fold=fold)
    script = '''from pathlib import Path
import sys
from core.runtime import db_core
db_core.DB_PATH=Path(sys.argv[1])
from core.services import projection_runtime as p
p.register(sys.argv[3], version='1', fold=lambda state,event: state)
print(p.project(sys.argv[2], sys.argv[3])['as_of_seq'])
'''
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            old = pool.submit(projection_runtime.project, sid, name)
            assert waiting.wait(timeout=5)
            with open_for_write(sid, owner='worker') as handle:
                handle.append({'event_id': 'second', 'kind': 'synthetic', 'payload': {}})
            env = {'HOME': str(tmp_path), 'PATH': os.defpath, 'PYTHONNOUSERSITE': '1',
                   'PYTHONPATH': str(Path(__file__).resolve().parents[1])}
            result = subprocess.run([sys.executable, '-c', script, str(db_core.DB_PATH), sid, name],
                                    capture_output=True, text=True, timeout=8, env=env, check=True)
            assert result.stdout.strip() == '2'
            proceed.set()
            with pytest.raises(RuntimeError, match='checkpoint changed'):
                old.result(timeout=5)
        assert projection_runtime.checkpoint(sid, name)['as_of_seq'] == 2
    finally:
        proceed.set()
        projection_runtime._REGISTER.pop(name, None)


def test_strict_projection_rejects_unknown_ciphertext_before_any_key_lookup(isolated_runtime, monkeypatch):
    from core.runtime.db import connect
    from core.runtime import db_session_ledger as ledger
    from core.services import chat_crypto, keyring_store, projection_runtime
    sid, name = 'synthetic-unknown-encrypted', 'synthetic-unknown-encrypted'
    with connect() as conn:
        conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at) VALUES (?, 'x', 'x', 'x')", (sid,))
    ledger.acquire_write_lease(sid, owner='old')
    with connect() as conn:
        conn.execute('INSERT INTO session_events (session_id,seq,event_id,kind,payload_json,created_at) VALUES (?,1,?,?,?,?)',
                     (sid, 'legacy', 'message', '{"role":"assistant","content":"enc:v1:YWJjZA==","user_id":"synthetic"}', 'x'))
    calls = []
    monkeypatch.setattr(keyring_store, 'get_user_key', lambda uid: calls.append(uid) or b'x' * 32)
    monkeypatch.setattr(chat_crypto, 'medlem_for_raekke', lambda **kwargs: 'synthetic')
    projection_runtime.register(name, version='1', fold=lambda state, event: state)
    try:
        with pytest.raises(RuntimeError, match='session provenance unknown'):
            projection_runtime.project(sid, name, require_known_scope=True)
        assert calls == []
    finally:
        projection_runtime._REGISTER.pop(name, None)


def test_stamped_router_projector_rejects_decision_id_from_another_session(isolated_runtime):
    from core.runtime.db import connect
    from core.runtime.session_handle import open_for_write
    from core.runtime.db_session_ledger import read_session_events
    from core.services import projection_tool_router
    sids = ['synthetic-router-collision-a', 'synthetic-router-collision-b']
    for sid in sids:
        with connect() as conn:
            conn.execute("INSERT INTO chat_sessions (session_id,title,created_at,updated_at) VALUES (?, 'x', 'x', 'x')", (sid,))
        with open_for_write(sid, owner='worker') as handle:
            handle.append({'event_id': 'event', 'kind': 'tool_router_decision', 'payload': {
                'decision_id': 'synthetic-shared-decision', 'lane': sid, 'selected_names': ['synthetic']}})
    first, second = [read_session_events(sid, safe_stamped=True)[0] for sid in sids]
    projection_tool_router.fold(projection_tool_router.start(), first)
    with pytest.raises(RuntimeError, match='projection identity collision'):
        projection_tool_router.fold(projection_tool_router.start(), second)
    with connect() as conn:
        row = conn.execute('SELECT session_id,lane FROM tool_router_decisions WHERE decision_id=?', ('synthetic-shared-decision',)).fetchone()
    assert tuple(row) == (sids[0], sids[0])
