"""Dry-run only: missing rows are not proof that legacy subjects are erased."""
import json
from pathlib import Path


def test_dry_run_classifies_historical_hard_delete_without_mutation(isolated_runtime, tmp_path):
    from core.identity import user_db
    from core.runtime.db_core import connect
    from core.services import legacy_erasure_inventory
    uid = user_db.create_user(email='history@example.test', name='A', password='pw')['user_id']
    registry = tmp_path / 'users.json'
    registry.write_text(json.dumps({'users': []}))
    with connect() as conn:
        conn.execute('DELETE FROM users WHERE user_id=?', (uid,))
    user_db._audit(user_id=uid, action='delete:hard', actor='owner')
    with connect() as conn:
        before = conn.execute('SELECT value_json FROM runtime_state_kv WHERE key=?', ('user_audit_log',)).fetchone()[0]
    result = legacy_erasure_inventory.inspect_subject(uid, registry_path=registry)
    assert result == {'classification': 'historical_candidate', 'mutation_performed': False}
    with connect() as conn:
        after = conn.execute('SELECT value_json FROM runtime_state_kv WHERE key=?', ('user_audit_log',)).fetchone()[0]
        assert conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='user_erasure_jobs'").fetchone() is None
    assert before == after and json.loads(registry.read_text()) == {'users': []}


def test_dry_run_never_treats_missing_evidence_registry_or_legacy_collision_as_safe(isolated_runtime, tmp_path):
    from core.identity import user_db
    from core.runtime.db_core import connect
    from core.services import legacy_erasure_inventory
    uid = user_db.create_user(email='collision@example.test', name='A', password='pw')['user_id']
    registry = tmp_path / 'users.json'
    registry.write_text(json.dumps({'users': []}))
    assert legacy_erasure_inventory.inspect_subject(uid, registry_path=registry)['classification'] == 'active_or_present_canonical'
    with connect() as conn:
        conn.execute('DELETE FROM users WHERE user_id=?', (uid,))
    assert legacy_erasure_inventory.inspect_subject(uid, registry_path=registry)['classification'] == 'unknown'
    user_db._audit(user_id=uid, action='delete:hard', actor='owner')
    registry.write_text(json.dumps({'users': [{'discord_id': uid, 'name': 'Legacy', 'workspace': 'legacy'}]}))
    assert legacy_erasure_inventory.inspect_subject(uid, registry_path=registry)['classification'] == 'legacy_collision'
    registry.write_text('{')
    assert legacy_erasure_inventory.inspect_subject(uid, registry_path=registry)['classification'] == 'unknown'
    registry.unlink()
    assert legacy_erasure_inventory.inspect_subject(uid, registry_path=registry)['classification'] == 'unknown'
    assert not registry.exists()


def test_dry_run_fails_closed_for_corrupt_audit_or_malformed_registry(isolated_runtime, tmp_path):
    from core.identity import user_db
    from core.runtime.db_core import connect
    from core.services import legacy_erasure_inventory
    uid = user_db.create_user(email='invalid-history@example.test', name='A', password='pw')['user_id']
    registry = tmp_path / 'users.json'
    registry.write_text(json.dumps({'users': []}))
    with connect() as conn:
        conn.execute('DELETE FROM users WHERE user_id=?', (uid,))
        conn.execute("INSERT OR REPLACE INTO runtime_state_kv(key,value_json,updated_at) VALUES ('user_audit_log','broken','')")
    assert legacy_erasure_inventory.inspect_subject(uid, registry_path=registry)['classification'] == 'unknown'
    with connect() as conn:
        conn.execute("DELETE FROM runtime_state_kv WHERE key='user_audit_log'")
    user_db._audit(user_id=uid, action='delete:hard', actor='owner')
    registry.write_text(json.dumps({'users': [{'name': 'Incomplete'}]}))
    assert legacy_erasure_inventory.inspect_subject(uid, registry_path=registry)['classification'] == 'unknown'
