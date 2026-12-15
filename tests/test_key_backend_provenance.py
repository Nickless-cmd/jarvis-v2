import json
import sqlite3
import threading

import pytest

from core.services import key_backend_provenance as provenance


def test_new_headless_key_and_versioned_stamp_are_atomic_and_readable(isolated_runtime, monkeypatch):
    from core.runtime.db_core import connect
    from core.services import encryption
    kek = bytes(range(32))
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', kek.hex())
    key = provenance.create_headless_key('new-owner')
    with connect() as conn:
        row = conn.execute('SELECT backend, version, state FROM user_key_backend_provenance WHERE user_id=?', ('new-owner',)).fetchone()
        wrapped = json.loads(conn.execute('SELECT value_json FROM runtime_state_kv WHERE key=?', ('user_dek:new-owner',)).fetchone()[0])
    import base64
    assert tuple(row) == ('headless', 1, 'active')
    assert encryption.decrypt(base64.b64decode(wrapped), kek) == key
    with pytest.raises(provenance.ProvenanceError):
        provenance.create_headless_key('new-owner')


def test_legacy_or_failed_stamp_never_overwrites_existing_key(isolated_runtime, monkeypatch):
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', bytes(range(32)).hex())
    from core.runtime.db_core import connect
    with connect() as conn:
        conn.execute("INSERT INTO runtime_state_kv(key,value_json,updated_at) VALUES ('user_dek:legacy','\"existing\"','')")
    with pytest.raises(provenance.ProvenanceError):
        provenance.create_headless_key('legacy')
    with connect() as conn:
        assert conn.execute("SELECT value_json FROM runtime_state_kv WHERE key='user_dek:legacy'").fetchone()[0] == '"existing"'
        assert conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='user_key_backend_provenance'").fetchone() is None


def test_two_creators_cannot_return_different_keys(isolated_runtime, monkeypatch):
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', bytes(range(32)).hex())
    barrier = threading.Barrier(2)
    results = []
    def create():
        barrier.wait()
        try:
            results.append(provenance.create_headless_key('same-owner'))
        except provenance.ProvenanceError:
            results.append(None)
    threads = [threading.Thread(target=create) for _ in range(2)]
    for t in threads: t.start()
    for t in threads: t.join()
    assert sum(value is not None for value in results) == 1


def test_failed_stamp_rolls_back_new_key_and_retry_succeeds(isolated_runtime, monkeypatch):
    from core.runtime.db_core import connect
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', bytes(range(32)).hex())
    with connect() as conn:
        conn.executescript('''
        CREATE TABLE user_key_backend_provenance (user_id TEXT PRIMARY KEY, backend TEXT NOT NULL, version INTEGER NOT NULL, state TEXT NOT NULL, created_at TEXT NOT NULL, wrapped_digest TEXT NOT NULL);
        CREATE TRIGGER reject_stamp BEFORE INSERT ON user_key_backend_provenance BEGIN SELECT RAISE(ABORT, 'fixture'); END;
        ''')
    with pytest.raises(sqlite3.IntegrityError):
        provenance.create_headless_key('retry-owner')
    with connect() as conn:
        assert conn.execute("SELECT 1 FROM runtime_state_kv WHERE key='user_dek:retry-owner'").fetchone() is None
        assert conn.execute("SELECT 1 FROM user_key_backend_provenance WHERE user_id='retry-owner'").fetchone() is None
        conn.execute('DROP TRIGGER reject_stamp')
    assert len(provenance.create_headless_key('retry-owner')) == 32


def test_headless_erasure_is_idempotent_and_requires_matching_stamp(isolated_runtime, monkeypatch):
    from core.runtime.db_core import connect
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', bytes(range(32)).hex())
    provenance.create_headless_key('erasable-owner')
    assert provenance.erase_headless_key('erasable-owner') == 'deleted'
    assert provenance.erase_headless_key('erasable-owner') == 'already_absent'
    with connect() as conn:
        assert conn.execute("SELECT 1 FROM runtime_state_kv WHERE key='user_dek:erasable-owner'").fetchone() is None
        assert conn.execute("SELECT state FROM user_key_backend_provenance WHERE user_id='erasable-owner'").fetchone()[0] == 'erased'
    with pytest.raises(provenance.ProvenanceError):
        provenance.erase_headless_key('unknown-owner')


def test_failed_erasure_stamp_does_not_remove_key(isolated_runtime, monkeypatch):
    from core.runtime.db_core import connect
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', bytes(range(32)).hex())
    provenance.create_headless_key('erasure-retry')
    with connect() as conn:
        conn.execute("CREATE TRIGGER reject_erasure BEFORE UPDATE ON user_key_backend_provenance BEGIN SELECT RAISE(ABORT, 'fixture'); END")
    with pytest.raises(sqlite3.IntegrityError):
        provenance.erase_headless_key('erasure-retry')
    with connect() as conn:
        assert conn.execute("SELECT 1 FROM runtime_state_kv WHERE key='user_dek:erasure-retry'").fetchone()
        conn.execute('DROP TRIGGER reject_erasure')
    assert provenance.erase_headless_key('erasure-retry') == 'deleted'


def test_recreated_copy_after_erasure_is_not_reported_as_absent(isolated_runtime, monkeypatch):
    from core.runtime.db_core import connect
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', bytes(range(32)).hex())
    provenance.create_headless_key('recreated-owner')
    assert provenance.erase_headless_key('recreated-owner') == 'deleted'
    with pytest.raises(sqlite3.IntegrityError):
        with connect() as conn:
            conn.execute("INSERT INTO runtime_state_kv(key,value_json,updated_at) VALUES ('user_dek:recreated-owner','\"replacement\"','')")
    assert provenance.erase_headless_key('recreated-owner') == 'already_absent'


def test_process_crash_mid_creation_rolls_back_key_and_stamp(isolated_runtime, monkeypatch):
    import os
    import subprocess
    import sys
    from core.runtime.db_core import connect
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', bytes(range(32)).hex())
    code = r'''
import os, sqlite3
from core.services import key_backend_provenance as p
real_connect = sqlite3.connect
class Proxy:
    def __init__(self, conn): self.conn = conn
    def execute(self, sql, args=()):
        if sql.startswith('INSERT INTO user_key_backend_provenance'):
            os._exit(73)
        return self.conn.execute(sql, args)
    def __getattr__(self, name): return getattr(self.conn, name)
sqlite3.connect = lambda *a, **k: Proxy(real_connect(*a, **k))
p.create_headless_key('crashed-owner')
os._exit(74)
'''
    child = subprocess.run([sys.executable, '-c', code], env=os.environ.copy(), capture_output=True, timeout=10)
    assert child.returncode == 73, child.stderr.decode(errors='replace')
    with connect() as conn:
        assert conn.execute("SELECT 1 FROM runtime_state_kv WHERE key='user_dek:crashed-owner'").fetchone() is None
        table = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='user_key_backend_provenance'").fetchone()
        assert table is None or conn.execute("SELECT 1 FROM user_key_backend_provenance WHERE user_id='crashed-owner'").fetchone() is None
    assert len(provenance.create_headless_key('crashed-owner')) == 32


def test_old_worker_is_blocked_after_prototype_erasure(isolated_runtime, monkeypatch, tmp_path):
    import os
    import subprocess
    import sys
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', bytes(range(32)).hex())
    provenance.create_headless_key('legacy-worker-owner')
    assert provenance.erase_headless_key('legacy-worker-owner') == 'deleted'
    old = subprocess.run(['git', 'show', 'HEAD:core/services/keyring_store.py'], capture_output=True, check=True)
    old_file = tmp_path / 'old_keyring.py'
    old_file.write_bytes(old.stdout)
    code = r'''
import importlib.util, sys
spec = importlib.util.spec_from_file_location('legacy_keyring', sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module._keyring = lambda: None
assert len(module.get_user_key('legacy-worker-owner')) == 32
'''
    child = subprocess.run([sys.executable, '-c', code, str(old_file)], env=os.environ.copy(), capture_output=True, timeout=10)
    assert child.returncode != 0
    assert provenance.erase_headless_key('legacy-worker-owner') == 'already_absent'


def test_changed_wrapped_key_cannot_be_erased_under_old_stamp(isolated_runtime, monkeypatch):
    from core.runtime.db_core import connect
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', bytes(range(32)).hex())
    provenance.create_headless_key('changed-owner')
    with connect() as conn:
        conn.execute('DROP TRIGGER key_provenance_update_guard')
        conn.execute("UPDATE runtime_state_kv SET value_json='\"changed\"' WHERE key='user_dek:changed-owner'")
    with pytest.raises(provenance.ProvenanceError, match='fence unavailable'):
        provenance.erase_headless_key('changed-owner')
    with connect() as conn:
        assert conn.execute("SELECT value_json FROM runtime_state_kv WHERE key='user_dek:changed-owner'").fetchone()[0] == '"changed"'


def test_old_worker_cannot_recreate_key_after_fenced_erasure(isolated_runtime, monkeypatch, tmp_path):
    import os
    import subprocess
    import sys
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', bytes(range(32)).hex())
    provenance.create_headless_key('fenced-owner')
    assert provenance.erase_headless_key('fenced-owner') == 'deleted'
    old = subprocess.run(['git', 'show', 'HEAD:core/services/keyring_store.py'], capture_output=True, check=True)
    old_file = tmp_path / 'old_keyring.py'
    old_file.write_bytes(old.stdout)
    code = r'''
import importlib.util, sys
spec = importlib.util.spec_from_file_location('legacy_keyring', sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module._keyring = lambda: None
module.get_user_key('fenced-owner')
'''
    child = subprocess.run([sys.executable, '-c', code, str(old_file)], env=os.environ.copy(), capture_output=True, timeout=10)
    assert child.returncode != 0
    assert provenance.erase_headless_key('fenced-owner') == 'already_absent'


def test_fence_blocks_all_key_mutations_and_stamp_removal_but_not_other_users(isolated_runtime, monkeypatch):
    from core.runtime.db_core import connect
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', bytes(range(32)).hex())
    provenance.create_headless_key('protected-owner')
    attempts = [
        ("UPDATE runtime_state_kv SET key='ordinary-key' WHERE key='user_dek:protected-owner'", ()),
        ("DELETE FROM runtime_state_kv WHERE key='user_dek:protected-owner'", ()),
        ("INSERT OR REPLACE INTO runtime_state_kv VALUES ('user_dek:protected-owner','x','')", ()),
        ("DELETE FROM user_key_backend_provenance WHERE user_id='protected-owner'", ()),
        ("UPDATE user_key_backend_provenance SET state='erased' WHERE user_id='protected-owner'", ()),
    ]
    for sql, args in attempts:
        with pytest.raises(sqlite3.IntegrityError):
            with connect() as conn:
                conn.execute(sql, args)
    with connect() as conn:
        conn.execute("INSERT INTO runtime_state_kv VALUES ('user_dek:unrelated','\"test\"','')")
        conn.execute("UPDATE runtime_state_kv SET value_json='\"changed\"' WHERE key='user_dek:unrelated'")
        assert conn.execute("SELECT value_json FROM runtime_state_kv WHERE key='user_dek:unrelated'").fetchone()[0] == '"changed"'


def test_process_crash_during_erasure_restores_key_and_writer_fence(isolated_runtime, monkeypatch):
    import os
    import subprocess
    import sys
    from core.runtime.db_core import connect
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', bytes(range(32)).hex())
    provenance.create_headless_key('crash-erasure-owner')
    code = r'''
import os, sqlite3
from core.services import key_backend_provenance as p
real_connect = sqlite3.connect
class Proxy:
    def __init__(self, conn): self.conn = conn
    def execute(self, sql, args=()):
        if sql.startswith('UPDATE user_key_backend_provenance SET state='):
            os._exit(73)
        return self.conn.execute(sql, args)
    def __getattr__(self, name): return getattr(self.conn, name)
sqlite3.connect = lambda *a, **k: Proxy(real_connect(*a, **k))
p.erase_headless_key('crash-erasure-owner')
os._exit(74)
'''
    child = subprocess.run([sys.executable, '-c', code], env=os.environ.copy(), capture_output=True, timeout=10)
    assert child.returncode == 73, child.stderr.decode(errors='replace')
    with connect() as conn:
        assert conn.execute("SELECT 1 FROM runtime_state_kv WHERE key='user_dek:crash-erasure-owner'").fetchone()
        assert conn.execute("SELECT state FROM user_key_backend_provenance WHERE user_id='crash-erasure-owner'").fetchone()[0] == 'active'
    with pytest.raises(sqlite3.IntegrityError):
        with connect() as conn:
            conn.execute("DELETE FROM runtime_state_kv WHERE key='user_dek:crash-erasure-owner'")
    assert provenance.erase_headless_key('crash-erasure-owner') == 'deleted'


def test_old_worker_waiting_during_fenced_erasure_is_rejected_after_commit(isolated_runtime, monkeypatch, tmp_path):
    import os
    import subprocess
    import sys
    import time
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', bytes(range(32)).hex())
    provenance.create_headless_key('concurrent-owner')
    dropped = threading.Event()
    proceed = threading.Event()
    real_remove = provenance._remove_fence
    def pause_after_drop(conn):
        real_remove(conn)
        dropped.set()
        assert proceed.wait(10)
    monkeypatch.setattr(provenance, '_remove_fence', pause_after_drop)
    results = []
    worker = threading.Thread(target=lambda: results.append(provenance.erase_headless_key('concurrent-owner')))
    worker.start()
    child = None
    try:
        assert dropped.wait(5)
        old = subprocess.run(['git', 'show', 'HEAD:core/services/keyring_store.py'], capture_output=True, check=True)
        old_file = tmp_path / 'old_keyring.py'
        old_file.write_bytes(old.stdout)
        code = r'''
import importlib.util, sys
spec = importlib.util.spec_from_file_location('legacy_keyring', sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module._keyring = lambda: None
# Simulate a stale cached miss observed by an older process.
import core.runtime.db as db
db.get_runtime_state_value = lambda key, default='': default
module.get_user_key('concurrent-owner')
'''
        child = subprocess.Popen([sys.executable, '-c', code, str(old_file)], env=os.environ.copy(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        time.sleep(0.3)
        assert child.poll() is None
        proceed.set()
        worker.join(timeout=10)
        assert not worker.is_alive() and results == ['deleted']
        _, stderr = child.communicate(timeout=10)
        assert child.returncode != 0 and b'protected key' in stderr
        assert provenance.erase_headless_key('concurrent-owner') == 'already_absent'
    finally:
        proceed.set()
        worker.join(timeout=10)
        if child is not None and child.poll() is None:
            child.kill()
            child.wait()


def test_old_worker_can_read_precommit_key_while_erasure_holds_write_lock(isolated_runtime, monkeypatch, tmp_path):
    import os
    import subprocess
    import sys
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', bytes(range(32)).hex())
    original_key = provenance.create_headless_key('wal-reader-owner')
    paused, resume = threading.Event(), threading.Event()
    remove = provenance._remove_fence
    def pause(conn):
        remove(conn)
        paused.set()
        assert resume.wait(10)
    monkeypatch.setattr(provenance, '_remove_fence', pause)
    outcome = []
    worker = threading.Thread(target=lambda: outcome.append(provenance.erase_headless_key('wal-reader-owner')))
    worker.start()
    try:
        assert paused.wait(5)
        old = subprocess.run(['git', 'show', 'HEAD:core/services/keyring_store.py'], capture_output=True, check=True)
        old_file = tmp_path / 'old_keyring.py'
        old_file.write_bytes(old.stdout)
        code = r'''
import hashlib, importlib.util, sys
spec = importlib.util.spec_from_file_location('legacy_keyring', sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module._keyring = lambda: None
print(hashlib.sha256(module.get_user_key('wal-reader-owner')).hexdigest())
'''
        child = subprocess.run([sys.executable, '-c', code, str(old_file)], env=os.environ.copy(), capture_output=True, timeout=5, text=True)
        import hashlib
        assert child.returncode == 0 and child.stdout.strip() == hashlib.sha256(original_key).hexdigest(), child.stderr
    finally:
        resume.set()
        worker.join(timeout=10)
    assert outcome == ['deleted']


def test_fence_rejects_replace_of_existing_stamp(isolated_runtime, monkeypatch):
    from core.runtime.db_core import connect
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', bytes(range(32)).hex())
    provenance.create_headless_key('stamp-owner')
    with pytest.raises(sqlite3.IntegrityError):
        with connect() as conn:
            conn.execute("INSERT OR REPLACE INTO user_key_backend_provenance VALUES ('stamp-owner','headless',1,'erased','x','forged')")


def test_fence_uses_indexed_owner_lookup_for_new_stamps(isolated_runtime, monkeypatch):
    from core.runtime.db_core import connect
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', bytes(range(32)).hex())
    provenance.create_headless_key('existing-owner')
    with connect() as conn:
        plan = conn.execute("EXPLAIN QUERY PLAN SELECT 1 FROM user_key_backend_provenance p WHERE p.user_id=substr(?,10)", ('user_dek:existing-owner',)).fetchall()
        assert any('SEARCH' in row[3] and 'INDEX' in row[3] for row in plan)
        triggers = dict(conn.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' AND name LIKE 'key_provenance_%_guard'").fetchall())
        assert 'p.user_id=substr(NEW.key,10)' in triggers['key_provenance_insert_guard']
        conn.execute("INSERT INTO runtime_state_kv VALUES ('unrelated','x','')")
    with pytest.raises(sqlite3.IntegrityError):
        with connect() as conn:
            conn.execute("DELETE FROM runtime_state_kv WHERE key='user_dek:existing-owner'")


def test_legacy_fence_is_migrated_atomically_on_next_creation(isolated_runtime, monkeypatch):
    from core.runtime.db_core import connect
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', bytes(range(32)).hex())
    provenance.create_headless_key('first-owner')
    with connect() as conn:
        for op, predicate in [('insert', "NEW.key='user_dek:' || p.user_id"), ('update', "OLD.key='user_dek:' || p.user_id OR NEW.key='user_dek:' || p.user_id"), ('delete', "OLD.key='user_dek:' || p.user_id")]:
            conn.execute(f'DROP TRIGGER key_provenance_{op}_guard')
            conn.execute(f"CREATE TRIGGER key_provenance_{op}_guard BEFORE {op.upper()} ON runtime_state_kv WHEN EXISTS (SELECT 1 FROM user_key_backend_provenance p WHERE {predicate}) BEGIN SELECT RAISE(ABORT, 'protected key'); END")
    provenance.create_headless_key('second-owner')
    with connect() as conn:
        sql = conn.execute("SELECT sql FROM sqlite_master WHERE name='key_provenance_insert_guard'").fetchone()[0]
        assert 'p.user_id=substr(NEW.key,10)' in sql
    with pytest.raises(sqlite3.IntegrityError):
        with connect() as conn:
            conn.execute("DELETE FROM runtime_state_kv WHERE key='user_dek:first-owner'")


def test_failed_legacy_fence_migration_rolls_back_old_guards(isolated_runtime, monkeypatch):
    from core.runtime.db_core import connect
    monkeypatch.setenv('JARVISX_ENCRYPTION_KEK', bytes(range(32)).hex())
    provenance.create_headless_key('migration-owner')
    with connect() as conn:
        for name, sql in provenance._LEGACY_TRIGGERS.items():
            conn.execute(f'DROP TRIGGER {name}')
            conn.execute(sql)
    def interrupted(conn):
        raise RuntimeError('simulated interruption')
    monkeypatch.setattr(provenance, '_install_fence', interrupted)
    with pytest.raises(RuntimeError, match='simulated interruption'):
        provenance.create_headless_key('new-owner')
    with connect() as conn:
        restored = dict(conn.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' AND name LIKE 'key_provenance_%_guard'").fetchall())
        assert restored == provenance._LEGACY_TRIGGERS
        assert not conn.execute("SELECT 1 FROM runtime_state_kv WHERE key='user_dek:new-owner'").fetchone()
    with pytest.raises(sqlite3.IntegrityError):
        with connect() as conn:
            conn.execute("DELETE FROM runtime_state_kv WHERE key='user_dek:migration-owner'")
