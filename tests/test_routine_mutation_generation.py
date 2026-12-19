"""Generation evidence for a future approval-bound SQLite mutation; no dispatch."""

import pytest


def test_generation_observes_legacy_writers_aba_and_recreation(isolated_runtime, monkeypatch):
    from core.runtime import db_core, db_routines
    from core.services import keyring_store, routine_mutation_generation as generation
    monkeypatch.setattr(keyring_store, 'get_user_key', lambda owner: b'x' * 32)
    routine = db_routines.create_routine(owner_user_id='owner', access_scope='user_private', name='A',
        instruction=b'private', capability_scope='chat', trigger_kind='manual', trigger_config={},
        permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
        workspace_name='workspace')
    rid = routine['routine_id']
    generation.install()
    with db_core.connect() as conn:
        initial = generation.current(conn, rid)
        conn.execute("UPDATE routines SET status='paused' WHERE routine_id=?", (rid,))
        conn.execute("UPDATE routines SET status='active' WHERE routine_id=?", (rid,))
        assert generation.current(conn, rid) == initial + 2
        conn.execute('CREATE TEMP TABLE saved AS SELECT * FROM routines WHERE routine_id=?', (rid,))
        conn.execute('DELETE FROM routines WHERE routine_id=?', (rid,))
        conn.execute('INSERT INTO routines SELECT * FROM saved')
        assert generation.current(conn, rid) == initial + 4
    generation.install()
    with db_core.connect() as conn:
        assert generation.current(conn, rid) == initial + 4
        conn.execute('DROP TRIGGER routine_mutation_generation_update')
        with pytest.raises(RuntimeError):
            generation.current(conn, rid)
    with pytest.raises(RuntimeError):
        generation.install()


def test_generation_rolls_back_with_mutation_and_observes_competing_writer(isolated_runtime, monkeypatch):
    import concurrent.futures
    from core.runtime import db_core, db_routines
    from core.services import keyring_store, routine_mutation_generation as generation
    monkeypatch.setattr(keyring_store, 'get_user_key', lambda owner: b'x' * 32)
    routine = db_routines.create_routine(owner_user_id='owner', access_scope='user_private', name='A',
        instruction=b'private', capability_scope='chat', trigger_kind='manual', trigger_config={},
        permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
        workspace_name='workspace')
    rid = routine['routine_id']
    generation.install()
    with db_core.connect() as conn:
        start = generation.current(conn, rid)
        conn.execute('BEGIN IMMEDIATE')
        conn.execute("UPDATE routines SET status='paused' WHERE routine_id=?", (rid,))
        assert generation.current(conn, rid) == start + 1
        conn.rollback()
        assert generation.current(conn, rid) == start
    def write(_):
        with db_core.connect() as conn:
            conn.execute('PRAGMA busy_timeout=5000')
            conn.execute("UPDATE routines SET updated_at=updated_at WHERE routine_id=?", (rid,))
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(write, range(40)))
    with db_core.connect() as conn:
        assert generation.current(conn, rid) == start + 40


def test_generation_can_support_atomic_cas_across_two_sqlite_writers(isolated_runtime, monkeypatch):
    import concurrent.futures
    from core.runtime import db_core, db_routines
    from core.services import keyring_store, routine_mutation_generation as generation
    monkeypatch.setattr(keyring_store, 'get_user_key', lambda owner: b'x' * 32)
    routine = db_routines.create_routine(owner_user_id='owner', access_scope='user_private', name='A',
        instruction=b'private', capability_scope='chat', trigger_kind='manual', trigger_config={},
        permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
        workspace_name='workspace')
    rid = routine['routine_id']
    generation.install()
    with db_core.connect() as conn:
        expected = generation.current(conn, rid)
    def candidate(_):
        with db_core.connect() as conn:
            conn.execute('PRAGMA busy_timeout=5000')
            conn.execute('BEGIN IMMEDIATE')
            if generation.current(conn, rid) != expected:
                return False
            return conn.execute("UPDATE routines SET status='paused' WHERE routine_id=? AND status='active'", (rid,)).rowcount == 1
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        winners = list(pool.map(candidate, range(2)))
    assert sorted(winners) == [False, True]
    with db_core.connect() as conn:
        assert generation.current(conn, rid) == expected + 1
        assert conn.execute('SELECT status FROM routines WHERE routine_id=?', (rid,)).fetchone()[0] == 'paused'
