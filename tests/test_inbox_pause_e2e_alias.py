"""Pause-reconciliation ENDE-TIL-ENDE (rigtig isoleret SQLite, rigtig token, rigtig outbox/receipt) med og uden alias-flagene.

Den eksisterende ende-til-ende-test dækker flag-slukket; her vises de tre nye veje gennem den ÆGTE ``reconcile`` i den fremmede
transaktion (``BEGIN IMMEDIATE`` ejes af reconcile, ikke af os): ny hændelse, hændelse der allerede findes under et alias, og en
tvetydig hændelse under flere aliaser. Ingen af dem må give dublet, og receipten skal altid skrives i SAMME transaktion."""
from __future__ import annotations

import pytest

from tests.test_routine_pause_transaction import _canonical_test_token, _create_bound_routine


@pytest.fixture
def pause_env(isolated_runtime, monkeypatch):
    from core.identity import user_db, workspace_context
    from core.runtime import db_core, db_inbox, db_inbox_alias, db_routines
    from core.services import attachment_authorization, chat_sessions, keyring_store, routine_mutation_generation
    from core.services import inbox_identity as ident
    from core.services import routine_pause_transaction as pause
    monkeypatch.setenv('JARVISX_AUTH_SECRET', 'z' * 64)
    monkeypatch.setattr(keyring_store, 'get_user_key', lambda owner: b'x' * 32)
    monkeypatch.setattr(keyring_store, '_keyring', lambda: None)
    monkeypatch.setattr(keyring_store, 'read_existing_headless_user_key', lambda *a, **k: b'x' * 32)
    user = user_db.create_user(email='pause-alias@example.test', name='A', password='password123', role='owner')
    uid = user['user_id']
    aliaser = {'alias-1': uid, 'alias-2': uid}
    orig_resolve, orig_aliases = ident.resolve_canonical_identity, ident.canonical_identity_aliases
    monkeypatch.setattr(ident, 'resolve_canonical_identity', lambda t: aliaser.get(str(t)) or orig_resolve(t))
    monkeypatch.setattr(ident, 'canonical_identity_aliases', lambda k: (str(k), *aliaser) if str(k) == uid else orig_aliases(k))
    ident.ryd_cache()
    flag = {'laes': False, 'skriv': False}
    monkeypatch.setattr(db_inbox_alias, 'aktiv', lambda: flag['laes'])
    monkeypatch.setattr(db_inbox_alias, 'skriv_aktiv', lambda: flag['laes'] and flag['skriv'])
    monkeypatch.setattr(db_inbox, '_skema_klar', False)
    ctx = workspace_context.set_context(user_id=uid, workspace_name=user['workspace'], role=user['role'])
    credential = attachment_authorization.bind_verified_principal(_canonical_test_token(user_id=uid, role=user['role'])['token'])
    try:
        sid = chat_sessions.create_chat_session()['id']
        rid = _create_bound_routine(session_id=sid, owner_user_id=uid, access_scope='user_private', name='A', instruction=b'x',
                                    capability_scope='chat', trigger_kind='manual', trigger_config={}, permission_policy={},
                                    delivery_policy={}, inbox_policy={}, retention_policy={}, failure_policy={},
                                    workspace_name=user['workspace'])['routine_id']
        routine_mutation_generation.install()
        pause.install()
        for k in ('routine_pause_approval_pilot', 'tool_client_projection_pilot', 'chat_crypto_v2_write_pilot'):
            db_core.set_runtime_state_value(k, True)
        intent = pause.prepare(sid, rid)
        assert pause.decide(intent['approval_id'], approved=True, revision=1) == 'delivered'
        db_routines.set_inbox_preference(uid, routine_id=rid, policy={'paused': True})
        with db_core.connect() as conn:
            db_inbox._ensure_skema(conn)
            event_id = conn.execute('SELECT event_id FROM routine_pause_events WHERE approval_id=?', (intent['approval_id'],)).fetchone()[0]
        yield type('E', (), {'uid': uid, 'approval': intent['approval_id'], 'event': event_id, 'flag': flag, 'db': db_core})
    finally:
        attachment_authorization.reset_verified_principal(credential)
        workspace_context.reset_context(ctx)
        ident.ryd_cache()


def _inbox(e):
    with e.db.connect() as c:
        return [tuple(r) for r in c.execute("SELECT bruger_id, kildetype, kilde_id, status FROM inbox_items WHERE kilde_id=?", (e.event,))]


def _kvittering(e):
    with e.db.connect() as c:
        return [tuple(r) for r in c.execute("SELECT outcome FROM routine_pause_event_receipts WHERE approval_id=?", (e.approval,))]


def _plant(e, *ejere):
    with e.db.connect() as c:
        for b in ejere:
            c.execute("INSERT INTO inbox_items (bruger_id,kildetype,kilde_id,status,created_at) VALUES (?,?,?,?,?)",
                      (b, 'routine_event', e.event, 'aaben', '2026-12-25T00:00:00'))


def test_kontrol_flag_slukket_ny_haendelse_projiceres_under_det_kanoniske_id(pause_env):
    from core.services.routine_pause_reconciliation import reconcile
    e = pause_env
    assert reconcile(e.approval) == 'projected'
    assert _inbox(e) == [(e.uid, 'routine_event', e.event, 'aaben')] and _kvittering(e) == [('projected',)]
    assert reconcile(e.approval) == 'already_processed'


def test_flag_taendt_ny_haendelse_projiceres_kanonisk(pause_env):
    from core.services.routine_pause_reconciliation import reconcile
    e = pause_env
    e.flag.update(laes=True, skriv=True)
    assert reconcile(e.approval) == 'projected'
    assert _inbox(e) == [(e.uid, 'routine_event', e.event, 'aaben')] and _kvittering(e) == [('projected',)]


def test_flag_taendt_haendelse_der_findes_under_et_alias_giver_ingen_dublet(pause_env):
    from core.services.routine_pause_reconciliation import reconcile
    e = pause_env
    e.flag.update(laes=True, skriv=True)
    _plant(e, 'alias-1')                                          # fx projiceret tidligere af routine_inbox under legacy-ejeren
    assert reconcile(e.approval) == 'projected'
    assert _inbox(e) == [('alias-1', 'routine_event', e.event, 'aaben')]      # genbrugt; ingen kanonisk dublet
    assert _kvittering(e) == [('projected',)]


def test_flag_slukket_samme_situation_giver_som_i_dag_en_dublet(pause_env):
    from core.services.routine_pause_reconciliation import reconcile
    e = pause_env
    _plant(e, 'alias-1')
    assert reconcile(e.approval) == 'projected'
    assert sorted(r[0] for r in _inbox(e)) == sorted(['alias-1', e.uid])      # BEVIDST uændret adfærd når flaget er slukket


def test_flag_taendt_tvetydig_haendelse_indsaetter_intet_og_receipten_skrives_alligevel(pause_env):
    from core.services.routine_pause_reconciliation import reconcile
    e = pause_env
    e.flag.update(laes=True, skriv=True)
    _plant(e, 'alias-1', 'alias-2')
    assert reconcile(e.approval) == 'projected'
    assert sorted(r[0] for r in _inbox(e)) == ['alias-1', 'alias-2']          # ingen tredje række, ingen af dem rørt
    assert _kvittering(e) == [('projected',)]


def test_fremmed_transaktion_ruller_alt_tilbage_ved_fejl_efter_inbox_trinnet(pause_env):
    """Fejler receipten, skal også inbox-rækken væk — transaktionen er reconcile's, ikke alias-modulets."""
    from core.services.routine_pause_reconciliation import reconcile
    e = pause_env
    e.flag.update(laes=True, skriv=True)
    with e.db.connect() as c:
        c.execute("CREATE TRIGGER fail_receipt BEFORE INSERT ON routine_pause_event_receipts BEGIN SELECT RAISE(ABORT,'fixture'); END")
    with pytest.raises(Exception):
        reconcile(e.approval)
    assert _inbox(e) == [] and _kvittering(e) == []
    with e.db.connect() as c:
        c.execute("DROP TRIGGER fail_receipt")
    assert reconcile(e.approval) == 'projected' and len(_inbox(e)) == 1
