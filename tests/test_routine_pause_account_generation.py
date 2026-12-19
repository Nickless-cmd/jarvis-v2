"""The pause transaction must bind the verified account incarnation."""
import pytest


def test_pause_authority_rechecks_token_generation_under_transaction(isolated_runtime, monkeypatch):
    from core.identity import user_db, workspace_context
    from core.runtime import db_core
    from core.runtime.jarvisx_auth import issue_token
    from core.services import attachment_authorization, chat_sessions
    from core.services import routine_pause_transaction as pause

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'z' * 64)
    user = user_db.create_user(email='pause-generation@example.test', name='A', password='password123', role='owner')
    with db_core.connect() as conn:
        generation = conn.execute('SELECT id FROM users WHERE user_id=?', (user['user_id'],)).fetchone()[0]
    token = issue_token(user_id=user['user_id'], role='owner', canonical_generation=generation)['token']
    ctx = workspace_context.set_context(user_id=user['user_id'], workspace_name=user['workspace'], role='owner')
    cred = attachment_authorization.bind_verified_principal(token)
    try:
        sid = chat_sessions.create_chat_session()['id']
        db_core.set_runtime_state_value('routine_pause_approval_pilot', True)
        db_core.set_runtime_state_value('tool_client_projection_pilot', True)
        claims = pause._claims()
        with db_core.connect() as conn:
            conn.execute('UPDATE users SET id=id+10000 WHERE user_id=?', (user['user_id'],))
        with db_core.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            with pytest.raises(PermissionError):
                pause._authority(conn, claims, sid)
    finally:
        attachment_authorization.reset_verified_principal(cred)
        workspace_context.reset_context(ctx)


def test_unstamped_token_is_not_pause_authority(isolated_runtime, monkeypatch):
    from core.identity import user_db, workspace_context
    from core.runtime.jarvisx_auth import issue_token
    from core.services import attachment_authorization
    from core.services import routine_pause_transaction as pause

    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'z' * 64)
    user = user_db.create_user(email='pause-legacy@example.test', name='A', password='password123', role='owner')
    token = issue_token(user_id=user['user_id'], role='owner')['token']
    ctx = workspace_context.set_context(user_id=user['user_id'], workspace_name=user['workspace'], role='owner')
    cred = attachment_authorization.bind_verified_principal(token)
    try:
        with pytest.raises(PermissionError):
            pause._claims()
    finally:
        attachment_authorization.reset_verified_principal(cred)
        workspace_context.reset_context(ctx)


def test_authority_trigger_loss_cannot_be_silently_reinstalled(isolated_runtime):
    from core.runtime import db_core, db_routines
    from core.services import routine_mutation_generation, routine_pause_transaction as pause
    with db_core.connect() as conn:
        db_routines._ensure_tables(conn)
    routine_mutation_generation.install()
    pause.install()
    with db_core.connect() as conn:
        conn.execute('DROP TRIGGER pause_session_authority_owner')
    with pytest.raises(PermissionError):
        pause.install()


@pytest.mark.parametrize('new_id', [False, True])
@pytest.mark.parametrize('late_only', [False, True])
def test_replace_user_is_blocked_even_without_recursive_triggers(isolated_runtime, new_id, late_only):
    import sqlite3
    from core.identity import user_db
    from core.runtime import db_core, db_routines
    from core.services import routine_mutation_generation, routine_pause_transaction as pause
    user = user_db.create_user(email='replace-epoch@example.test', name='A', password='password123', role='owner')
    with db_core.connect() as conn:
        db_routines._ensure_tables(conn)
    routine_mutation_generation.install()
    if late_only:
        from core.services import flade_late_tickets
        flade_late_tickets.initialize()
    else:
        pause.install()
    with db_core.connect() as conn:
        conn.execute('PRAGMA recursive_triggers=OFF')
        assert conn.execute('PRAGMA recursive_triggers').fetchone()[0] == 0
        row = conn.execute('SELECT * FROM users WHERE user_id=?', (user['user_id'],)).fetchone()
        columns = row.keys()
        values = list(row)
        if new_id:
            values[list(columns).index('id')] += 10000
        sql = 'INSERT OR REPLACE INTO users (' + ','.join(columns) + ') VALUES (' + ','.join('?' for _ in columns) + ')'
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(sql, values)


@pytest.mark.parametrize('late_first', [False, True])
def test_shared_epoch_is_incremented_once_in_either_install_order(isolated_runtime, late_first):
    from core.identity import user_db, workspace_context
    from core.runtime import db_core, db_routines
    from core.services import chat_sessions, flade_late_tickets, routine_mutation_generation
    from core.services import routine_pause_transaction as pause
    user = user_db.create_user(email='shared-epoch@example.test', name='A', password='password123', role='owner')
    ctx = workspace_context.set_context(user_id=user['user_id'], workspace_name=user['workspace'], role='owner')
    try:
        sid = chat_sessions.create_chat_session()['id']
        with db_core.connect() as conn:
            db_routines._ensure_tables(conn)
        routine_mutation_generation.install()
        if late_first:
            flade_late_tickets.initialize()
            pause.install()
        else:
            pause.install()
            flade_late_tickets.initialize()
        with db_core.connect() as conn:
            before = conn.execute('SELECT flade_authority_epoch FROM chat_sessions WHERE session_id=?', (sid,)).fetchone()[0]
            conn.execute("UPDATE users SET role='member' WHERE user_id=?", (user['user_id'],))
            after = conn.execute('SELECT flade_authority_epoch FROM chat_sessions WHERE session_id=?', (sid,)).fetchone()[0]
            assert after == before + 1
    finally:
        workspace_context.reset_context(ctx)


def test_old_late_epoch_triggers_are_migrated_atomically(isolated_runtime):
    from core.runtime import db_core
    from core.services import flade_late_tickets
    from core.services import routine_pause_authority_epoch as epoch
    flade_late_tickets.initialize()
    with db_core.connect() as conn:
        conn.execute("INSERT INTO flade_late_tickets (principal,workspace,session_id,run_id,producer_run,connection_id,surface_id,revision,nonce_hash,surface_hash,expires,session_generation,authority_epoch,followup_id) VALUES ('owner','ws','sid','run','run','connection','surface',1,x'00','hash',9999999999,1,0,'pending-ledger')")
        for sql in epoch._EPOCH_TRIGGERS:
            conn.execute('DROP TRIGGER ' + sql.split()[2])
        conn.execute('DROP TABLE shared_authority_epoch_installation')
        for sql in epoch._LEGACY_LATE_TRIGGERS:
            conn.execute(sql)
    flade_late_tickets.initialize()
    with db_core.connect() as conn:
        epoch._verify_triggers(conn, 'shared_authority_epoch_installation', epoch._EPOCH_TRIGGERS)
        assert tuple(conn.execute("SELECT authority_epoch, followup_id FROM flade_late_tickets WHERE connection_id='connection'").fetchone()) == (None, 'pending-ledger')
        for sql in epoch._LEGACY_LATE_TRIGGERS:
            assert conn.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND name=?", (sql.split()[2],)).fetchone() is None
        for sql in epoch._LATE_CLEANUP:
            assert conn.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND name=?", (sql.split()[2],)).fetchone()


def test_altered_legacy_epoch_trigger_is_not_adopted(isolated_runtime):
    from core.runtime import db_core
    from core.services import flade_late_tickets
    from core.services import routine_pause_authority_epoch as epoch
    flade_late_tickets.initialize()
    with db_core.connect() as conn:
        for sql in epoch._EPOCH_TRIGGERS:
            conn.execute('DROP TRIGGER ' + sql.split()[2])
        conn.execute('DROP TABLE shared_authority_epoch_installation')
        conn.execute('CREATE TRIGGER flade_late_session_epoch AFTER UPDATE ON chat_sessions BEGIN SELECT 1; END')
    with pytest.raises(PermissionError):
        flade_late_tickets.initialize()
    with db_core.connect() as conn:
        assert conn.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND name='flade_late_session_epoch'").fetchone()
        assert not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='shared_authority_epoch_installation'").fetchone()


@pytest.mark.parametrize('new_id', [False, True])
def test_render_only_rejects_replaced_session_without_recursive_triggers(isolated_runtime, new_id):
    import sqlite3
    from core.identity import user_db, workspace_context
    from core.runtime import db_core
    from core.services import chat_sessions, flade_late_tickets
    user = user_db.create_user(email='replace-session@example.test', name='A', password='password123', role='owner')
    ctx = workspace_context.set_context(user_id=user['user_id'], workspace_name=user['workspace'], role='owner')
    try:
        sid = chat_sessions.create_chat_session()['id']
        flade_late_tickets.initialize()
        with db_core.connect() as conn:
            conn.execute('PRAGMA recursive_triggers=OFF')
            row = conn.execute('SELECT * FROM chat_sessions WHERE session_id=?', (sid,)).fetchone()
            columns = row.keys()
            values = list(row)
            if new_id:
                values[list(columns).index('id')] += 10000
            sql = 'INSERT OR REPLACE INTO chat_sessions (' + ','.join(columns) + ') VALUES (' + ','.join('?' for _ in columns) + ')'
            with pytest.raises(sqlite3.IntegrityError):
                conn.execute(sql, values)
    finally:
        workspace_context.reset_context(ctx)


def test_claimed_routine_session_can_be_reused_after_shared_fence(isolated_runtime, monkeypatch):
    from core.identity import user_db
    from core.runtime import db_routines
    from core.services import flade_late_tickets, keyring_store, routine_attachment_authority
    monkeypatch.setattr(keyring_store, 'get_user_key', lambda owner: b'x' * 32)
    user = user_db.create_user(email='routine-reuse@example.test', name='A', password='password123', role='owner')
    routine = db_routines.create_routine(owner_user_id=user['user_id'], access_scope='user_private', name='A',
        instruction=b'test', capability_scope='chat', trigger_kind='manual', trigger_config={},
        permission_policy={}, delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={})
    run = db_routines.create_run(routine_id=routine['routine_id'], idempotency_key='test')
    claim = db_routines.claim_run(run['run_id'], holder='worker', lease_seconds=90)
    flade_late_tickets.initialize()
    first = routine_attachment_authority.ensure_claimed_session(run['run_id'], 'worker', claim['lease_generation'], 'A')
    assert routine_attachment_authority.ensure_claimed_session(run['run_id'], 'worker', claim['lease_generation'], 'A') == first


def test_named_session_reuse_has_no_conflicting_insert(isolated_runtime, monkeypatch):
    from contextlib import contextmanager
    from core.runtime.db_core import connect
    from core.services import chat_sessions, flade_late_tickets
    failures = []
    @contextmanager
    def monitored():
        with connect() as conn:
            class Proxy:
                def execute(self, *args, **kwargs):
                    try:
                        return conn.execute(*args, **kwargs)
                    except Exception as exc:
                        failures.append(type(exc))
                        raise
                def __getattr__(self, name):
                    return getattr(conn, name)
            yield Proxy()
    flade_late_tickets.initialize()
    monkeypatch.setattr(chat_sessions, 'connect', monitored)
    assert chat_sessions.get_or_create_named_session('fixture-named', 'First') == 'fixture-named'
    assert chat_sessions.get_or_create_named_session('fixture-named', 'Second') == 'fixture-named'
    assert not failures


def test_render_ticket_fails_closed_when_shared_trigger_is_lost(isolated_runtime, monkeypatch):
    import time
    from core.identity import user_db, workspace_context
    from core.runtime import db_core
    from core.services import chat_sessions, flade_late_tickets as late
    from core.services.flade_render_ack_state import RunScope, Ticket
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'synthetic-only-test-signing-secret')
    user = user_db.create_user(email='ticket-trigger@example.test', name='A', password='password123', role='owner')
    ctx = workspace_context.set_context(user_id=user['user_id'], workspace_name=user['workspace'], role='owner')
    try:
        sid = chat_sessions.create_chat_session()['id']
        late.initialize()
        scope = RunScope(user['user_id'], user['workspace'], sid, 'run')
        ticket = Ticket('surface', 1, 'secret-nonce')
        stamp = late.capture_generation(scope)
        assert late.issue(scope, 'connection', ticket, 'a' * 64, expected_generation=stamp)
        assert late.finish(scope, 'connection', terminal=True)
        with db_core.connect() as conn:
            conn.execute('DROP TRIGGER pause_session_authority_owner')
        assert late.capture_generation(scope) is None
        assert not late.finish(scope, 'connection', terminal=True)
        assert not late.issue(scope, 'new-connection', ticket, 'a' * 64, expected_generation=stamp)
        with db_core.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            assert late.lookup_locked(conn, scope, 'connection', ticket, now=time.time()) is None
    finally:
        workspace_context.reset_context(ctx)
