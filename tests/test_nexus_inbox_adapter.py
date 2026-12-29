from datetime import UTC, datetime
import pytest
from tests.inbox_admission_support import world
from tests.test_side_task_inbox_adapter import bound_task
from core.services.inbox_source_adapters import source_event as real_source_event


@pytest.fixture
def nexus(world, monkeypatch, tmp_path):
    from core.services import nexus_inbox, nexus_sender_proof, inbox_state, nexus_inbox_routine
    from core.runtime import state_store
    monkeypatch.setattr(nexus_inbox, '_root', lambda: tmp_path / 'nexus' / 'inbox')
    monkeypatch.setattr(state_store, '_STATE_DIR', tmp_path / 'state')
    monkeypatch.setattr(nexus_sender_proof, '_master_key', lambda: b'fixture-key-only' * 2)
    monkeypatch.setattr(nexus_inbox, '_publish', lambda *args: None)
    monkeypatch.setattr(inbox_state, '_ejer_id', lambda: 'owner')
    monkeypatch.setattr(inbox_state, 'normaliser_indbakke_bruger', lambda uid: uid)
    monkeypatch.setattr(nexus_inbox_routine, '_inaktiv_i', lambda minutes: True)
    return nexus_inbox


def exchange(world, nexus, *, sid=None, reply_override=None, peer='external:chatgpt', thread='shared-room'):
    from core.identity.workspace_context import set_context, reset_context
    tid, mandate_id = bound_task(world, sid=sid)
    token = set_context(workspace_name='owner', user_id='owner', role='owner', session_id=sid or world[3])
    try:
        sent = nexus.post_to_principal(recipient='external:chatgpt', message_type='question',
            summary='Fixture work request', task_id=tid, thread_id=thread, idempotency_key='out-' + tid)
    finally:
        reset_context(token)
    assert sent['status'] == 'ok', sent
    received = nexus.post_to_jarvis({'principal_id': peer, 'capabilities': [nexus.POST_CAPABILITY]},
        message_type='finding', summary='Fixture result', priority='high', task_id=tid,
        thread_id=thread, reply_to=reply_override or sent['message_id'], idempotency_key='in-' + tid)
    assert received['status'] == 'ok', received
    return received['message_id'], tid, mandate_id


def test_normal_ingress_code_a_latest_chat_b_registers_once_without_start_or_read(world, nexus, monkeypatch):
    from core.services import nexus_inbox_routine as routine, nexus_inbox_adapter as adapter
    mid, tid, _ = exchange(world, nexus)
    monkeypatch.setattr(routine, '_ejer_session', lambda: pytest.fail('latest home lookup retired'))
    first = routine.behandl_ventende(bruger_id='owner')
    periodic = routine.periodisk_kontrol(bruger_id='owner', nu=datetime(2026, 12, 20, 14, tzinfo=UTC))
    assert first['startet'] == periodic['startet'] == 0
    assert first['queued'] == periodic['queued'] == 1
    result = adapter.submit(nexus._load()[mid], owner='owner')
    assert result['status'] == 'deduped'
    assert result['post']['session_id'] == world[3]
    assert result['post']['task_id'] == tid
    assert nexus._load()[mid]['read_status'] == 'unread'
    assert nexus._load()[mid]['processing_status'] == 'pending'
    assert routine.behandl_ventende(bruger_id='owner', start=lambda *_: pytest.fail('injected start'))['aarsag'] == 'injected_start_retired'


@pytest.mark.parametrize('bad', ['chat', 'foreign_peer', 'unrelated_reply', 'revoked', 'changed_routing', 'deleted_home'])
def test_unknown_or_wrong_causal_origin_parks_without_target(world, nexus, bad):
    from core.services import nexus_inbox_adapter as adapter, session_mandate
    mid, _, mandate_id = exchange(world, nexus, sid=world[4] if bad == 'chat' else None,
        peer='external:claude' if bad == 'foreign_peer' else 'external:chatgpt',
        reply_override='missing-outbound' if bad == 'unrelated_reply' else None)
    if bad == 'revoked':
        session_mandate.revoke(mandate_id, reason='fixture revoke')
    if bad == 'changed_routing':
        data = nexus._load()
        data[mid]['task_id'] = 'another-task'
        nexus._save(data)
    if bad == 'deleted_home':
        with world[0].connect() as conn:
            conn.execute('DELETE FROM chat_sessions WHERE session_id=?', (world[3],))
    result = adapter.submit(nexus._load()[mid], owner='owner')
    assert result['status'] == 'parked', result
    assert result['post']['session_id'] == ''


def test_mixed_same_room_sources_keep_separate_homes(world, nexus):
    from core.identity.workspace_context import set_context, reset_context
    from core.services import chat_sessions, nexus_inbox_adapter as adapter
    token = set_context(workspace_name='owner', user_id='owner', role='owner')
    try:
        second = chat_sessions.create_chat_session(kind='code', workspace_kind='container', workspace_root='/fixture/second')['id']
    finally:
        reset_context(token)
    a, _, _ = exchange(world, nexus)
    b, _, _ = exchange(world, nexus, sid=second)
    assert adapter.submit(nexus._load()[a], owner='owner')['post']['session_id'] == world[3]
    assert adapter.submit(nexus._load()[b], owner='owner')['post']['session_id'] == second


def test_completion_receipt_does_not_invent_nexus_processed_or_read(world, nexus, monkeypatch):
    from core.services import nexus_inbox_adapter as adapter, inbox_source_adapters as adapters
    from core.runtime import db_inbox_admission as claims, db_inbox_source_lifecycle as life
    mid, _, _ = exchange(world, nexus)
    monkeypatch.setattr(adapters, 'source_event', real_source_event)
    post = adapter.submit(nexus._load()[mid], owner='owner')['post']
    claim = claims.claim_item(post)['claim']
    assert claims.start_claim(claim)
    assert claims.accept_claim(claim, run_id='nexus-exact-run', session_id=world[3])
    assert life.deliver(claim, run_id='nexus-exact-run', event='accepted')
    assert claims.settle_claim(claim, run_id='nexus-exact-run', outcome='completed')
    assert life.deliver(claim, run_id='nexus-exact-run', event='terminal')
    row = nexus._load()[mid]
    assert row['inbox_turn_outcome'] == 'completed'
    assert row['processing_status'] == 'pending' and row['read_status'] == 'unread'
