from core.services import key_erasure_inventory


def test_inventory_reads_both_backends_without_creating_keys(isolated_runtime, monkeypatch):
    from core.runtime.db_core import connect
    from core.services import keyring_store
    uid = 'inventory-test-user'
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    keyring_store.get_user_key(uid)
    class OS:
        def get_password(self, service, user): return 'existing-os-key'
    monkeypatch.setattr(keyring_store, '_keyring', lambda: OS())
    with connect() as conn:
        before = conn.execute('SELECT key,value_json FROM runtime_state_kv ORDER BY key').fetchall()
    result = key_erasure_inventory.inspect(uid)
    with connect() as conn:
        after = conn.execute('SELECT key,value_json FROM runtime_state_kv ORDER BY key').fetchall()
    assert result == {'headless': 'present', 'current_os': 'present', 'history': 'unknown'}
    assert [tuple(x) for x in before] == [tuple(x) for x in after]


def test_inventory_does_not_confuse_unavailable_and_absent(isolated_runtime, monkeypatch):
    from core.services import keyring_store
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    result = key_erasure_inventory.inspect('missing-user')
    assert result == {'headless': 'absent', 'current_os': 'unavailable', 'history': 'unknown'}
    class OS:
        def get_password(self, service, user): return None
    monkeypatch.setattr(keyring_store, '_keyring', lambda: OS())
    assert key_erasure_inventory.inspect('missing-user') == {'headless': 'absent', 'current_os': 'absent', 'history': 'unknown'}


def test_inventory_reports_corrupt_database_value_and_os_error_as_unavailable(isolated_runtime, monkeypatch):
    from core.runtime.db_core import connect
    from core.services import keyring_store
    with connect() as conn:
        conn.execute("INSERT INTO runtime_state_kv(key,value_json,updated_at) VALUES ('user_dek:corrupt','invalid-json','')")
    class OS:
        def get_password(self, service, user): raise OSError('private backend detail')
    monkeypatch.setattr(keyring_store, '_keyring', lambda: OS())
    assert key_erasure_inventory.inspect('corrupt') == {'headless': 'unavailable', 'current_os': 'unavailable', 'history': 'unknown'}


def test_inventory_does_not_commit_outer_pooled_transaction(isolated_runtime, monkeypatch):
    from core.runtime.db_core import connect
    from core.services import keyring_store
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    with connect() as conn:
        conn.execute('CREATE TABLE IF NOT EXISTS key_inventory_transaction_test (v INTEGER)')
        conn.commit()
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('INSERT INTO key_inventory_transaction_test VALUES (1)')
        assert key_erasure_inventory.inspect('not-a-user')['history'] == 'unknown'
        assert conn.in_transaction
        conn.rollback()
        assert conn.execute('SELECT COUNT(*) FROM key_inventory_transaction_test').fetchone()[0] == 0


def test_unresponsive_os_backend_does_not_spawn_unbounded_lookup_threads(isolated_runtime, monkeypatch):
    import threading
    from core.services import keyring_store
    release = threading.Event()
    started = []
    class OS:
        def get_password(self, service, user):
            started.append(user)
            release.wait(5)
            return None
    monkeypatch.setattr(keyring_store, '_keyring', lambda: OS())
    monkeypatch.setattr(key_erasure_inventory, '_LOOKUP_TIMEOUT', 0.01, raising=False)
    try:
        for i in range(8):
            assert key_erasure_inventory.inspect(str(i))['current_os'] == 'unavailable'
        assert len(started) <= 4
    finally:
        release.set()


def test_inventory_does_not_report_invalid_existing_entries_absent(isolated_runtime, monkeypatch):
    from core.runtime.db_core import connect
    from core.services import keyring_store
    with connect() as conn:
        conn.execute("INSERT INTO runtime_state_kv(key,value_json,updated_at) VALUES ('user_dek:empty', '\"\"', '')")
    class OS:
        def get_password(self, service, user): return ''
    monkeypatch.setattr(keyring_store, '_keyring', lambda: OS())
    assert key_erasure_inventory.inspect('empty') == {
        'headless': 'unavailable', 'current_os': 'unavailable', 'history': 'unknown'
    }


def test_headless_inventory_counts_without_exposing_values_or_mutating(isolated_runtime):
    from core.runtime.db_core import connect, DB_PATH
    with connect() as conn:
        conn.executemany('INSERT INTO runtime_state_kv(key,value_json,updated_at) VALUES (?,?,?)', [
            ('user_dek:alice', '"wrapped-secret"', ''),
            ('user_dek:bob', '""', ''),
            ('user_dek:carol', 'bad-json', ''),
            ('unrelated', '"x"', ''),
        ])
        before = [tuple(row) for row in conn.execute('SELECT * FROM runtime_state_kv ORDER BY key')]
    result = key_erasure_inventory.inventory_headless(DB_PATH)
    assert result == {'status': 'observed', 'entries': 3, 'nonempty_strings': 1,
                      'invalid_entries': 2, 'os_history': 'unknown', 'mutation_performed': False}
    assert 'alice' not in str(result) and 'wrapped-secret' not in str(result)
    with connect() as conn:
        assert [tuple(row) for row in conn.execute('SELECT * FROM runtime_state_kv ORDER BY key')] == before


def test_headless_inventory_missing_database_is_unknown_and_does_not_create(tmp_path):
    path = tmp_path / 'missing.sqlite'
    result = key_erasure_inventory.inventory_headless(path)
    assert result['status'] == 'unavailable'
    assert result['os_history'] == 'unknown'
    assert result['mutation_performed'] is False
    assert not path.exists()


def test_inventory_cli_reports_missing_database_without_creating_it(tmp_path):
    import json
    import subprocess
    import sys
    path = tmp_path / 'missing.sqlite'
    result = subprocess.run([sys.executable, '-m', 'core.services.key_erasure_inventory', '--db', str(path)],
                            capture_output=True, text=True, check=False)
    assert result.returncode == 1
    assert json.loads(result.stdout) == {'status': 'unavailable', 'os_history': 'unknown', 'mutation_performed': False}
    assert not path.exists()
