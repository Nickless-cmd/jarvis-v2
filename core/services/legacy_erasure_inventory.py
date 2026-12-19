"""Read-only historic erasure inventory; never an attestation or deletion authority.

A positive audit entry is only a candidate for an operator-controlled migration.
It cannot establish complete history, prevent concurrent writes or prove that a
subject was never reused by a legacy identity.
"""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path


def inspect_subject(user_id: str, *, registry_path: Path) -> dict[str, object]:
    uid = str(user_id or '').strip()
    result = {'classification': 'unknown', 'mutation_performed': False}
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', uid):
        return result
    try:
        from core.runtime import db_core
        uri = db_core.DB_PATH.resolve().as_uri() + '?mode=ro'
        conn = sqlite3.connect(uri, uri=True)
        try:
            conn.execute('BEGIN')
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('users','runtime_state_kv')")}
            if 'users' not in tables or 'runtime_state_kv' not in tables:
                return result
            if conn.execute('SELECT 1 FROM users WHERE user_id=?', (uid,)).fetchone():
                result['classification'] = 'active_or_present_canonical'
                return result
            row = conn.execute("SELECT value_json FROM runtime_state_kv WHERE key='user_audit_log'").fetchone()
        finally:
            conn.close()
        if row is None:
            return result
        audit = json.loads(row[0])
        if not isinstance(audit, list) or any(not isinstance(item, dict) for item in audit):
            return result
        if not any(item.get('user_id') == uid and item.get('action') == 'delete:hard' for item in audit):
            return result
        path = Path(registry_path)
        with path.open('rb') as f:
            raw = f.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            return result
        registry = json.loads(raw)
        entries = registry.get('users') if isinstance(registry, dict) else None
        if not isinstance(entries, list):
            return result
        for entry in entries:
            if not isinstance(entry, dict) or not isinstance(entry.get('discord_id'), str) or not entry['discord_id'].strip():
                return result
            if entry['discord_id'].strip() == uid:
                result['classification'] = 'legacy_collision'
                return result
        result['classification'] = 'historical_candidate'
        return result
    except (OSError, sqlite3.Error, ValueError, TypeError):
        return result


def main(argv: list[str] | None = None) -> int:
    import argparse
    from core.identity.users import _users_file
    parser = argparse.ArgumentParser(description='Read-only legacy erasure candidate inventory; does not authorize or perform migration')
    parser.add_argument('user_id', help='Exact subject to inspect')
    args = parser.parse_args(argv)
    print(json.dumps(inspect_subject(args.user_id, registry_path=_users_file()), sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
