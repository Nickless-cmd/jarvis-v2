import json
import sqlite3
import sys

from core.services import discord_dm_preflight


def test_preflight_is_read_only_scoped_and_never_grants_activation(tmp_path):
    db = tmp_path / 'fixture.db'
    with sqlite3.connect(db) as conn:
        conn.executescript('''
        CREATE TABLE chat_sessions(session_id TEXT, owner_user_id TEXT, discord_dm_binding TEXT);
        CREATE TABLE channel_attachments(attachment_id TEXT, session_id TEXT, local_path TEXT, source_url TEXT);
        INSERT INTO chat_sessions VALUES ('chat-abc', 'alice', 'binding');
        INSERT INTO chat_sessions VALUES ('chat-other', 'bob', 'other');
        INSERT INTO chat_sessions VALUES ('chat-legacy', '', '');
        INSERT INTO channel_attachments VALUES ('one', 'chat-abc', '/private/path', 'https://x/?secret=sentinel');
        INSERT INTO channel_attachments VALUES ('two', 'chat-other', '/private/path', '');
        ''')
    uploads = tmp_path / 'uploads'
    folder = uploads / 'chat-abc'
    folder.mkdir(parents=True)
    (folder / 'orphan').write_text('private sentinel')
    (folder / 'link').symlink_to(tmp_path / 'outside')
    before = db.read_bytes()
    result = discord_dm_preflight.inspect(db, uploads, owner='alice', session='chat-abc')
    assert result['status'] == 'blocked'
    assert result['reason'] == 'os_writer_fence_not_verified'
    assert result['session_metadata_rows'] == 1
    assert result['shared_path_rows'] == 1
    assert result['file_entries'] == 2
    assert result['symlink_entries'] == 1
    assert 'sentinel' not in json.dumps(result) and '/private/path' not in json.dumps(result)
    assert db.read_bytes() == before and (folder / 'orphan').read_text() == 'private sentinel'
    for owner, session in [('bob', 'chat-abc'), ('alice', 'chat-legacy'), ('alice', 'missing'), ('alice', '../x')]:
        denied = discord_dm_preflight.inspect(db, uploads, owner=owner, session=session)
        assert denied == {'status': 'blocked', 'reason': 'scope_unverified'}


def test_preflight_fails_closed_for_missing_or_symlinked_storage_and_missing_database(tmp_path):
    db = tmp_path / 'fixture.db'
    with sqlite3.connect(db) as conn:
        conn.executescript("CREATE TABLE chat_sessions(session_id TEXT, owner_user_id TEXT, discord_dm_binding TEXT); CREATE TABLE channel_attachments(attachment_id TEXT, session_id TEXT, local_path TEXT, source_url TEXT); INSERT INTO chat_sessions VALUES('chat-abc','alice','x');")
    root = tmp_path / 'uploads'
    root.mkdir()
    assert discord_dm_preflight.inspect(db, root, owner='alice', session='chat-abc')['reason'] == 'storage_unavailable'
    (root / 'chat-abc').symlink_to(tmp_path)
    assert discord_dm_preflight.inspect(db, root, owner='alice', session='chat-abc')['reason'] == 'storage_unavailable'
    assert discord_dm_preflight.inspect(tmp_path / 'missing', root, owner='alice', session='chat-abc')['reason'] == 'database_unavailable'


def test_service_example_is_inert_and_parses(tmp_path):
    import shutil
    import subprocess
    import pytest
    from pathlib import Path
    analyzer = shutil.which('systemd-analyze')
    if not analyzer:
        pytest.skip('systemd-analyze unavailable')
    source = Path('scripts/service-examples/jarvis-discord-ingestion-isolation.service.example')
    unit = tmp_path / 'jarvis-discord-ingestion-isolation.service'
    unit.write_text(source.read_text())
    result = subprocess.run([analyzer, 'verify', str(unit)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert 'ExecStart=/usr/bin/false' in unit.read_text()


def test_separate_uid_mode_does_not_protect_user_owned_parent(tmp_path):
    import os
    import shutil
    import subprocess
    import pytest
    unshare = shutil.which('unshare')
    if not unshare:
        pytest.skip('user namespaces unavailable')
    directory = tmp_path / 'scope'
    script = 'import os,sys; p=sys.argv[1]; os.mkdir(p); os.chown(p,1,1); os.chmod(p,0o700)'
    result = subprocess.run([unshare, '--user', '--map-root-user', '--map-auto', sys.executable, '-c', script, str(directory)], capture_output=True, text=True)
    if result.returncode:
        pytest.skip('subordinate UID mappings unavailable: ' + result.stderr[:200])
    try:
        with pytest.raises(PermissionError):
            list(directory.iterdir())
        # Owning the parent still permits renaming the supposedly isolated tree.
        renamed = tmp_path / 'renamed'
        directory.rename(renamed)
        assert renamed.exists()
        directory = renamed
    finally:
        result = subprocess.run([unshare, '--user', '--map-root-user', '--map-auto', sys.executable, '-c', 'import os,sys; os.rmdir(sys.argv[1])', str(directory)], capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
