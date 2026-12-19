from dataclasses import dataclass
import pytest

from core.runtime.session_ledger_crypto import protect_event, reveal_event


def test_message_content_and_blocks_round_trip(monkeypatch):
    import core.identity.users as users
    import core.services.keyring_store as keys

    @dataclass
    class User:
        discord_id: str = "member-id"
        role: str = "member"
        workspace: str = "member-workspace"

    monkeypatch.setattr(users, "load_users", lambda: [User()])
    monkeypatch.setattr(keys, "get_user_key", lambda _uid: b"x" * 32)
    event = {"kind": "message", "payload": {
        "user_id": "member-id", "content": "secret", "content_json": [{"text": "secret"}],
    }}
    protected = protect_event("session", event)
    assert protected["payload"]["content"].startswith("enc:v1:")
    assert protected["payload"]["content_json"].startswith("enc:v1:")
    assert reveal_event("session", protected) == event


def test_authenticated_member_without_key_cannot_write_ledger(monkeypatch):
    import core.identity.workspace_context as context
    monkeypatch.setattr(context, "current_role", lambda: "member")
    with pytest.raises(RuntimeError, match="member key"):
        protect_event("unknown-session", {"kind": "message", "payload": {
            "user_id": "unknown", "content": "private"}})


@pytest.mark.parametrize("owned", [True, False])
def test_headless_uncached_member_ledger_batch_is_atomic(isolated_runtime, monkeypatch, owned):
    from core.identity import users
    from core.runtime import db_core, db_session_ledger
    from core.services import keyring_store

    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    monkeypatch.setattr(users, 'load_users', lambda: [type('Member', (), {
        'discord_id': 'member-ledger', 'role': 'member', 'workspace': 'member-workspace'
    })()])
    keyring_store.get_user_key('member-ledger')
    real_get_key = keyring_store.get_user_key
    def uncached_key(owner):
        db_core.clear_runtime_state_cache()
        return real_get_key(owner)
    monkeypatch.setattr(keyring_store, 'get_user_key', uncached_key)
    token = db_session_ledger.acquire_write_lease('headless-ledger', owner='test')
    events = [{'event_id': str(n), 'kind': 'message', 'payload': {
        'user_id': 'member-ledger', 'content': f'private {n}'}} for n in range(2)]
    if owned:
        result = db_session_ledger.append_session_events('headless-ledger', owner='test', token=token, events=events)
    else:
        result = db_session_ledger.append_unowned('headless-ledger', events=events)
    assert result['written'] == 2
    with db_core.connect() as conn:
        rows = conn.execute('SELECT payload_json FROM session_events WHERE session_id=? ORDER BY seq', ('headless-ledger',)).fetchall()
    assert len(rows) == 2 and all('private' not in row[0] for row in rows)
    recovered = db_session_ledger.read_session_events('headless-ledger')
    assert [event['payload']['content'] for event in recovered] == ['private 0', 'private 1']


def test_ledger_rejects_member_change_after_preparing_keys(isolated_runtime, monkeypatch):
    from core.identity import users
    from core.runtime import db_session_ledger
    from core.services import keyring_store

    monkeypatch.setattr(keyring_store, 'get_user_key', lambda _uid: b'x' * 32)
    members = [type('Member', (), {'discord_id': 'member-id', 'role': 'member', 'workspace': 'private'})()]
    monkeypatch.setattr(users, 'load_users', lambda: list(members))
    token = db_session_ledger.acquire_write_lease('changed-member', owner='test')
    prepare = db_session_ledger.prepare_event_keys
    def change_after_prepare(*args):
        keys = prepare(*args)
        members.clear()
        return keys
    monkeypatch.setattr(db_session_ledger, 'prepare_event_keys', change_after_prepare)
    event = {'event_id': 'one', 'kind': 'message', 'payload': {'user_id': 'member-id', 'content': 'private'}}
    with pytest.raises(RuntimeError, match='member changed'):
        db_session_ledger.append_session_events('changed-member', owner='test', token=token, events=[event])
    assert db_session_ledger.current_seq('changed-member') == 0


def test_ledger_rechecks_lease_after_preparing_keys(isolated_runtime, monkeypatch):
    from core.runtime import db_core, db_session_ledger

    token = db_session_ledger.acquire_write_lease('expired-during-prepare', owner='test')
    prepare = db_session_ledger.prepare_event_keys
    def expire_after_prepare(*args):
        keys = prepare(*args)
        with db_core.connect() as conn:
            conn.execute('UPDATE session_write_leases SET expires_at=? WHERE session_id=?',
                         ('2000-01-01T00:00:00+00:00', 'expired-during-prepare'))
        return keys
    monkeypatch.setattr(db_session_ledger, 'prepare_event_keys', expire_after_prepare)
    with pytest.raises(db_session_ledger.LeaseLost):
        db_session_ledger.append_session_events('expired-during-prepare', owner='test', token=token,
                                                events=[{'event_id': 'one', 'kind': 'event'}])
    assert db_session_ledger.current_seq('expired-during-prepare') == 0


def test_stale_ledger_writer_does_not_resolve_member_key(isolated_runtime, monkeypatch):
    from core.identity import users
    from core.runtime import db_session_ledger
    from core.services import keyring_store

    monkeypatch.setattr(users, 'load_users', lambda: [type('Member', (), {
        'discord_id': 'member-id', 'role': 'member', 'workspace': 'private'
    })()])
    token = db_session_ledger.acquire_write_lease('stale-writer', owner='test')
    def forbidden(_uid):
        raise AssertionError('stale writer resolved key')
    monkeypatch.setattr(keyring_store, 'get_user_key', forbidden)
    event = {'event_id': 'one', 'kind': 'message', 'payload': {'user_id': 'member-id', 'content': 'private'}}
    with pytest.raises(db_session_ledger.LeaseLost):
        db_session_ledger.append_session_events('stale-writer', owner='test', token=token + 1, events=[event])


def test_unowned_ledger_writer_does_not_resolve_key(isolated_runtime, monkeypatch):
    from core.identity import users
    from core.runtime import db_core, db_session_ledger
    from core.services import keyring_store
    from core.services.routine_session import ensure_routine_session

    sid = ensure_routine_session('canonical', title='Ledger')
    db_session_ledger.storage_mode(sid)
    with db_core.connect() as conn:
        conn.execute("UPDATE chat_sessions SET storage_mode='ledger' WHERE session_id=?", (sid,))
    monkeypatch.setattr(users, 'load_users', lambda: [type('Member', (), {
        'discord_id': 'member-id', 'role': 'member', 'workspace': 'private'
    })()])
    def forbidden(_uid):
        raise AssertionError('unauthorized writer resolved key')
    monkeypatch.setattr(keyring_store, 'get_user_key', forbidden)
    event = {'event_id': 'one', 'kind': 'message', 'payload': {'user_id': 'member-id', 'content': 'private'}}
    with pytest.raises(PermissionError):
        db_session_ledger.append_unowned(sid, events=[event])


def test_headless_uncached_first_message_and_title_are_not_lost(isolated_runtime, monkeypatch):
    from core.identity import users
    from core.runtime import db_core
    from core.services import chat_sessions, keyring_store

    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    monkeypatch.setattr(users, 'load_users', lambda: [type('Member', (), {
        'discord_id': 'member-title', 'role': 'member', 'workspace': 'private'
    })()])
    keyring_store.get_user_key('member-title')
    real_get_key = keyring_store.get_user_key
    def uncached_key(owner):
        db_core.clear_runtime_state_cache()
        return real_get_key(owner)
    monkeypatch.setattr(keyring_store, 'get_user_key', uncached_key)
    sid = chat_sessions.create_chat_session(title='New chat')['id']
    chat_sessions.append_chat_message(session_id=sid, role='user', content='secret title',
                                      user_id='member-title', workspace_name='private')
    with db_core.connect() as conn:
        messages = conn.execute('SELECT content FROM chat_messages WHERE session_id=?', (sid,)).fetchall()
        title = conn.execute('SELECT title FROM chat_sessions WHERE session_id=?', (sid,)).fetchone()[0]
    assert len(messages) == 1 and messages[0][0].startswith('enc:v1:')
    assert title.startswith('enc:v1:')


def test_canonical_member_chat_crypto_roundtrip_without_legacy_alias(isolated_runtime, monkeypatch):
    from core.identity import user_db, users
    from core.services import chat_crypto, keyring_store

    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    from core.runtime.db_core import set_runtime_state_value
    set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    user = user_db.create_user(email='canonical-member@example.test', name='Member', password='password123')
    uid = user['user_id']
    def broken_registry():
        raise OSError('legacy registry unavailable')
    monkeypatch.setattr(users, 'load_users', broken_registry)
    member = chat_crypto.medlem_for_raekke(user_id=uid, workspace_name=user['workspace'])
    assert member == 'canonical:' + uid
    encrypted = chat_crypto.krypter('private message', member)
    assert encrypted.startswith('enc:v2:') and 'private message' not in encrypted
    assert chat_crypto.dekrypter(encrypted, member) == 'private message'


def test_canonical_member_chat_write_and_session_read(isolated_runtime, monkeypatch):
    from core.identity import user_db, users
    from core.runtime.db_core import connect
    from core.services import chat_crypto, chat_sessions, keyring_store

    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    from core.runtime.db_core import set_runtime_state_value
    set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    user = user_db.create_user(email='canonical-chat@example.test', name='Member', password='password123')
    uid = user['user_id']
    monkeypatch.setattr(users, 'load_users', lambda: [])
    sid = chat_sessions.create_chat_session(title='Routine')['id']
    chat_sessions.append_chat_message(session_id=sid, role='user', content='canonical private',
                                      user_id=uid, workspace_name=user['workspace'])
    with connect() as conn:
        raw = dict(conn.execute('SELECT * FROM chat_messages WHERE session_id=?', (sid,)).fetchone())
        assert raw['content'].startswith('enc:v2:')
        rows = chat_crypto.dekrypter_sessionsraekker([raw], sid, conn=conn)
    assert rows[0]['content'] == 'canonical private'


def test_canonical_crypto_rejects_deleted_or_workspace_mismatch(isolated_runtime, monkeypatch):
    from core.identity import user_db, users
    from core.runtime import db
    from core.services import chat_crypto

    monkeypatch.setattr(users, 'load_users', lambda: [])
    user = user_db.create_user(email='canonical-deleted@example.test', name='Member', password='password123')
    uid = user['user_id']
    assert chat_crypto.medlem_for_raekke(user_id=uid, workspace_name='other') is None
    db.update_user_row(uid, {'deleted_at': '2026-01-01T00:00:00Z'})
    assert chat_crypto.medlem_for_raekke(user_id=uid, workspace_name=user['workspace']) is None


def test_legacy_workspace_key_remains_the_historical_key(isolated_runtime, monkeypatch):
    from core.identity import user_db, users
    from core.services import chat_crypto

    user = user_db.create_user(email='canonical-alias@example.test', name='Member', password='password123')
    monkeypatch.setattr(users, 'load_users', lambda: [type('Member', (), {
        'discord_id': 'historical-key', 'role': 'member', 'workspace': user['workspace']
    })()])
    assert chat_crypto.medlem_for_raekke(user_id=user['user_id'], workspace_name=user['workspace']) == 'historical-key'


def test_shared_ledger_batch_uses_caller_transaction_and_lease(isolated_runtime):
    from core.runtime import db_core, db_session_ledger
    from core.runtime.session_ledger_crypto import prepare_event_keys

    assert hasattr(db_session_ledger, 'append_prepared_events')
    sid = 'transaction-ledger'
    token = db_session_ledger.acquire_write_lease(sid, owner='test')
    events = [{'event_id': 'one', 'kind': 'event', 'payload': {'value': 1}}]
    keys, members = prepare_event_keys(sid, events)
    with db_core.connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        result = db_session_ledger.append_prepared_events(conn, sid, owner='test', token=token,
                                                          events=events, keys=keys, members=members)
        assert result['written'] == 1
        conn.rollback()
    assert db_session_ledger.current_seq(sid) == 0


def test_canonical_ciphertext_survives_later_legacy_alias(isolated_runtime, monkeypatch):
    from core.identity import user_db, users
    from core.runtime.db_core import connect
    from core.services import chat_crypto, chat_sessions, keyring_store

    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    from core.runtime.db_core import set_runtime_state_value
    set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    user = user_db.create_user(email='later-alias@example.test', name='Member', password='password123')
    uid = user['user_id']
    aliases = []
    monkeypatch.setattr(users, 'load_users', lambda: list(aliases))
    sid = chat_sessions.create_chat_session(title='Routine')['id']
    chat_sessions.append_chat_message(session_id=sid, role='user', content='canonical secret',
                                      user_id=uid, workspace_name=user['workspace'])
    aliases.append(type('Member', (), {'discord_id': 'later-alias', 'role': 'member',
                                     'workspace': user['workspace']})())
    with connect() as conn:
        row = dict(conn.execute('SELECT * FROM chat_messages WHERE session_id=?', (sid,)).fetchone())
        rows = chat_crypto.dekrypter_sessionsraekker([row], sid, conn=conn)
    assert rows[0]['content'] == 'canonical secret'


def test_canonical_title_and_ledger_remain_readable_after_alias_change(isolated_runtime, monkeypatch):
    from core.identity import user_db, users
    from core.runtime import db_core, db_session_ledger
    from core.services import chat_sessions, keyring_store
    from core.services.chat_session_private_metadata import decrypt_session_text

    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    from core.runtime.db_core import set_runtime_state_value
    set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    user = user_db.create_user(email='title-alias@example.test', name='Member', password='password123')
    uid = user['user_id']
    aliases = []
    monkeypatch.setattr(users, 'load_users', lambda: list(aliases))
    sid = chat_sessions.create_chat_session(title='New chat')['id']
    chat_sessions.append_chat_message(session_id=sid, role='user', content='private title',
                                      user_id=uid, workspace_name=user['workspace'])
    token = db_session_ledger.acquire_write_lease(sid, owner='test')
    db_session_ledger.append_session_events(sid, owner='test', token=token, events=[
        {'event_id': 'event', 'kind': 'message', 'payload': {'user_id': uid,
         'workspace_name': user['workspace'], 'content': 'private event'}}])
    aliases.append(type('Member', (), {'discord_id': 'later-alias', 'role': 'member',
                                     'workspace': user['workspace']})())
    with db_core.connect() as conn:
        title = conn.execute('SELECT title FROM chat_sessions WHERE session_id=?', (sid,)).fetchone()[0]
    assert decrypt_session_text(title, sid) == 'private title'
    assert db_session_ledger.read_session_events(sid)[0]['payload']['content'] == 'private event'


def test_v2_writes_default_off_and_existing_v2_reads_after_switch_off(isolated_runtime, monkeypatch):
    from core.identity import user_db, users
    from core.runtime.db_core import connect, set_runtime_state_value
    from core.services import chat_crypto, chat_sessions, keyring_store

    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    monkeypatch.setattr(users, 'load_users', lambda: [])
    user = user_db.create_user(email='v2-rollback@example.test', name='Member', password='password123')
    uid = user['user_id']
    assert chat_crypto.canonical_v2_writes_enabled() is False
    legacy_sid = chat_sessions.create_chat_session(title='Legacy')['id']
    with pytest.raises(PermissionError, match='canonical v2 writes are disabled'):
        chat_sessions.append_chat_message(session_id=legacy_sid, role='user', content='legacy default',
                                          user_id=uid, workspace_name=user['workspace'])
    with connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM chat_messages WHERE session_id=?', (legacy_sid,)).fetchone()[0] == 0
    sid = chat_sessions.create_chat_session(title='Routine')['id']
    set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    chat_sessions.append_chat_message(session_id=sid, role='user', content='kept after gate off',
                                      user_id=uid, workspace_name=user['workspace'])
    set_runtime_state_value('chat_crypto_v2_write_pilot', False)
    with connect() as conn:
        raw = dict(conn.execute('SELECT * FROM chat_messages WHERE session_id=?', (sid,)).fetchone())
        assert raw['content'].startswith('enc:v2:')
        read = chat_crypto.dekrypter_sessionsraekker([raw], sid, conn=conn)
    assert read[0]['content'] == 'kept after gate off'


def test_v2_ciphertext_rejects_foreign_key_tag_and_deleted_identity(isolated_runtime, monkeypatch):
    from core.identity import user_db, users
    from core.runtime import db
    from core.runtime.db_core import set_runtime_state_value
    from core.services import chat_crypto, keyring_store

    monkeypatch.setattr(users, 'load_users', lambda: [])
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='v2-integrity@example.test', name='Member', password='password123')
    uid = user['user_id']
    set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    key = chat_crypto.medlem_for_raekke(user_id=uid, workspace_name=user['workspace'])
    encrypted = chat_crypto.krypter('secret', key)
    foreign = encrypted.replace('enc:v2:' + uid + ':', 'enc:v2:foreign:', 1)
    assert chat_crypto.dekrypter(foreign, key) == foreign
    db.update_user_row(uid, {'deleted_at': '2026-01-01T00:00:00Z'})
    assert chat_crypto._verified_canonical_member(uid, user['workspace']) is None


def test_canonical_preview_and_paste_roundtrip_after_gate_off(isolated_runtime, monkeypatch):
    from core.identity import user_db, users
    from core.runtime.db_core import set_runtime_state_value
    from core.services import chat_crypto, keyring_store, paste_store, visible_preview_crypto

    monkeypatch.setattr(users, 'load_users', lambda: [])
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='v2-paste@example.test', name='Member', password='password123')
    uid = user['user_id']
    set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    member = chat_crypto.medlem_for_raekke(user_id=uid)
    preview = visible_preview_crypto.protect_preview('private preview', member)
    paste_id = paste_store.save_paste('private paste', user_id=uid)
    set_runtime_state_value('chat_crypto_v2_write_pilot', False)
    assert visible_preview_crypto.reveal_preview(preview, uid) == 'private preview'
    assert paste_store.get_paste(paste_id, user_id=uid)['text'] == 'private paste'
    assert paste_store.get_paste(paste_id, user_id='foreign') is None
    from core.runtime import db
    db.update_user_row(uid, {'deleted_at': '2026-01-01T00:00:00Z'})
    assert paste_store.get_paste(paste_id, user_id=uid) is None


def test_v2_encrypted_title_is_not_treated_as_owner_app(isolated_runtime, monkeypatch):
    from core.identity import owner_resolver
    from core.runtime.db_core import connect
    from core.services import chat_sessions

    monkeypatch.setattr(owner_resolver, 'owner_user_id', lambda: 'owner')
    sid = chat_sessions.create_chat_session(title='placeholder')['id']
    with connect() as conn:
        conn.execute('UPDATE chat_sessions SET title=?, owner_user_id=? WHERE session_id=?',
                     ('enc:v2:member:opaque', 'owner', sid))
    assert owner_resolver.is_owner_app_session(sid) is False


def test_canonical_v2_search_finds_own_data_and_excludes_foreign(isolated_runtime, monkeypatch):
    from core.identity import user_db, users
    from core.identity.workspace_context import set_context, reset_context
    from core.runtime import db_fts
    from core.runtime.db_core import set_runtime_state_value
    from core.services import chat_sessions, keyring_store
    from core.tools.session_search import _keyword_search

    monkeypatch.setattr(users, 'load_users', lambda: [])
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='v2-search@example.test', name='Member', password='password123')
    other = user_db.create_user(email='v2-other@example.test', name='Other', password='password123')
    set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    sid = chat_sessions.create_chat_session(title='Routine')['id']
    chat_sessions.append_chat_message(session_id=sid, role='user', content='uniqueword secret',
                                      user_id=user['user_id'], workspace_name=user['workspace'])
    t = set_context(workspace_name=user['workspace'], user_id=user['user_id'], role='member')
    try:
        own = _keyword_search('uniqueword', channel='all', since=None, until=None, limit=10, user_id=user['user_id'])
        fts = db_fts.search_chat_messages('uniqueword')
    finally:
        reset_context(t)
    assert [r['content'] for r in own] == ['uniqueword secret']
    assert [r['content'] for r in fts] == ['uniqueword secret']
    foreign = _keyword_search('uniqueword', channel='all', since=None, until=None, limit=10, user_id=other['user_id'])
    assert foreign == []


def test_canonical_v2_semantic_candidate_is_private_and_readable(isolated_runtime, monkeypatch):
    from core.identity import user_db, users
    from core.runtime.db_core import connect, set_runtime_state_value
    from core.services import chat_sessions, keyring_store
    from core.tools.session_search import _dekrypter_raekker

    monkeypatch.setattr(users, 'load_users', lambda: [])
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='v2-semantic@example.test', name='Member', password='password123')
    set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    sid = chat_sessions.create_chat_session(title='Routine')['id']
    chat_sessions.append_chat_message(session_id=sid, role='user', content='semantic private',
                                      user_id=user['user_id'], workspace_name=user['workspace'])
    with connect() as conn:
        row = dict(conn.execute('SELECT session_id,content FROM chat_messages WHERE session_id=?', (sid,)).fetchone())
    own = _dekrypter_raekker([row], user['user_id'])
    foreign = _dekrypter_raekker([row], 'foreign')
    assert own[0]['content'] == 'semantic private'
    assert foreign[0]['content'].startswith('enc:v2:')


def test_canonical_preview_survives_matching_legacy_alias(isolated_runtime, monkeypatch):
    from core.identity import user_db, users
    from core.runtime.db_core import set_runtime_state_value
    from core.services import chat_crypto, keyring_store, visible_preview_crypto

    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='v2-preview-alias@example.test', name='Member', password='password123')
    uid = user['user_id']
    aliases = []
    monkeypatch.setattr(users, 'load_users', lambda: list(aliases))
    set_runtime_state_value('chat_crypto_v2_write_pilot', True)
    preview = visible_preview_crypto.protect_preview('private preview', chat_crypto.medlem_for_raekke(user_id=uid))
    aliases.append(type('Member', (), {'discord_id': uid, 'role': 'member', 'workspace': user['workspace']})())
    assert visible_preview_crypto.reveal_preview(preview, uid) == 'private preview'
