import json
import sqlite3
import subprocess
import sys
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'audit_chat_crypto_v2.py'


def test_audit_counts_database_and_paste_without_printing_secrets(tmp_path):
    db_path = tmp_path / 'state.db'
    with sqlite3.connect(db_path) as conn:
        conn.execute('CREATE TABLE chat_messages (content TEXT, content_json TEXT)')
        conn.execute('INSERT INTO chat_messages VALUES (?, ?)', ('enc:v2:member:opaque', '{"x":"enc:v2:member:secret"}'))
    paste_dir = tmp_path / 'pastes'
    paste_dir.mkdir()
    (paste_dir / 'private.json').write_text('{"text":"enc:v2:member:secret"}')
    result = subprocess.run([sys.executable, str(SCRIPT), '--db', str(db_path), '--paste-dir', str(paste_dir)],
                            capture_output=True, text=True, check=True)
    report = json.loads(result.stdout)
    assert report['database_matches'] == 2
    assert report['paste_files_with_matches'] == 1
    assert 'secret' not in result.stdout and 'member' not in result.stdout
    assert report['safe_to_rollback'] is False


def test_audit_fails_if_database_or_paste_directory_unavailable(tmp_path):
    result = subprocess.run([sys.executable, str(SCRIPT), '--db', str(tmp_path / 'missing.db'),
                             '--paste-dir', str(tmp_path / 'missing')], capture_output=True, text=True)
    assert result.returncode != 0
    assert not (tmp_path / 'missing.db').exists()


def test_audit_rejects_symlink_in_paste_tree(tmp_path):
    db_path = tmp_path / 'state.db'
    with sqlite3.connect(db_path) as conn:
        conn.execute('CREATE TABLE chat_messages (content TEXT)')
    paste_dir = tmp_path / 'pastes'
    paste_dir.mkdir()
    (paste_dir / 'linked').symlink_to(tmp_path / 'other')
    result = subprocess.run([sys.executable, str(SCRIPT), '--db', str(db_path), '--paste-dir', str(paste_dir)],
                            capture_output=True, text=True)
    assert result.returncode != 0


def test_audit_groups_known_stores_and_counts_unknown_without_mutation(tmp_path):
    db_path = tmp_path / 'state.db'
    with sqlite3.connect(db_path) as conn:
        for table in ('chat_messages', 'chat_sessions', 'session_events', 'visible_runs', 'visible_work_notes', 'unexpected'):
            conn.execute(f'CREATE TABLE {table} (value TEXT)')
            conn.execute(f'INSERT INTO {table} VALUES (?)', ('enc:v2:member:opaque',))
    paste_dir = tmp_path / 'pastes'
    paste_dir.mkdir()
    (paste_dir / 'private.json').write_text('{"text":"enc:v2:member:opaque"}')
    before_db = db_path.read_bytes()
    before_paste = (paste_dir / 'private.json').read_bytes()
    command = [sys.executable, str(SCRIPT), '--db', str(db_path), '--paste-dir', str(paste_dir)]
    first = subprocess.run(command, capture_output=True, text=True, check=True)
    second = subprocess.run(command, capture_output=True, text=True, check=True)
    assert first.stdout == second.stdout
    report = json.loads(first.stdout)
    assert report['database_by_store'] == {'chat_messages': 1, 'chat_sessions': 1, 'session_events': 1,
                                            'visible_runs': 1, 'visible_work_notes': 1, 'other': 1}
    assert report['safe_to_rollback'] is False
    assert db_path.read_bytes() == before_db
    assert (paste_dir / 'private.json').read_bytes() == before_paste
