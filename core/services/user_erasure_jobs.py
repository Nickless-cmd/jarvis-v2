"""Durable, fail-closed account erasure state for unresolved key provenance."""
from __future__ import annotations


_ALIAS_TABEL = 'user_erasure_aliases'
_INBOX_GUARD = 'erasure_inbox_items_{op}_guard'


def _inbox_fence(conn) -> None:
    """Fence mod producenter (``opret_eller_hent``, ``register_occurrence``, pause-reconciliation, migrering): ingen række kan
    skrives eller flyttes IND under et id i et blokeret erasure-jobs frosne aliasmængde. Samme mønster som de øvrige ``erasure_*_guard``;
    et afvigende eksisterende trigger-SQL er en fejl (fencen må ikke stiltiende være en anden)."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='inbox_items'").fetchone():
        return
    for op, hvor in (('insert', 'INSERT'), ('update', 'UPDATE OF bruger_id')):
        name = _INBOX_GUARD.format(op=op)
        sql = (f"CREATE TRIGGER {name} BEFORE {hvor} ON inbox_items "
               f"WHEN EXISTS (SELECT 1 FROM {_ALIAS_TABEL} a JOIN user_erasure_jobs j ON j.user_id=a.user_id "
               "WHERE a.alias=NEW.bruger_id AND j.status='blocked') "
               "BEGIN SELECT RAISE(ABORT, 'account erasure pending'); END")
        old = conn.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?", (name,)).fetchone()
        if old and old[0] != sql:
            raise ValueError('erasure inbox fence unavailable')
        if not old:
            conn.execute(sql)


def block_for_unknown_keys(user_id: str, aliases=None) -> None:
    """Tombstone + durabelt erasure-job. ``aliases`` er den VERIFICEREDE aliasmængde (kanonisk id + to-vejs-verificerede ekstern-id'er)
    beregnet FØR tombstone — efter den kan resolveren intet svare (``deleted_at``, DEK fjernet). Frosses her i samme transaktion.
    ``None`` = kunne ikke afgøres: kun det kanoniske id gemmes, markeret ``verified=0`` (der slettes aldrig på gæt)."""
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
        conn.execute(f'''CREATE TABLE IF NOT EXISTS {_ALIAS_TABEL} (
            user_id TEXT NOT NULL, alias TEXT NOT NULL, verified INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (user_id, alias))''')
        # INSERT OR IGNORE: et retry efter tombstone (hvor resolveren intet kan svare) må aldrig slette eller nedgradere den frosne mængde.
        if aliases:
            for a in dict.fromkeys([user_id, *[str(x).strip() for x in aliases if str(x or '').strip()]]):
                conn.execute(f'INSERT OR IGNORE INTO {_ALIAS_TABEL}(user_id, alias, verified) VALUES (?,?,1)', (user_id, a))
        else:
            conn.execute(f'INSERT OR IGNORE INTO {_ALIAS_TABEL}(user_id, alias, verified) VALUES (?,?,0)', (user_id, user_id))
        conn.execute('''INSERT INTO user_erasure_jobs(user_id,status,reason) VALUES (?, 'blocked', 'key_backend_provenance_unknown')
            ON CONFLICT(user_id) DO UPDATE SET status=excluded.status, reason=excluded.reason,
            updated_at=CURRENT_TIMESTAMP''', (user_id,))
        _inbox_fence(conn)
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
        _inbox_fence(conn)                                     # tabellen kan være oprettet efter tombstone
        conn.execute(f'''CREATE TABLE IF NOT EXISTS {_ALIAS_TABEL} (
            user_id TEXT NOT NULL, alias TEXT NOT NULL, verified INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (user_id, alias))''')
        inbox_present = bool(conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='inbox_items'").fetchone())
        log_present = bool(conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='inbox_owner_migration_log'").fetchone())
        conn.execute('SAVEPOINT scoped_cleanup')
        try:
            for table in ('sensory_memories', 'private_brain_records'):
                counts[table] = conn.execute(f'DELETE FROM {table} WHERE user_id=?', (user_id,)).rowcount if present[table] else 0
            if log_present:
                counts['inbox_owner_migration_log'] = conn.execute(
                    'DELETE FROM inbox_owner_migration_log WHERE owner=?', (user_id,)).rowcount
            if inbox_present:
                # Kun EKSAKTE id'er i den frosne verificerede aliasmængde (+ det kanoniske id). Aldrig LIKE, aldrig workspace-navn, aldrig
                # «alle uden ejer», og aldrig et id der i dag er en ANDEN brugers kanoniske id.
                counts['inbox_items'] = conn.execute(
                    f"DELETE FROM inbox_items WHERE bruger_id IN (SELECT alias FROM {_ALIAS_TABEL} WHERE user_id=? UNION SELECT ?) "
                    "AND bruger_id NOT IN (SELECT user_id FROM users WHERE user_id != ?)", (user_id, user_id, user_id)).rowcount
                if conn.execute(f"SELECT 1 FROM {_ALIAS_TABEL} WHERE user_id=? AND verified=0", (user_id,)).fetchone():
                    counts['inbox_alias_set_unverified'] = 1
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
