"""The gate's pending result must be readable in the same scope without ACK."""
from tests.inbox_admission_support import world
from tests.test_m4_agent_result_inbox_ack import _make_assignment
from core.identity.workspace_context import set_context, reset_context
from core.services import inbox_view, inbox_view_scope, agent_result_inbox_adapter


def _collect():
    empty = lambda *a: []
    return inbox_view_scope.collect_scoped_inbox('owner', kilder=inbox_view.Kilder(
        poster=empty, vaekninger=empty, jobs=empty, godkendelser=empty,
        side_opgaver=empty, planlagte=empty, gentagende=empty))


def test_read_does_not_ack_and_ack_removes_only_the_block(world):
    from core.services import inbox_gate
    token = set_context(workspace_name='owner',user_id='owner',role='owner',session_id=world[3])
    try:
        asg, message = _make_assignment('owner', world[3])
        snapshot = _collect()
        rows = [r for r in snapshot.items if r.get('source_kind') == 'agent_result']
        assert len(rows) == 1 and rows[0]['source_id'] == asg
        assert rows[0]['occurrence_id'] == message
        assert rows[0]['kraever_handling'] and rows[0]['section'] == 'venter_paa_dig'
        assert 'inbox_ack' in rows[0]['beskrivelse']
        assert inbox_gate.evaluer_inbox_mutation('owner','bash',{'command':'touch x'})['blokeret']
        assert agent_result_inbox_adapter.resolve_authority(asg,message).active
        assert agent_result_inbox_adapter.acknowledge_agent_result(asg)['status'] == 'ok'
        remaining = [r for r in _collect().items if r.get('source_kind') == 'agent_result']
        assert len(remaining) == 1
        assert (remaining[0]['source_id'], remaining[0]['occurrence_id']) == (asg, message)
        assert not remaining[0]['kraever_handling']
        assert not inbox_gate.evaluer_inbox_mutation('owner', 'bash', {'command': 'touch x'})['blokeret']
        assert not agent_result_inbox_adapter.resolve_authority(asg, message).active
    finally:
        reset_context(token)


def test_other_home_and_chat_do_not_show_result(world):
    token=set_context(workspace_name='owner',user_id='owner',role='owner',session_id=world[3])
    try:
        asg,message=_make_assignment('owner',world[3])
        other=set_context(workspace_name='owner',user_id='owner',role='owner',session_id=world[4])
        try:
            snapshot=_collect()
            assert not [r for r in snapshot.items if r.get('source_kind')=='agent_result']
            assert asg not in str(snapshot.sections)
            assert snapshot.coverage['agent_results'].known_total == 0
        finally: reset_context(other)
        assert agent_result_inbox_adapter.resolve_authority(asg,message).active
    finally: reset_context(token)
