"""data_erasure: owner-block, soft vs hard, isolation, audit-beskyttelse."""
from __future__ import annotations

import sqlite3

import core.services.data_erasure as de


def _seed_db(path):
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE sessions (user_id TEXT, data TEXT)")
    conn.execute("CREATE TABLE notes (user_id TEXT, text TEXT)")
    conn.execute("CREATE TABLE user_audit_log (user_id TEXT, action TEXT)")  # beskyttet
    conn.execute("CREATE TABLE shared_cfg (key TEXT, val TEXT)")  # ingen user_id
    conn.executemany("INSERT INTO sessions VALUES (?,?)",
                     [("alice", "a1"), ("alice", "a2"), ("bob", "b1")])
    conn.executemany("INSERT INTO notes VALUES (?,?)", [("alice", "n"), ("bob", "n")])
    conn.execute("INSERT INTO user_audit_log VALUES ('alice','delete:hard')")
    conn.commit()
    conn.close()


def _patch_side_effects(monkeypatch, *, deleted: dict):
    # connectors + user_db + workspace + de fire lag-slettere mockes — vi tester
    # KUN orkestrering + sweep paa den syntetiske tmp-DB (ingen prod-adgang).
    import core.services.connectors as cx
    monkeypatch.setattr(cx, "list_for_user", lambda uid: [], raising=False)
    from core.identity import user_db
    monkeypatch.setattr(user_db, "delete_user",
                        lambda uid, *, mode, actor: deleted.__setitem__("call", (uid, mode)) or True)
    monkeypatch.setattr(de, "_wipe_workspace", lambda uid: True)
    from core.services import account_data_controls as controls
    for _layer in ("sessions", "senses", "brain", "identity"):
        monkeypatch.setitem(controls._DELETERS, _layer, lambda uid: {"layer": "x", "deleted": 0, "failed": 0})


def test_owner_cannot_self_erase():
    assert de.erase_user("")["error"] == "owner_cannot_self_erase"


def test_invalid_mode():
    assert de.erase_user("alice", mode="nuke")["error"] == "invalid_mode"


def test_soft_does_not_sweep_tables(tmp_path, monkeypatch):
    deleted: dict = {}
    _patch_side_effects(monkeypatch, deleted=deleted)
    db = tmp_path / "t.db"
    _seed_db(db)
    res = de.erase_user("alice", mode="soft", connect=lambda: sqlite3.connect(db))
    assert res["status"] == "ok" and res["mode"] == "soft"
    assert res["swept_tables"] == {}            # soft rører ikke tabeller
    assert deleted["call"] == ("alice", "soft")
    # alice's rækker er stadig der (soft = reversibel)
    conn = sqlite3.connect(db)
    assert conn.execute("SELECT COUNT(*) FROM sessions WHERE user_id='alice'").fetchone()[0] == 2


def test_hard_sweeps_only_target_and_spares_audit(tmp_path, monkeypatch):
    deleted: dict = {}
    _patch_side_effects(monkeypatch, deleted=deleted)
    db = tmp_path / "t.db"
    _seed_db(db)
    res = de.erase_user("alice", mode="hard", connect=lambda: sqlite3.connect(db))
    assert res["status"] == "ok" and res["mode"] == "hard"
    assert res["swept_tables"] == {"sessions": 2, "notes": 1}
    conn = sqlite3.connect(db)
    # alice væk fra data-tabeller
    assert conn.execute("SELECT COUNT(*) FROM sessions WHERE user_id='alice'").fetchone()[0] == 0
    # bob URØRT (isolation)
    assert conn.execute("SELECT COUNT(*) FROM sessions WHERE user_id='bob'").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM notes WHERE user_id='bob'").fetchone()[0] == 1
    # audit-tabel URØRT (lovkrav om sporbarhed)
    assert conn.execute("SELECT COUNT(*) FROM user_audit_log").fetchone()[0] == 1
    assert deleted["call"] == ("alice", "hard")


def test_unknown_key_backend_never_removes_canonical_account(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.runtime.db_core import connect
    from core.services import keyring_store
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='unknown-backend@example.test', name='A', password='password123')
    uid = user['user_id']
    assert user_db.delete_user(uid, mode='hard') is False
    assert user_db.get_user(uid) is not None
    with connect() as conn:
        row = conn.execute('SELECT status, reason FROM user_erasure_jobs WHERE user_id=?', (uid,)).fetchone()
    assert tuple(row) == ('blocked', 'key_backend_provenance_unknown')


def test_erase_hard_real_account_continues_through_data_layers_and_reports_only_the_key_gap(isolated_runtime, monkeypatch):
    """P1 (26/12-2026): før returnerede en rigtig konto straks key_backend_provenance_unknown UDEN at kalde delete_all.
    Nu fortsætter den gennem de eksisterende veje (endelig sletning); kun nøgle/konto-rækken er den rapporterede rest."""
    from core.identity import user_db
    from core.runtime.db_core import connect
    from core.services import account_data_controls, connectors, keyring_store
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    monkeypatch.setattr(connectors, 'list_for_user', lambda uid: [])
    user = user_db.create_user(email='pending@example.test', name='A', password='password123')
    calls = []
    real = account_data_controls.delete_all
    monkeypatch.setattr(account_data_controls, 'delete_all', lambda uid, **kw: calls.append((uid, kw)) or real(uid, **kw))
    result = de.erase_user(user['user_id'], mode='hard')
    assert calls == [(user['user_id'], {'final': True})]
    assert result['status'] == 'error' and result['error'] == 'key_backend_provenance_unknown'
    assert result['data_erased'] is True and result['workspace_wiped'] is True
    assert user_db.get_user(user['user_id']) is not None   # konto-rækken bevares (fail-closed nøgle-backend)
    with connect() as conn:
        assert conn.execute('SELECT status FROM user_erasure_jobs WHERE user_id=?', (user['user_id'],)).fetchone()[0] == 'blocked'
        # den frosne aliasmængde må ikke fejes af den generiske sletning (retry afhænger af den)
        assert conn.execute('SELECT COUNT(*) FROM user_erasure_aliases WHERE user_id=?', (user['user_id'],)).fetchone()[0] >= 1


def test_erase_hard_real_account_reports_cleanup_incomplete_when_a_layer_fails(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.services import account_data_controls, connectors, keyring_store
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    monkeypatch.setattr(connectors, 'list_for_user', lambda uid: [])
    uid = user_db.create_user(email='partial-layer@example.test', name='A', password='password123')['user_id']
    monkeypatch.setitem(account_data_controls._DELETERS, 'brain', lambda u: {'layer': 'brain', 'deleted': 0, 'failed': 1})
    result = de.erase_user(uid, mode='hard')
    assert result['status'] == 'error' and result['error'] == 'cleanup_incomplete'   # delvis sletning siger det stadig


def test_erasure_start_atomically_deactivates_account_and_rejects_real_bearer(isolated_runtime, monkeypatch):
    import pytest
    from core.identity import user_db
    from core.runtime import jarvisx_auth
    from core.runtime.db_core import connect
    from core.services import keyring_store
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='deactivate@example.test', name='A', password='password123')
    uid = user['user_id']
    token = jarvisx_auth.issue_token(user_id=uid, role='member')['token']
    assert jarvisx_auth.verify_token(token)['sub'] == uid
    assert user_db.delete_user(uid, mode='hard') is False
    with connect() as conn:
        row = conn.execute('SELECT u.deleted_at, j.status FROM users u JOIN user_erasure_jobs j ON j.user_id=u.user_id WHERE u.user_id=?', (uid,)).fetchone()
    assert row and row[0] and row[1] == 'blocked'
    with pytest.raises(jarvisx_auth.AuthError):
        jarvisx_auth.verify_token(token)
    assert user_db.verify_login('deactivate@example.test', 'password123') is None


def test_fresh_erasure_auth_lookup_does_not_commit_outer_pooled_transaction(isolated_runtime):
    from core.runtime.db_core import connect
    from core.services import user_erasure_jobs
    with connect() as conn:
        conn.execute('CREATE TABLE IF NOT EXISTS erasure_tx_test(v INTEGER)')
        conn.commit()
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('INSERT INTO erasure_tx_test VALUES (1)')
        assert user_erasure_jobs.account_blocked('no-such-user') is False
        assert conn.in_transaction
        conn.rollback()
        assert conn.execute('SELECT COUNT(*) FROM erasure_tx_test').fetchone()[0] == 0


def test_internal_erasure_retry_finds_tombstoned_canonical_account(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.runtime.db_core import connect
    from core.services import connectors, keyring_store
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    monkeypatch.setattr(connectors, 'list_for_user', lambda uid: [])
    user = user_db.create_user(email='retry@example.test', name='A', password='password123')
    uid = user['user_id']
    first = de.erase_user(uid, mode='hard')
    second = de.erase_user(uid, mode='hard')
    assert first['error'] == second['error'] == 'key_backend_provenance_unknown'
    row = user_db.db.get_user_row(uid)
    assert row and row['deleted_at']
    with connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM user_erasure_jobs WHERE user_id=?', (uid,)).fetchone()[0] == 1


def test_failed_job_write_rolls_back_canonical_tombstone(isolated_runtime, monkeypatch):
    import pytest
    from core.identity import user_db
    from core.runtime.db_core import connect
    from core.services import keyring_store
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='atomic@example.test', name='A', password='password123')
    with connect() as conn:
        conn.execute('CREATE TABLE user_erasure_jobs(user_id TEXT PRIMARY KEY, status TEXT, reason TEXT, updated_at TEXT DEFAULT CURRENT_TIMESTAMP)')
        conn.execute("CREATE TRIGGER reject_job BEFORE INSERT ON user_erasure_jobs BEGIN SELECT RAISE(ABORT, 'fixture'); END")
    with pytest.raises(sqlite3.IntegrityError):
        user_db.delete_user(user['user_id'], mode='hard')
    assert user_db.db.get_user_row(user['user_id'])['deleted_at'] is None


def test_generic_sweep_preserves_erasure_journal_for_retry(tmp_path):
    db = tmp_path / 'fixture.db'
    with sqlite3.connect(db) as conn:
        conn.executescript('''
        CREATE TABLE user_erasure_jobs (user_id TEXT PRIMARY KEY, status TEXT, reason TEXT);
        CREATE TABLE notes (user_id TEXT, value TEXT);
        INSERT INTO user_erasure_jobs VALUES ('alice', 'blocked', 'fixture');
        INSERT INTO notes VALUES ('alice', 'private');
        ''')
    assert de._sweep_user_tables('alice', connect=lambda: sqlite3.connect(db)) == {'notes': 1}
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT status FROM user_erasure_jobs WHERE user_id='alice'").fetchone() == ('blocked',)


def test_erasure_start_never_rolls_back_unrelated_outer_pooled_transaction(isolated_runtime, monkeypatch):
    import pytest
    from core.identity import user_db
    from core.runtime.db_core import connect
    from core.services import keyring_store, user_erasure_jobs
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='outer@example.test', name='A', password='password123')
    with connect() as conn:
        conn.execute('CREATE TABLE IF NOT EXISTS erasure_tx_test(v INTEGER)')
        conn.commit()
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('INSERT INTO erasure_tx_test VALUES (1)')
        with pytest.raises(sqlite3.OperationalError):
            user_erasure_jobs.block_for_unknown_keys(user['user_id'])
        assert conn.in_transaction
        assert conn.execute('SELECT COUNT(*) FROM erasure_tx_test').fetchone()[0] == 1
        conn.rollback()


def test_hard_delete_caller_preserves_active_outer_transaction(isolated_runtime, monkeypatch):
    import pytest
    from core.identity import user_db
    from core.runtime.db_core import connect
    from core.services import keyring_store
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    user = user_db.create_user(email='outercaller@example.test', name='A', password='password123')
    with connect() as conn:
        conn.execute('CREATE TABLE IF NOT EXISTS erasure_tx_test(v INTEGER)')
        conn.commit()
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('INSERT INTO erasure_tx_test VALUES (1)')
        with pytest.raises(sqlite3.OperationalError):
            user_db.delete_user(user['user_id'], mode='hard')
        assert conn.in_transaction
        assert conn.execute('SELECT COUNT(*) FROM erasure_tx_test').fetchone()[0] == 1
        conn.rollback()


def test_blocked_erasure_cleans_only_explicit_owner_rows_and_remains_unresolved(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.runtime.db_core import connect
    from core.services import connectors, keyring_store
    monkeypatch.setattr(connectors, 'list_for_user', lambda uid: [])
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    uid = user_db.create_user(email='partial-cleanup@example.test', name='A', password='pw')['user_id']
    from core.runtime.db_sensory import _ensure_sensory_memories_table
    from core.runtime.db_private_brain import _ensure_private_brain_records_table
    with connect() as conn:
        _ensure_sensory_memories_table(conn)
        _ensure_private_brain_records_table(conn)
        conn.execute("INSERT INTO sensory_memories(id,timestamp,modality,user_id,content) VALUES (?,?,?,?,?)", ('a', 'now', 'vision', uid, 'private'))
        conn.execute("INSERT INTO sensory_memories(id,timestamp,modality,user_id,content) VALUES (?,?,?,?,?)", ('b', 'now', 'vision', 'other', 'keep'))
        conn.execute("INSERT INTO private_brain_records(record_id,created_at,updated_at,user_id,summary) VALUES (?,?,?,?,?)", ('a', 'now', 'now', uid, 'private'))
        conn.execute("INSERT INTO private_brain_records(record_id,created_at,updated_at,user_id,summary) VALUES (?,?,?,?,?)", ('b', 'now', 'now', 'other', 'keep'))
    result = de.erase_user(uid, mode='hard')
    assert result['status'] == 'error' and result['error'] == 'key_backend_provenance_unknown'
    assert result['scoped_cleanup'] == {'sensory_memories': 1, 'private_brain_records': 1}
    with connect() as conn:
        assert conn.execute('SELECT user_id FROM sensory_memories').fetchall()[0][0] == 'other'
        assert conn.execute('SELECT user_id FROM private_brain_records').fetchall()[0][0] == 'other'
        assert conn.execute('SELECT status FROM user_erasure_jobs WHERE user_id=?', (uid,)).fetchone()[0] == 'blocked'
        assert conn.execute('SELECT deleted_at FROM users WHERE user_id=?', (uid,)).fetchone()[0]
    retry = de.erase_user(uid, mode='hard')
    assert retry['error'] == 'key_backend_provenance_unknown'
    assert retry['scoped_cleanup'] == {'sensory_memories': 0, 'private_brain_records': 0}


def test_blocked_erasure_cleanup_failure_rolls_back_both_stores_and_retries(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.runtime.db_core import connect
    from core.services import connectors
    monkeypatch.setattr(connectors, 'list_for_user', lambda uid: [])
    uid = user_db.create_user(email='partial-retry@example.test', name='A', password='pw')['user_id']
    from core.runtime.db_sensory import _ensure_sensory_memories_table
    from core.runtime.db_private_brain import _ensure_private_brain_records_table
    with connect() as conn:
        _ensure_sensory_memories_table(conn)
        _ensure_private_brain_records_table(conn)
        conn.execute("INSERT INTO sensory_memories(id,timestamp,modality,user_id,content) VALUES (?,?,?,?,?)", ('a', 'now', 'vision', uid, 'private'))
        conn.execute("INSERT INTO private_brain_records(record_id,created_at,updated_at,user_id,summary) VALUES (?,?,?,?,?)", ('a', 'now', 'now', uid, 'private'))
        conn.execute("CREATE TRIGGER reject_brain_cleanup BEFORE DELETE ON private_brain_records BEGIN SELECT RAISE(ABORT, 'fixture'); END")
    result = de.erase_user(uid, mode='hard')
    assert result['status'] == 'error' and result['error'] == 'cleanup_incomplete'
    with connect() as conn:
        assert conn.execute('SELECT count(*) FROM sensory_memories WHERE user_id=?', (uid,)).fetchone()[0] == 1
        assert conn.execute('SELECT count(*) FROM private_brain_records WHERE user_id=?', (uid,)).fetchone()[0] == 1
        assert tuple(conn.execute('SELECT status,reason FROM user_erasure_jobs WHERE user_id=?', (uid,)).fetchone()) == ('blocked', 'cleanup_incomplete')
        conn.execute('DROP TRIGGER reject_brain_cleanup')
    result = de.erase_user(uid, mode='hard')
    assert result['error'] == 'key_backend_provenance_unknown'
    assert result['scoped_cleanup'] == {'sensory_memories': 1, 'private_brain_records': 1}


def test_scoped_cleanup_retry_catches_table_created_after_previous_pass(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.runtime.db_core import connect
    from core.runtime.db_sensory import _ensure_sensory_memories_table
    from core.services import connectors
    monkeypatch.setattr(connectors, 'list_for_user', lambda uid: [])
    uid = user_db.create_user(email='legacy-recreate@example.test', name='A', password='pw')['user_id']
    assert de.erase_user(uid, mode='hard')['error'] == 'key_backend_provenance_unknown'
    # A store absent during the first pass had no table on which to install a fence.
    with connect() as conn:
        _ensure_sensory_memories_table(conn)
        conn.execute("INSERT INTO sensory_memories(id,timestamp,modality,user_id,content) VALUES (?,?,?,?,?)", ('late', 'now', 'vision', uid, 'late'))
    retry = de.erase_user(uid, mode='hard')
    assert retry['error'] == 'key_backend_provenance_unknown'
    assert retry['scoped_cleanup']['sensory_memories'] == 1
    with connect() as conn:
        assert conn.execute('SELECT count(*) FROM sensory_memories WHERE user_id=?', (uid,)).fetchone()[0] == 0


def test_scoped_cleanup_fences_old_sqlite_writer_for_blocked_owner(isolated_runtime, monkeypatch):
    import sqlite3
    import pytest
    from core.identity import user_db
    from core.runtime import db_core
    from core.runtime.db_core import connect
    from core.runtime.db_sensory import _ensure_sensory_memories_table
    from core.runtime.db_private_brain import _ensure_private_brain_records_table
    from core.services import connectors
    monkeypatch.setattr(connectors, 'list_for_user', lambda uid: [])
    uid = user_db.create_user(email='fenced-writer@example.test', name='A', password='pw')['user_id']
    with connect() as conn:
        _ensure_sensory_memories_table(conn)
        _ensure_private_brain_records_table(conn)
        conn.execute("INSERT INTO sensory_memories(id,timestamp,modality,user_id,content) VALUES (?,?,?,?,?)", ('other', 'now', 'vision', 'other', 'keep'))
    assert de.erase_user(uid, mode='hard')['error'] == 'key_backend_provenance_unknown'
    old = sqlite3.connect(str(db_core.DB_PATH))
    try:
        with pytest.raises(sqlite3.IntegrityError):
            old.execute("INSERT INTO sensory_memories(id,timestamp,modality,user_id,content) VALUES (?,?,?,?,?)", ('late', 'now', 'vision', uid, 'late'))
        with pytest.raises(sqlite3.IntegrityError):
            old.execute("UPDATE sensory_memories SET user_id=? WHERE id='other'", (uid,))
        old.rollback()
        old.execute("INSERT INTO private_brain_records(record_id,created_at,updated_at,user_id,summary) VALUES (?,?,?,?,?)", ('other', 'now', 'now', 'other', 'keep'))
        with pytest.raises(sqlite3.IntegrityError):
            old.execute("INSERT INTO private_brain_records(record_id,created_at,updated_at,user_id,summary) VALUES (?,?,?,?,?)", ('late', 'now', 'now', uid, 'late'))
    finally:
        old.close()


def test_scoped_cleanup_waits_for_preexisting_writer_and_removes_its_row(isolated_runtime, monkeypatch):
    import sqlite3
    import threading
    from core.identity import user_db
    from core.runtime import db_core
    from core.runtime.db_core import connect
    from core.runtime.db_sensory import _ensure_sensory_memories_table
    from core.services import user_erasure_jobs
    uid = user_db.create_user(email='racing-writer@example.test', name='A', password='pw')['user_id']
    with connect() as conn:
        _ensure_sensory_memories_table(conn)
    user_erasure_jobs.block_for_unknown_keys(uid)
    old = sqlite3.connect(str(db_core.DB_PATH))
    old.execute('BEGIN IMMEDIATE')
    old.execute("INSERT INTO sensory_memories(id,timestamp,modality,user_id,content) VALUES (?,?,?,?,?)", ('race', 'now', 'vision', uid, 'late'))
    outcome = []
    worker = threading.Thread(target=lambda: outcome.append(user_erasure_jobs.cleanup_explicit_owner_rows(uid)))
    worker.start()
    old.commit()
    old.close()
    worker.join(timeout=5)
    assert not worker.is_alive()
    assert outcome[0]['sensory_memories'] == 1
    with connect() as conn:
        assert conn.execute('SELECT count(*) FROM sensory_memories WHERE user_id=?', (uid,)).fetchone()[0] == 0


def test_old_process_writer_is_rejected_after_scoped_erasure_commit(isolated_runtime, monkeypatch):
    import subprocess
    import sys
    from core.identity import user_db
    from core.runtime import db_core
    from core.runtime.db_core import connect
    from core.runtime.db_sensory import _ensure_sensory_memories_table
    from core.services import connectors
    monkeypatch.setattr(connectors, 'list_for_user', lambda uid: [])
    uid = user_db.create_user(email='old-process@example.test', name='A', password='pw')['user_id']
    with connect() as conn:
        _ensure_sensory_memories_table(conn)
    assert de.erase_user(uid, mode='hard')['error'] == 'key_backend_provenance_unknown'
    script = '''
import sqlite3, sys
conn = sqlite3.connect(sys.argv[1])
try:
    conn.execute("INSERT INTO sensory_memories(id,timestamp,modality,user_id,content) VALUES (?,?,?,?,?)", ('old', 'now', 'vision', sys.argv[2], 'late'))
    conn.commit()
except sqlite3.IntegrityError:
    sys.exit(0)
sys.exit(1)
'''
    process = subprocess.run([sys.executable, '-c', script, str(db_core.DB_PATH), uid], capture_output=True, timeout=5)
    assert process.returncode == 0


def test_erasure_job_rejects_real_token_after_canonical_row_removed(isolated_runtime, monkeypatch):
    import pytest
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from core.identity import user_db
    from core.runtime import jarvisx_auth
    from core.runtime.db_core import connect
    from core.services import user_erasure_jobs
    uid = user_db.create_user(email='erased-token@example.test', name='A', password='pw')['user_id']
    token = jarvisx_auth.issue_token(user_id=uid, role='member')['token']
    monkeypatch.setattr(jarvisx_auth, 'auth_required', lambda: True)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    @app.get('/private-check')
    def private_check():
        return {'ok': True}
    client = TestClient(app)
    headers = {'Authorization': 'Bearer ' + token}
    assert client.get('/private-check', headers=headers).status_code == 200
    assert jarvisx_auth.verify_token(token)['sub'] == uid
    user_erasure_jobs.block_for_unknown_keys(uid)
    with connect() as conn:
        conn.execute('DELETE FROM users WHERE user_id=?', (uid,))
    with pytest.raises(jarvisx_auth.AuthError):
        jarvisx_auth.verify_token(token)
    assert client.get('/private-check', headers=headers).status_code == 401


def test_unstamped_deleted_user_token_is_indistinguishable_from_legacy_subject(isolated_runtime, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from core.identity import user_db
    from core.runtime import jarvisx_auth
    from core.runtime.db_core import connect
    uid = user_db.create_user(email='unstamped-token@example.test', name='A', password='pw')['user_id']
    token = jarvisx_auth.issue_token(user_id=uid, role='member')['token']
    assert jarvisx_auth.verify_token(token)['sub'] == uid
    with connect() as conn:
        conn.execute('DELETE FROM users WHERE user_id=?', (uid,))
    assert jarvisx_auth.verify_token(token)['sub'] == uid
    monkeypatch.setattr(jarvisx_auth, 'auth_required', lambda: True)
    app = FastAPI()
    app.middleware('http')(jarvisx_user_routing_middleware)
    @app.get('/private-check')
    def private_check():
        return {'ok': True}
    assert TestClient(app).get('/private-check', headers={'Authorization': 'Bearer ' + token}).status_code == 200


def test_renewal_refuses_erasure_job_even_after_canonical_row_removed(isolated_runtime):
    from core.identity import user_db
    from core.runtime import jarvisx_auth, token_renewal
    from core.runtime.db_core import connect
    from core.services import user_erasure_jobs
    uid = user_db.create_user(email='erased-renewal@example.test', name='A', password='pw')['user_id']
    token = jarvisx_auth.issue_token(user_id=uid, role='member')['token']
    assert token_renewal.renew(token)['ok'] is True
    user_erasure_jobs.block_for_unknown_keys(uid)
    with connect() as conn:
        conn.execute('DELETE FROM users WHERE user_id=?', (uid,))
    assert token_renewal.renew(token)['ok'] is False


def test_refresh_token_refuses_erasure_job_after_canonical_row_removed(isolated_runtime):
    import pytest
    from core.identity import user_db
    from core.runtime import refresh_tokens
    from core.runtime.db_core import connect
    from core.services import user_erasure_jobs
    uid = user_db.create_user(email='erased-refresh@example.test', name='A', password='pw')['user_id']
    token = refresh_tokens.issue_refresh_token(uid)
    assert refresh_tokens.verify_refresh_token(token) == uid
    user_erasure_jobs.block_for_unknown_keys(uid)
    with connect() as conn:
        conn.execute('DELETE FROM users WHERE user_id=?', (uid,))
    assert refresh_tokens.verify_refresh_token(token) is None
    assert refresh_tokens.rotate_refresh_token(token)['ok'] is False
    with pytest.raises(ValueError):
        refresh_tokens.issue_refresh_token(uid)


def test_refresh_rotation_fails_cleanly_if_erasure_begins_between_checks(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.runtime import refresh_tokens
    from core.services import user_erasure_jobs
    uid = user_db.create_user(email='refresh-race@example.test', name='A', password='pw')['user_id']
    token = refresh_tokens.issue_refresh_token(uid)
    checks = iter((False, True))
    monkeypatch.setattr(user_erasure_jobs, 'account_blocked', lambda user_id: next(checks))
    assert refresh_tokens.rotate_refresh_token(token)['ok'] is False


def test_issuing_bearer_for_erasure_job_is_refused(isolated_runtime):
    import pytest
    from core.identity import user_db
    from core.runtime import jarvisx_auth
    from core.services import user_erasure_jobs
    uid = user_db.create_user(email='erased-issue@example.test', name='A', password='pw')['user_id']
    user_erasure_jobs.block_for_unknown_keys(uid)
    with pytest.raises(ValueError):
        jarvisx_auth.issue_token(user_id=uid, role='member')


def test_renewal_fails_cleanly_if_erasure_begins_before_issuing(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.runtime import jarvisx_auth, token_renewal
    from core.services import user_erasure_jobs
    uid = user_db.create_user(email='renewal-race@example.test', name='A', password='pw')['user_id']
    token = jarvisx_auth.issue_token(user_id=uid, role='member')['token']
    checks = iter((False, True))
    monkeypatch.setattr(user_erasure_jobs, 'account_blocked', lambda user_id: next(checks))
    assert token_renewal.renew(token)['ok'] is False


def test_refresh_rotation_fails_if_erasure_begins_before_access_issuance(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.runtime import refresh_tokens
    from core.services import user_erasure_jobs
    uid = user_db.create_user(email='refresh-access-race@example.test', name='A', password='pw')['user_id']
    token = refresh_tokens.issue_refresh_token(uid)
    checks = iter((False, False, True))
    monkeypatch.setattr(user_erasure_jobs, 'account_blocked', lambda user_id: next(checks))
    assert refresh_tokens.rotate_refresh_token(token)['ok'] is False


def test_auth_and_refresh_fail_closed_when_erasure_state_is_unreadable(isolated_runtime, monkeypatch):
    import pytest
    import sqlite3
    from core.identity import user_db
    from core.runtime import jarvisx_auth, refresh_tokens, token_renewal
    from core.services import user_erasure_jobs
    uid = user_db.create_user(email='erasure-unavailable@example.test', name='A', password='pw')['user_id']
    bearer = jarvisx_auth.issue_token(user_id=uid, role='member')['token']
    refresh = refresh_tokens.issue_refresh_token(uid)
    def unavailable(user_id):
        raise sqlite3.OperationalError('unavailable')
    monkeypatch.setattr(user_erasure_jobs, 'account_blocked', unavailable)
    with pytest.raises(jarvisx_auth.AuthError):
        jarvisx_auth.verify_token(bearer)
    with pytest.raises(ValueError):
        jarvisx_auth.issue_token(user_id=uid, role='member')
    with pytest.raises(ValueError):
        refresh_tokens.issue_refresh_token(uid)
    assert refresh_tokens.verify_refresh_token(refresh) is None
    assert token_renewal.renew(bearer)['ok'] is False


def _log_raekke(conn, owner, row_id, old_bruger):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS inbox_owner_migration_log (id INTEGER PRIMARY KEY AUTOINCREMENT, migrering TEXT NOT NULL, "
        "plan_digest TEXT NOT NULL, forelder_digest TEXT NOT NULL, portion INTEGER NOT NULL, ts TEXT NOT NULL, owner TEXT NOT NULL, "
        "handling TEXT NOT NULL, row_id INTEGER NOT NULL, old_bruger_id TEXT NOT NULL, kildetype TEXT NOT NULL, kilde_id TEXT NOT NULL, "
        "survivor_row_id INTEGER NOT NULL, bekraeftelse TEXT NOT NULL DEFAULT '', row_json TEXT NOT NULL)")
    conn.execute(
        "INSERT INTO inbox_owner_migration_log (migrering, plan_digest, forelder_digest, portion, ts, owner, handling, row_id, "
        "old_bruger_id, kildetype, kilde_id, survivor_row_id, row_json) VALUES ('m','d','',1,'now',?,?,?,?,?,?,?,?)",
        (owner, "omskriv", row_id, old_bruger, "nexus", f"k{row_id}", row_id, '{"beskrivelse":"privat"}'))


def test_blocked_erasure_sletter_ejerens_migrationslog_men_ingen_andres(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.runtime.db_core import connect
    from core.services import connectors, keyring_store
    monkeypatch.setattr(connectors, 'list_for_user', lambda uid: [])
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    uid = user_db.create_user(email='logerase@example.test', name='A', password='pw')['user_id']
    other = user_db.create_user(email='logkeep@example.test', name='B', password='pw')['user_id']
    with connect() as conn:
        _log_raekke(conn, uid, 1, "1246415163603816499")      # logrækken bærer det LEGACY id; ejeren er det kanoniske
        _log_raekke(conn, uid, 2, uid)
        _log_raekke(conn, other, 3, "andens-legacy")
    result = de.erase_user(uid, mode='hard')
    assert result['error'] == 'key_backend_provenance_unknown'
    assert result['scoped_cleanup'] == {'sensory_memories': 0, 'private_brain_records': 0, 'inbox_owner_migration_log': 2}
    with connect() as conn:
        assert [r[0] for r in conn.execute('SELECT owner FROM inbox_owner_migration_log')] == [other]
    retry = de.erase_user(uid, mode='hard')
    assert retry['scoped_cleanup'] == {'sensory_memories': 0, 'private_brain_records': 0, 'inbox_owner_migration_log': 0}


def test_log_sletning_ruller_med_resten_tilbage_ved_fejl(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.runtime.db_core import connect
    from core.services import connectors, keyring_store
    monkeypatch.setattr(connectors, 'list_for_user', lambda uid: [])
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    uid = user_db.create_user(email='logrollback@example.test', name='A', password='pw')['user_id']
    with connect() as conn:
        _log_raekke(conn, uid, 1, uid)
        conn.execute("CREATE TRIGGER reject_log_delete BEFORE DELETE ON inbox_owner_migration_log BEGIN SELECT RAISE(ABORT,'fixture'); END")
    assert de.erase_user(uid, mode='hard')['error'] == 'cleanup_incomplete'
    with connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM inbox_owner_migration_log').fetchone()[0] == 1
        conn.execute('DROP TRIGGER reject_log_delete')
    assert de.erase_user(uid, mode='hard')['scoped_cleanup']['inbox_owner_migration_log'] == 1
