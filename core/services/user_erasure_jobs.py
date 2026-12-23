"""Durable, fail-closed account erasure state for unresolved key provenance."""
from __future__ import annotations


def block_for_unknown_keys(user_id: str) -> None:
    import sqlite3
    from core.runtime import db_core
    # A pooled connect() could roll back an outer transaction in this thread.
    conn = sqlite3.connect(str(db_core.DB_PATH), timeout=0.1)
    try:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('''CREATE TABLE IF NOT EXISTS user_erasure_jobs (
            user_id TEXT PRIMARY KEY, status TEXT NOT NULL, reason TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')
        changed = conn.execute("UPDATE users SET deleted_at=COALESCE(deleted_at, CURRENT_TIMESTAMP) WHERE user_id=?", (user_id,))
        if changed.rowcount != 1:
            raise ValueError('canonical account unavailable')
        conn.execute('''INSERT INTO user_erasure_jobs(user_id,status,reason) VALUES (?, 'blocked', 'key_backend_provenance_unknown')
            ON CONFLICT(user_id) DO UPDATE SET status=excluded.status, reason=excluded.reason,
            updated_at=CURRENT_TIMESTAMP''', (user_id,))
        conn.commit()
    finally:
        conn.close()


def account_blocked(user_id: str) -> bool:
    """Fresh read of account tombstone and durable erasure job."""
    from core.runtime import db_core
    from core.runtime.readonly_shared import shared_readonly
    # A pooled connect() could commit an outer transaction on context exit.
    # Use an independent, strictly read-only connection for token verification — delt pr. traad, saa hver
    # request ikke betaler 4 ms for at aabne en ny (core/runtime/readonly_shared.py). Laesningen er stadig frisk.
    conn = shared_readonly(db_core.DB_PATH)
    try:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('users','user_erasure_jobs')")}
        if 'user_erasure_jobs' in tables and conn.execute(
            'SELECT 1 FROM user_erasure_jobs WHERE user_id=?', (user_id,)
        ).fetchone():
            return True
        return bool('users' in tables and conn.execute(
            "SELECT 1 FROM users WHERE user_id=? AND deleted_at IS NOT NULL", (user_id,)
        ).fetchone())
    finally:
        conn.close()


def cleanup_explicit_owner_rows(user_id: str) -> dict[str, int]:
    """Remove two explicitly scoped stores, without attesting total erasure.

    Legacy aliases, other stores, and future writes remain outside this result.
    The tombstone and job are checked under the same writer lock as deletion.
    """
    import sqlite3
    from core.runtime import db_core

    conn = sqlite3.connect(str(db_core.DB_PATH), timeout=0.1)
    try:
        conn.execute('BEGIN IMMEDIATE')
        if not conn.execute('''SELECT 1 FROM users u JOIN user_erasure_jobs j
                               ON j.user_id=u.user_id WHERE u.user_id=?
                               AND u.deleted_at IS NOT NULL AND j.status='blocked' ''', (user_id,)).fetchone():
            raise ValueError('erasure authority unavailable')
        counts = {}
        present = {}
        for table in ('sensory_memories', 'private_brain_records'):
            present[table] = bool(conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone())
            if not present[table]:
                continue
            for operation in ('INSERT', 'UPDATE'):
                name = f'erasure_{table}_{operation.lower()}_guard'
                sql = (f"CREATE TRIGGER {name} BEFORE {operation} ON {table} "
                       "WHEN EXISTS (SELECT 1 FROM user_erasure_jobs j WHERE j.user_id=NEW.user_id "
                       "AND j.status='blocked') BEGIN SELECT RAISE(ABORT, 'account erasure pending'); END")
                old = conn.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?", (name,)).fetchone()
                if old and old[0] != sql:
                    raise ValueError('erasure writer fence unavailable')
                if not old:
                    conn.execute(sql)
        # Indbakkens ejer-migreringslog (core/services/inbox_owner_migration.py) indeholder fulde kopier af inbox-rækker og
        # er nøglet på det KANONISKE bruger-id i kolonnen `owner` (aldrig på et alias). Tabellen findes først efter en
        # migrering; er den der ikke, er der intet at slette og nøglen udelades i resultatet.
        log_present = bool(conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='inbox_owner_migration_log'").fetchone())
        conn.execute('SAVEPOINT scoped_cleanup')
        try:
            for table in ('sensory_memories', 'private_brain_records'):
                counts[table] = conn.execute(f'DELETE FROM {table} WHERE user_id=?', (user_id,)).rowcount if present[table] else 0
            if log_present:
                counts['inbox_owner_migration_log'] = conn.execute(
                    'DELETE FROM inbox_owner_migration_log WHERE owner=?', (user_id,)).rowcount
        except sqlite3.Error:
            conn.execute('ROLLBACK TO scoped_cleanup')
            conn.execute('RELEASE scoped_cleanup')
            conn.execute("UPDATE user_erasure_jobs SET reason='cleanup_incomplete', updated_at=CURRENT_TIMESTAMP WHERE user_id=?", (user_id,))
            conn.commit()
            raise
        conn.execute('RELEASE scoped_cleanup')
        conn.commit()
        return counts
    finally:
        conn.close()
