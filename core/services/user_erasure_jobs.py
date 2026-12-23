"""Durable, fail-closed account erasure state for unresolved key provenance."""
from __future__ import annotations


_ALIAS_TABEL = 'user_erasure_aliases'
_INBOX_GUARD = 'erasure_inbox_items_{op}_guard_v2'
_GAMLE_GUARDS = ('erasure_inbox_items_insert_guard', 'erasure_inbox_items_update_guard')   # v1 (afhang af jobstatus) — erstattes


def _alias_tabel(conn) -> None:
    conn.execute(f'''CREATE TABLE IF NOT EXISTS {_ALIAS_TABEL} (
        user_id TEXT NOT NULL, alias TEXT NOT NULL, verified INTEGER NOT NULL DEFAULT 0, released_at TEXT,
        PRIMARY KEY (user_id, alias))''')
    if 'released_at' not in {r[1] for r in conn.execute(f'PRAGMA table_info({_ALIAS_TABEL})')}:
        conn.execute(f'ALTER TABLE {_ALIAS_TABEL} ADD COLUMN released_at TEXT')


def _inbox_fence(conn) -> None:
    """Fence mod producenter (``opret_eller_hent``, ``register_occurrence``, pause-reconciliation, migrering): ingen række kan skrives eller
    flyttes IND under et id i en slettet brugers frosne aliasmængde.

    LIVSCYKLUS (rev. 25/12): fencen afhænger IKKE af jobstatus. En terminal/afsluttet/slettet job-række eller en hård-slettet users-række
    ophæver den ikke — ellers kunne en legacy-producent genoprette en slettet brugers indbakke efter jobafslutning. Den ophæves kun af
    en EKSPLICIT ``frigiv_alias`` (legitim overdragelse). Samme undtagelse som sletningen: et id der i dag er en AKTIV brugers kanoniske
    id blokeres aldrig (ellers ville en anden legitim bruger blive låst ude). Et afvigende eksisterende trigger-SQL er en fejl."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='inbox_items'").fetchone():
        return
    for gammel in _GAMLE_GUARDS:
        conn.execute(f'DROP TRIGGER IF EXISTS {gammel}')
    for op, hvor in (('insert', 'INSERT'), ('update', 'UPDATE OF bruger_id')):
        name = _INBOX_GUARD.format(op=op)
        sql = (f"CREATE TRIGGER {name} BEFORE {hvor} ON inbox_items "
               f"WHEN EXISTS (SELECT 1 FROM {_ALIAS_TABEL} a WHERE a.alias=NEW.bruger_id AND a.released_at IS NULL) "
               "AND NOT EXISTS (SELECT 1 FROM users u WHERE u.user_id=NEW.bruger_id AND u.deleted_at IS NULL) "
               "BEGIN SELECT RAISE(ABORT, 'account erasure pending'); END")
        old = conn.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?", (name,)).fetchone()
        if old and old[0] != sql:
            raise ValueError('erasure inbox fence unavailable')
        if not old:
            conn.execute(sql)


def sikr_indbakke_fence(conn) -> None:
    """Kaldes når ``inbox_items`` oprettes/sikres (skemaoprettelse, genoprettelse fra backup, eksisterende tombstones): installér fencen og
    bagfyld frosne id'er for tombstonede brugere der intet har (kun det kanoniske id, ``verified=0``). Idempotent, ingen sletning."""
    try:
        har_users = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'").fetchone()
        har_alias = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (_ALIAS_TABEL,)).fetchone()
        tombstoner = bool(har_users and conn.execute("SELECT 1 FROM users WHERE deleted_at IS NOT NULL LIMIT 1").fetchone())
        if not (har_alias or tombstoner):
            return                                    # ingen sletning har fundet sted: intet at fence (ingen skemaændring)
        _alias_tabel(conn)
        if tombstoner:
            conn.execute(f"INSERT OR IGNORE INTO {_ALIAS_TABEL}(user_id, alias, verified) "
                         "SELECT user_id, user_id, 0 FROM users WHERE deleted_at IS NOT NULL")
        _inbox_fence(conn)
    except Exception:  # fencen må aldrig vælte skemaoprettelsen; fejlen logges af kalderen
        import logging
        logging.getLogger(__name__).warning("erasure: kunne ikke sikre indbakke-fence", exc_info=True)


def frigiv_alias(alias: str, *, til_bruger: str) -> int:
    """LEGITIM overdragelse: frigiv et frosset alias så en ANDEN aktiv bruger kan bruge det. Kræver at ``alias`` NU opløses friskt og
    to-vejs til ``til_bruger`` (en aktiv bruger) — aldrig på påstand. Det slettede kanoniske id frigives aldrig. Returnerer antal frigivne."""
    from core.runtime import db_core
    from core.services import inbox_identity
    a, til = str(alias or '').strip(), str(til_bruger or '').strip()
    if not a or not til or inbox_identity.kanonisk_ejer(a) != til or a not in inbox_identity.verificerede_aliaser(til):
        raise PermissionError('alias er ikke verificeret til en aktiv bruger')
    import sqlite3
    conn = sqlite3.connect(str(db_core.DB_PATH), timeout=5.0)
    try:
        conn.execute('BEGIN IMMEDIATE')
        n = conn.execute(f"UPDATE {_ALIAS_TABEL} SET released_at=CURRENT_TIMESTAMP WHERE alias=? AND user_id != ? AND alias != user_id "
                         "AND released_at IS NULL", (a, til)).rowcount
        conn.commit()
        return n
    finally:
        conn.close()


def block_for_unknown_keys(user_id: str, aliases=None, aliases_fn=None) -> None:
    """Tombstone + durabelt erasure-job + frossen aliasmængde i ÉN ``BEGIN IMMEDIATE``-transaktion.

    ``aliases_fn`` evalueres EFTER skrivelåsen er taget og FØR tombstone: identitetstilstanden (users-rækken, krypteret ekstern id, DEK-markør)
    ligger i samme database, så ingen kan ændre den mellem opslaget og frysningen — den frosne mængde er autoritativ ved tombstone.
    (Nøglemateriale i keyring uden for databasen er ikke serialiseret.) ``aliases`` (en færdig liste) bevares for bagudkompatibilitet.
    ``None``/tom = kunne ikke afgøres: kun det kanoniske id gemmes, ``verified=0`` (der slettes aldrig på gæt)."""
    import sqlite3
    from core.runtime import db_core
    # A pooled connect() could roll back an outer transaction in this thread.
    conn = sqlite3.connect(str(db_core.DB_PATH), timeout=0.1)
    try:
        conn.execute('BEGIN IMMEDIATE')
        if aliases_fn is not None:
            try:
                aliases = list(aliases_fn() or []) or None
            except Exception:  # resolverfejl: ukendt mængde (verified=0)
                aliases = None
        conn.execute('''CREATE TABLE IF NOT EXISTS user_erasure_jobs (
            user_id TEXT PRIMARY KEY, status TEXT NOT NULL, reason TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')
        changed = conn.execute("UPDATE users SET deleted_at=COALESCE(deleted_at, CURRENT_TIMESTAMP) WHERE user_id=?", (user_id,))
        if changed.rowcount != 1:
            raise ValueError('canonical account unavailable')
        _alias_tabel(conn)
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
        _alias_tabel(conn)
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
                    f"DELETE FROM inbox_items WHERE bruger_id IN (SELECT alias FROM {_ALIAS_TABEL} WHERE user_id=? AND released_at IS NULL UNION SELECT ?) "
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
