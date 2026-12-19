"""Non-creating key inventory; never an attestation of historical backends."""
from __future__ import annotations

import json
import threading

_LOOKUP_TIMEOUT = 0.5
_LOOKUP_SLOTS = threading.BoundedSemaphore(4)


def inventory_headless(db_path) -> dict:
    """Count records in one SQLite snapshot, without claiming usable keys or history."""
    import sqlite3
    from pathlib import Path
    result = {'status': 'unavailable', 'os_history': 'unknown', 'mutation_performed': False}
    try:
        uri = Path(db_path).resolve().as_uri() + '?mode=ro'
        conn = sqlite3.connect(uri, uri=True)
        try:
            conn.execute('BEGIN')
            entries = nonempty = invalid = 0
            for (raw,) in conn.execute("SELECT value_json FROM runtime_state_kv WHERE substr(key,1,9)='user_dek:'"):
                entries += 1
                try:
                    value = json.loads(raw)
                    if isinstance(value, str) and value:
                        nonempty += 1
                    else:
                        invalid += 1
                except (ValueError, TypeError):
                    invalid += 1
            result.update(status='observed', entries=entries, nonempty_strings=nonempty, invalid_entries=invalid)
        finally:
            conn.close()
    except (OSError, sqlite3.Error, ValueError):
        pass
    return result


def inspect(user_id: str) -> dict[str, str]:
    import sqlite3
    from core.runtime import db_core
    from core.services import keyring_store
    uid = str(user_id or '').strip()
    result = {'headless': 'unavailable', 'current_os': 'unavailable', 'history': 'unknown'}
    if not uid:
        return result
    try:
        uri = db_core.DB_PATH.resolve().as_uri() + '?mode=ro'
        conn = sqlite3.connect(uri, uri=True)
        try:
            row = conn.execute('SELECT value_json FROM runtime_state_kv WHERE key=?', ('user_dek:' + uid,)).fetchone()
        finally:
            conn.close()
        if row is None:
            result['headless'] = 'absent'
        else:
            value = json.loads(row[0])
            if isinstance(value, str) and value:
                result['headless'] = 'present'
    except Exception:
        pass
    try:
        backend = keyring_store._keyring()
    except Exception:
        return result
    if backend is None:
        return result
    if not _LOOKUP_SLOTS.acquire(blocking=False):
        return result
    observed = {}
    def lookup():
        try:
            value = backend.get_password(keyring_store._SERVICE, uid)
            if value is None:
                observed['state'] = 'absent'
            elif isinstance(value, str) and value:
                observed['state'] = 'present'
        except Exception:
            pass
        finally:
            _LOOKUP_SLOTS.release()
    thread = threading.Thread(target=lookup, daemon=True)
    try:
        thread.start()
    except Exception:
        _LOOKUP_SLOTS.release()
        return result
    thread.join(_LOOKUP_TIMEOUT)
    result['current_os'] = observed.get('state', 'unavailable')
    return result


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description='Read-only count of one headless database; not an erasure attestation')
    parser.add_argument('--db', required=True, help='Explicit SQLite database path')
    args = parser.parse_args(argv)
    result = inventory_headless(args.db)
    print(json.dumps(result, sort_keys=True))
    return 0 if result['status'] == 'observed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
