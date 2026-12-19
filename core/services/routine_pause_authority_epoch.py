"""Durable session authority epoch for the opt-in pause/source pilots.

Install with all old workers stopped. SQLite triggers observe ordinary writers;
Conflicting INSERT/REPLACE attempts are rejected. Trigger tampering, older
workers and rollback still require an operational barrier.
"""

_PAUSE_TRIGGERS = (
    '''CREATE TRIGGER pause_user_authority_no_replace BEFORE INSERT ON users
    WHEN EXISTS (SELECT 1 FROM users WHERE id=NEW.id OR user_id=NEW.user_id OR email_hash=NEW.email_hash)
    BEGIN SELECT RAISE(ABORT, 'account replacement unavailable'); END''',
    '''CREATE TRIGGER pause_session_authority_no_replace BEFORE INSERT ON chat_sessions
    WHEN EXISTS (SELECT 1 FROM chat_sessions WHERE id=NEW.id OR session_id=NEW.session_id)
    BEGIN SELECT RAISE(ABORT, 'session replacement unavailable'); END''',
)

_EPOCH_TRIGGERS = (
    '''CREATE TRIGGER pause_session_authority_owner AFTER UPDATE OF owner_user_id ON chat_sessions
    WHEN NEW.owner_user_id IS NOT OLD.owner_user_id BEGIN
    UPDATE chat_sessions SET flade_authority_epoch=flade_authority_epoch+1 WHERE id=NEW.id; END''',
    '''CREATE TRIGGER pause_session_authority_identity AFTER UPDATE OF id,session_id ON chat_sessions
    WHEN NEW.id IS NOT OLD.id OR NEW.session_id IS NOT OLD.session_id BEGIN
    UPDATE chat_sessions SET flade_authority_epoch=flade_authority_epoch+1 WHERE id=NEW.id; END''',
    '''CREATE TRIGGER pause_user_authority_update AFTER UPDATE OF id,user_id,workspace,role,deleted_at ON users
    WHEN NEW.id IS NOT OLD.id OR NEW.user_id IS NOT OLD.user_id OR NEW.workspace IS NOT OLD.workspace
      OR NEW.role IS NOT OLD.role OR NEW.deleted_at IS NOT OLD.deleted_at BEGIN
    UPDATE chat_sessions SET flade_authority_epoch=flade_authority_epoch+1
    WHERE owner_user_id=OLD.user_id OR owner_user_id=NEW.user_id; END''',
    '''CREATE TRIGGER pause_user_authority_delete BEFORE DELETE ON users BEGIN
    UPDATE chat_sessions SET flade_authority_epoch=flade_authority_epoch+1 WHERE owner_user_id=OLD.user_id; END''',
)


_LEGACY_LATE_TRIGGERS = ('CREATE TRIGGER flade_late_session_epoch\n            AFTER UPDATE OF owner_user_id ON chat_sessions WHEN NEW.owner_user_id IS NOT OLD.owner_user_id BEGIN\n            UPDATE chat_sessions SET flade_authority_epoch=flade_authority_epoch+1 WHERE id=NEW.id; END', 'CREATE TRIGGER flade_late_user_epoch\n            AFTER UPDATE OF workspace,role,deleted_at ON users\n            WHEN NEW.workspace IS NOT OLD.workspace OR NEW.role IS NOT OLD.role OR NEW.deleted_at IS NOT OLD.deleted_at BEGIN\n            UPDATE chat_sessions SET flade_authority_epoch=flade_authority_epoch+1 WHERE owner_user_id=NEW.user_id; END', 'CREATE TRIGGER flade_late_user_delete_epoch\n            BEFORE DELETE ON users BEGIN\n            UPDATE chat_sessions SET flade_authority_epoch=flade_authority_epoch+1 WHERE owner_user_id=OLD.user_id; END', 'CREATE TRIGGER flade_late_user_identity_epoch\n            AFTER UPDATE OF user_id ON users WHEN NEW.user_id IS NOT OLD.user_id BEGIN\n            DELETE FROM flade_late_tickets WHERE principal=OLD.user_id OR principal=NEW.user_id;\n            UPDATE chat_sessions SET flade_authority_epoch=flade_authority_epoch+1\n                WHERE owner_user_id=OLD.user_id OR owner_user_id=NEW.user_id; END', 'CREATE TRIGGER flade_late_session_identity_epoch\n            AFTER UPDATE OF id,session_id ON chat_sessions\n            WHEN NEW.id IS NOT OLD.id OR NEW.session_id IS NOT OLD.session_id BEGIN\n            DELETE FROM flade_late_tickets WHERE session_id=OLD.session_id OR session_id=NEW.session_id;\n            UPDATE chat_sessions SET flade_authority_epoch=flade_authority_epoch+1 WHERE id=NEW.id; END')
_LATE_CLEANUP = ('CREATE TRIGGER flade_late_user_identity_cleanup AFTER UPDATE OF user_id ON users WHEN NEW.user_id IS NOT OLD.user_id BEGIN DELETE FROM flade_late_tickets WHERE principal=OLD.user_id OR principal=NEW.user_id; END', 'CREATE TRIGGER flade_late_session_identity_cleanup AFTER UPDATE OF id,session_id ON chat_sessions WHEN NEW.id IS NOT OLD.id OR NEW.session_id IS NOT OLD.session_id BEGIN DELETE FROM flade_late_tickets WHERE session_id=OLD.session_id OR session_id=NEW.session_id; END')

def migrate_late_triggers(conn):
    """Atomically replace known duplicate epoch triggers, preserving ticket cleanup."""
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='flade_late_tickets'").fetchone():
        for sql in _LATE_CLEANUP:
            name = sql.split()[2]
            row = conn.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?", (name,)).fetchone()
            if row and ' '.join(row[0].lower().split()) != ' '.join(sql.lower().split()):
                raise PermissionError('late ticket cleanup unavailable')
            if not row:
                conn.execute(sql)
    for sql in _LEGACY_LATE_TRIGGERS:
        name = sql.split()[2]
        row = conn.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?", (name,)).fetchone()
        if row:
            if ' '.join(row[0].lower().split()) != ' '.join(sql.lower().split()):
                raise PermissionError('legacy authority epoch unavailable')
            conn.execute('DROP TRIGGER ' + name)


def _install_triggers(conn, marker, triggers):
    installed = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (marker,)).fetchone()
    if installed:
        _verify_triggers(conn, marker, triggers)
        return
    for sql in triggers:
        name = sql.split()[2]
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND name=?", (name,)).fetchone():
            conn.execute(sql)
    conn.execute(f'CREATE TABLE {marker} (installed INTEGER NOT NULL CHECK(installed=1))')
    conn.execute(f'INSERT INTO {marker} VALUES (1)')
    _verify_triggers(conn, marker, triggers)


def _verify_triggers(conn, marker, triggers):
    present = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (marker,)).fetchone()
    if not present or [tuple(row) for row in conn.execute(f'SELECT installed FROM {marker}')] != [(1,)]:
        raise PermissionError('authority epoch unavailable')
    for sql in triggers:
        row = conn.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?", (sql.split()[2],)).fetchone()
        if not row or ' '.join(row[0].lower().split()) != ' '.join(sql.lower().split()):
            raise PermissionError('authority epoch unavailable')


def install_shared(conn):
    # Tickets created before both guards existed cannot prove the account or
    # session incarnation. Keep crash-recovery markers, revoke their authority.
    guarded = all(conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (marker,)).fetchone()
                  for marker in ('shared_authority_epoch_installation', 'shared_authority_no_replace_installation'))
    if not guarded and conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='flade_late_tickets'").fetchone():
        columns = {row[1] for row in conn.execute('PRAGMA table_info(flade_late_tickets)')}
        if 'authority_epoch' in columns:
            conn.execute('UPDATE flade_late_tickets SET authority_epoch=NULL')
    migrate_late_triggers(conn)
    columns = {r[1] for r in conn.execute('PRAGMA table_info(chat_sessions)')}
    if 'flade_authority_epoch' not in columns:
        conn.execute('ALTER TABLE chat_sessions ADD COLUMN flade_authority_epoch INTEGER NOT NULL DEFAULT 0')
    _install_triggers(conn, 'shared_authority_epoch_installation', _EPOCH_TRIGGERS)
    _install_triggers(conn, 'shared_authority_no_replace_installation', _PAUSE_TRIGGERS)


def install(conn):
    install_shared(conn)
    verify(conn)


def verify_shared(conn):
    _verify_triggers(conn, 'shared_authority_epoch_installation', _EPOCH_TRIGGERS)
    _verify_triggers(conn, 'shared_authority_no_replace_installation', _PAUSE_TRIGGERS)
    for sql in _LEGACY_LATE_TRIGGERS:
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND name=?", (sql.split()[2],)).fetchone():
            raise PermissionError('legacy authority epoch unavailable')


def verify(conn):
    verify_shared(conn)
    columns = {r[1] for r in conn.execute('PRAGMA table_info(chat_sessions)')}
    if 'flade_authority_epoch' not in columns:
        raise PermissionError('authority epoch unavailable')


def current(conn, session_id):
    verify(conn)
    row = conn.execute('SELECT flade_authority_epoch FROM chat_sessions WHERE session_id=?', (session_id,)).fetchone()
    if not row or type(row[0]) is not int or row[0] < 0:
        raise PermissionError('authority epoch unavailable')
    return row[0]
