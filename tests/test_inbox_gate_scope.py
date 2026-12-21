"""Real durable attention rows cannot gate another session or bypass by transport."""
from datetime import UTC, datetime, timedelta
from dataclasses import replace
import pytest
from tests.inbox_admission_support import world, register

@pytest.fixture
def attention(world, monkeypatch):
    from core.identity.workspace_context import set_context, reset_context
    from core.services import inbox_gate as gate
    db, storage, binding, a, b, state, add = world
    # This suite isolates ordinary attention; agent prerequisites have their own tests.
    monkeypatch.setattr(gate, '_agent_kvittering_gate', lambda *args: None)
    token = set_context(workspace_name='owner', user_id='owner', role='owner', session_id=a)
    def post(sid=a, source='own', **kw):
        auth = add('self_wakeup', sid=sid, source=source, **kw)
        row = register(world, auth)['post']
        with storage.connect() as conn:
            conn.execute("UPDATE inbox_items SET kraever_handling=1,verificeret_ejer='jarvis',paamindelser=2 WHERE kilde_id=?", (row['id'],))
        return auth, row['id']
    yield gate, post, state, a, b
    reset_context(token)


def test_other_session_cannot_block_current_attention(attention):
    gate, post, _, _, b = attention
    _, foreign = post(b)
    result = gate.evaluer_inbox_mutation('owner', 'edit_file', {'path': '/fixture/x'}, tur='turn')
    assert result['blokeret'] is False
    assert foreign not in result['poster'] and foreign not in result['varsel']


@pytest.mark.parametrize('tool,args', [
    ('edit_file', {'path': '/fixture/x'}), ('bash', {'command': 'touch /fixture/x'}),
    ('bash_session_run', {'command': 'touch /fixture/x'}),
    ('operator_bash_session_run', {'command': 'touch /fixture/x'}),
    ('run_code', {'code': "open('/fixture/x','w').write('x')"}),
])
def test_same_proven_blocker_denies_equivalent_mutation(attention, tool, args):
    gate, post, _, _, _ = attention
    _, own = post()
    r = gate.evaluer_inbox_mutation('owner', tool, args, tur='turn')
    assert r['blokeret'] is True and own in r['poster']


@pytest.mark.parametrize('tool,args', [('read_file', {'path': '/fixture/x'}), ('bash_session_run', {'command': 'ls /fixture'}), ('inbox', {}), ('inbox_ack', {'id': 'x'})])
def test_safe_read_and_recovery_remain_available(attention, tool, args):
    gate, post, _, _, _ = attention
    post()
    assert gate.evaluer_inbox_mutation('owner', tool, args)['blokeret'] is False


def test_future_and_revoked_rows_do_not_gate(attention):
    gate, post, state, _, _ = attention
    auth, _ = post(due_at=(datetime.now(UTC)+timedelta(days=1)).isoformat())
    assert gate.evaluer_inbox_mutation('owner', 'edit_file', {})['blokeret'] is False
    state[(auth.source_id, auth.occurrence_id)] = replace(auth, due_at='', active=False)
    assert gate.evaluer_inbox_mutation('owner', 'edit_file', {})['blokeret'] is False


def test_missing_current_session_is_unknown_not_global_lock(attention):
    from core.identity.workspace_context import set_context, reset_context
    gate, post, _, _, _ = attention
    _, pid = post()
    token = set_context(workspace_name='owner', user_id='owner', role='owner', session_id='')
    try:
        result = gate.evaluer_inbox_mutation('owner', 'edit_file', {})
        assert result['blokeret'] is False and pid not in result['poster']
        assert result.get('coverage') == 'unknown'
    finally: reset_context(token)
