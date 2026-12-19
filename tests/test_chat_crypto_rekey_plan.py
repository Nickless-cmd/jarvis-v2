import base64
import json
import sqlite3
from pathlib import Path

import pytest

from core.services import encryption


def _fixture(tmp_path):
    conn = sqlite3.connect(':memory:')
    conn.execute('CREATE TABLE runtime_state_kv (key TEXT PRIMARY KEY, value_json TEXT)')
    conn.execute('CREATE TABLE users (user_id TEXT PRIMARY KEY, role TEXT, workspace TEXT, deleted_at TEXT, discord_id_enc BLOB)')
    conn.execute('CREATE TABLE chat_messages (id INTEGER PRIMARY KEY, session_id TEXT, user_id TEXT, workspace_name TEXT, content TEXT, reasoning_content TEXT, content_json TEXT)')
    conn.execute('CREATE TABLE chat_sessions (session_id TEXT PRIMARY KEY, owner_user_id TEXT)')
    conn.execute("INSERT INTO chat_sessions VALUES ('session','member')")
    settings = tmp_path / 'runtime.json'
    kek, canonical, legacy = b'k' * 32, b'c' * 32, b'l' * 32
    settings.write_text(json.dumps({'encryption_kek': kek.hex()}))
    for key_id, key in [('member', canonical), ('discord', legacy)]:
        blob = base64.b64encode(encryption.encrypt(key, kek)).decode()
        conn.execute('INSERT INTO runtime_state_kv VALUES (?,?)', ('user_dek:' + key_id, json.dumps(blob)))
    conn.execute('INSERT INTO users VALUES (?,?,?,?,?)', ('member', 'member', 'ws', None, encryption.encrypt(b'discord', canonical)))
    users = tmp_path / 'users.json'
    users.write_text(json.dumps({'users': [{'discord_id': 'discord', 'name': 'Alice', 'role': 'member', 'workspace': 'ws'}]}))
    pastes = tmp_path / 'pastes'
    pastes.mkdir()
    value = 'enc:v2:member:' + base64.b64encode(encryption.encrypt(b'private', canonical)).decode()
    conn.execute('INSERT INTO chat_messages VALUES (1,?,?,?,?,?,?)', ('session', 'member', 'ws', value, '', ''))
    conn.commit()
    return conn, settings, users, pastes


def test_read_only_plan_validates_existing_keys_and_owner(tmp_path, monkeypatch):
    from core.services.chat_crypto_rekey_plan import plan_sqlite_rekey
    monkeypatch.delenv('JARVISX_ENCRYPTION_KEK', raising=False)
    conn, settings, users, pastes = _fixture(tmp_path)
    before = list(conn.iterdump()), settings.read_bytes(), users.read_bytes()
    assert plan_sqlite_rekey(conn, settings_file=settings, users_file=users, paste_dir=pastes, backend='headless') == {'chat_message_cells': 1, 'safe_to_rollback': False}
    assert (list(conn.iterdump()), settings.read_bytes(), users.read_bytes()) == before


@pytest.mark.parametrize('bad', ['deleted', 'alias', 'missing_legacy_key', 'unknown_store', 'paste', 'os_keyring', 'wrong_key', 'foreign_session'])
def test_plan_refuses_unproven_or_unsupported_data(tmp_path, monkeypatch, bad):
    from core.services.chat_crypto_rekey_plan import plan_sqlite_rekey
    monkeypatch.delenv('JARVISX_ENCRYPTION_KEK', raising=False)
    conn, settings, users, pastes = _fixture(tmp_path)
    if bad == 'deleted': conn.execute("UPDATE users SET deleted_at='now'")
    if bad == 'alias': users.write_text(json.dumps({'users': [{'discord_id':'other', 'name':'Alice', 'role':'member', 'workspace':'ws'}]}))
    if bad == 'missing_legacy_key': conn.execute("DELETE FROM runtime_state_kv WHERE key='user_dek:discord'")
    if bad == 'unknown_store': conn.execute("CREATE TABLE elsewhere (value TEXT)"); conn.execute("INSERT INTO elsewhere VALUES ('enc:v2:member:opaque')")
    if bad == 'paste': (pastes / 'one.json').write_text('{"text":"enc:v2:member:opaque"}')
    if bad == 'foreign_session': conn.execute("UPDATE chat_sessions SET owner_user_id='other'")
    if bad == 'wrong_key': conn.execute("UPDATE chat_messages SET content='enc:v2:member:bm90dmFsaWQ='")
    conn.commit()
    before = list(conn.iterdump()), users.read_bytes()
    with pytest.raises(ValueError):
        plan_sqlite_rekey(conn, settings_file=settings, users_file=users, paste_dir=pastes, backend='os' if bad == 'os_keyring' else 'headless')
    assert (list(conn.iterdump()), users.read_bytes()) == before


def test_journalled_chat_rekey_is_atomic_idempotent_and_reversible(tmp_path, monkeypatch):
    from core.services.chat_crypto_rekey_plan import apply_sqlite_rekey, rollback_sqlite_rekey
    monkeypatch.delenv('JARVISX_ENCRYPTION_KEK', raising=False)
    conn, settings, users, pastes = _fixture(tmp_path)
    original = conn.execute('SELECT content FROM chat_messages').fetchone()[0]
    kwargs = dict(settings_file=settings, users_file=users, paste_dir=pastes, backend='headless')
    assert apply_sqlite_rekey(conn, operation_id='operation-1', **kwargs) == 1
    converted = conn.execute('SELECT content FROM chat_messages').fetchone()[0]
    assert converted.startswith('enc:v1:')
    assert encryption.decrypt(base64.b64decode(converted[7:]), b'l' * 32) == b'private'
    assert apply_sqlite_rekey(conn, operation_id='operation-1', **kwargs) == 1
    assert rollback_sqlite_rekey(conn, operation_id='operation-1') == 1
    assert conn.execute('SELECT content FROM chat_messages').fetchone()[0] == original


def test_journal_refuses_changed_row_and_leaves_everything_unchanged(tmp_path, monkeypatch):
    from core.services.chat_crypto_rekey_plan import apply_sqlite_rekey, rollback_sqlite_rekey
    monkeypatch.delenv('JARVISX_ENCRYPTION_KEK', raising=False)
    conn, settings, users, pastes = _fixture(tmp_path)
    apply_sqlite_rekey(conn, operation_id='operation-1', settings_file=settings, users_file=users, paste_dir=pastes, backend='headless')
    conn.execute("UPDATE chat_messages SET content='changed'")
    conn.commit()
    before = list(conn.iterdump())
    with pytest.raises(ValueError):
        rollback_sqlite_rekey(conn, operation_id='operation-1')
    assert list(conn.iterdump()) == before


def test_write_error_rolls_back_journal_and_data(tmp_path, monkeypatch):
    from core.services.chat_crypto_rekey_plan import apply_sqlite_rekey
    monkeypatch.delenv('JARVISX_ENCRYPTION_KEK', raising=False)
    conn, settings, users, pastes = _fixture(tmp_path)
    conn.execute("CREATE TRIGGER fail_migration BEFORE UPDATE ON chat_messages BEGIN SELECT RAISE(ABORT, 'no'); END")
    conn.commit()
    before = list(conn.iterdump())
    with pytest.raises(sqlite3.DatabaseError):
        apply_sqlite_rekey(conn, operation_id='operation-1', settings_file=settings, users_file=users, paste_dir=pastes, backend='headless')
    assert list(conn.iterdump()) == before


def test_plan_rejects_mixed_legacy_member_session(tmp_path, monkeypatch):
    from core.services.chat_crypto_rekey_plan import plan_sqlite_rekey
    monkeypatch.delenv('JARVISX_ENCRYPTION_KEK', raising=False)
    conn, settings, users, pastes = _fixture(tmp_path)
    registry = json.loads(users.read_text())
    registry['users'].append({'discord_id': 'other', 'name': 'Bob', 'role': 'member', 'workspace': 'other-ws'})
    users.write_text(json.dumps(registry))
    conn.execute("INSERT INTO chat_messages VALUES (2,'session','other','other-ws','historical','','')")
    conn.commit()
    with pytest.raises(ValueError):
        plan_sqlite_rekey(conn, settings_file=settings, users_file=users, paste_dir=pastes, backend='headless')


@pytest.mark.parametrize('bad', ['paste', 'os_keyring', 'alias', 'new_v2'])
def test_retry_revalidates_inputs_and_rejects_new_unsupported_data(tmp_path, monkeypatch, bad):
    from core.services.chat_crypto_rekey_plan import apply_sqlite_rekey
    monkeypatch.delenv('JARVISX_ENCRYPTION_KEK', raising=False)
    conn, settings, users, pastes = _fixture(tmp_path)
    kwargs = dict(settings_file=settings, users_file=users, paste_dir=pastes, backend='headless')
    apply_sqlite_rekey(conn, operation_id='operation-1', **kwargs)
    if bad == 'paste': (pastes / 'one.json').write_text('enc:v2:member:opaque')
    if bad == 'os_keyring': kwargs['backend'] = 'os'
    if bad == 'alias': users.write_text('{"users": []}')
    if bad == 'new_v2': conn.execute("CREATE TABLE elsewhere (value TEXT)"); conn.execute("INSERT INTO elsewhere VALUES ('enc:v2:member:opaque')"); conn.commit()
    with pytest.raises(ValueError):
        apply_sqlite_rekey(conn, operation_id='operation-1', **kwargs)


@pytest.mark.parametrize('journal_mode', ['DELETE', 'WAL'])
def test_process_crash_during_write_recovers_sqlite_transaction(tmp_path, monkeypatch, journal_mode):
    import subprocess
    import sys
    monkeypatch.delenv('JARVISX_ENCRYPTION_KEK', raising=False)
    source, settings, users, pastes = _fixture(tmp_path)
    db_path = tmp_path / 'database.sqlite'
    disk = sqlite3.connect(db_path)
    source.backup(disk)
    disk.execute(f'PRAGMA journal_mode={journal_mode}')
    disk.execute('CREATE TRIGGER crash_migration BEFORE UPDATE ON chat_messages BEGIN SELECT crash_now(); END')
    disk.commit()
    original = disk.execute('SELECT content FROM chat_messages').fetchone()[0]
    disk.close()
    code = '''import os, sqlite3, sys
from pathlib import Path
from core.services.chat_crypto_rekey_plan import apply_sqlite_rekey
c = sqlite3.connect(sys.argv[1])
c.create_function("crash_now", 0, lambda: os._exit(73))
apply_sqlite_rekey(c, operation_id="crash", settings_file=Path(sys.argv[2]), users_file=Path(sys.argv[3]), paste_dir=Path(sys.argv[4]), backend="headless")
'''
    result = subprocess.run([sys.executable, '-c', code, str(db_path), str(settings), str(users), str(pastes)])
    assert result.returncode == 73
    with sqlite3.connect(db_path) as recovered:
        assert recovered.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert recovered.execute('SELECT content FROM chat_messages').fetchone()[0] == original
        assert not recovered.execute("SELECT 1 FROM sqlite_master WHERE name='chat_rekey_journal'").fetchone()


def test_any_paste_file_blocks_incomplete_cross_store_rekey(tmp_path, monkeypatch):
    from core.services.chat_crypto_rekey_plan import plan_sqlite_rekey
    monkeypatch.delenv('JARVISX_ENCRYPTION_KEK', raising=False)
    conn, settings, users, pastes = _fixture(tmp_path)
    (pastes / 'encoded.json').write_text(r'{"text":"enc\u003av2\u003amember\u003aopaque"}')
    with pytest.raises(ValueError):
        plan_sqlite_rekey(conn, settings_file=settings, users_file=users, paste_dir=pastes, backend='headless')


def test_encoded_ciphertext_in_unsupported_sqlite_store_blocks_plan(tmp_path, monkeypatch):
    from core.services.chat_crypto_rekey_plan import plan_sqlite_rekey
    monkeypatch.delenv('JARVISX_ENCRYPTION_KEK', raising=False)
    conn, settings, users, pastes = _fixture(tmp_path)
    conn.execute('CREATE TABLE other (payload TEXT)')
    conn.execute('INSERT INTO other VALUES (?)', (r'{"x":"enc\u003av2\u003amember\u003adata"}',))
    conn.commit()
    with pytest.raises(ValueError):
        plan_sqlite_rekey(conn, settings_file=settings, users_file=users, paste_dir=pastes, backend='headless')


def test_dry_run_cli_returns_counts_without_data_or_writes(tmp_path, monkeypatch):
    import subprocess
    import sys
    monkeypatch.delenv('JARVISX_ENCRYPTION_KEK', raising=False)
    source, settings, users, pastes = _fixture(tmp_path)
    db_path = tmp_path / 'database.sqlite'
    with sqlite3.connect(db_path) as disk:
        source.backup(disk)
    before = db_path.read_bytes(), settings.read_bytes(), users.read_bytes()
    script = Path(__file__).resolve().parents[1] / 'scripts' / 'plan_chat_crypto_rekey.py'
    args = [sys.executable, str(script), '--db', str(db_path), '--settings', str(settings), '--users', str(users), '--paste-dir', str(pastes), '--backend', 'headless']
    first = subprocess.run(args, text=True, capture_output=True, check=True)
    second = subprocess.run(args, text=True, capture_output=True, check=True)
    assert first.stdout == second.stdout
    assert json.loads(first.stdout) == {'chat_message_cells': 1, 'safe_to_rollback': False}
    assert 'private' not in first.stdout and 'member' not in first.stdout
    assert (db_path.read_bytes(), settings.read_bytes(), users.read_bytes()) == before


def test_rollback_rejects_changed_session_owner(tmp_path, monkeypatch):
    from core.services.chat_crypto_rekey_plan import apply_sqlite_rekey, rollback_sqlite_rekey
    monkeypatch.delenv('JARVISX_ENCRYPTION_KEK', raising=False)
    conn, settings, users, pastes = _fixture(tmp_path)
    apply_sqlite_rekey(conn, operation_id='operation-1', settings_file=settings, users_file=users, paste_dir=pastes, backend='headless')
    conn.execute("UPDATE chat_sessions SET owner_user_id='other'")
    conn.commit()
    before = list(conn.iterdump())
    with pytest.raises(ValueError):
        rollback_sqlite_rekey(conn, operation_id='operation-1')
    assert list(conn.iterdump()) == before


def test_plan_rejects_v2_writes_enabled(tmp_path, monkeypatch):
    from core.services.chat_crypto_rekey_plan import plan_sqlite_rekey
    monkeypatch.delenv('JARVISX_ENCRYPTION_KEK', raising=False)
    conn, settings, users, pastes = _fixture(tmp_path)
    conn.execute("INSERT INTO runtime_state_kv VALUES ('chat_crypto_v2_write_pilot', 'true')")
    conn.commit()
    with pytest.raises(ValueError):
        plan_sqlite_rekey(conn, settings_file=settings, users_file=users, paste_dir=pastes, backend='headless')
