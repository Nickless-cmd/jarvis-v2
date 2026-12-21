import pytest
from tests.inbox_admission_support import world


def test_explicit_origin_address_requires_authenticated_context(world):
    from core.identity.workspace_context import set_context, reset_context
    _, _, binding, a, b, _, _ = world
    assert binding.current_inbox_scope() is None
    assert binding.capture_booking_scope(a).session_id == a
    token = set_context(workspace_name='owner', user_id='owner', role='owner', session_id=a)
    try:
        assert binding.capture_booking_scope().session_id == a
        assert binding.capture_booking_scope(b) is None
    finally:
        reset_context(token)


@pytest.mark.parametrize('uid,role,workspace', [('', 'owner', 'owner'),
    ('other', 'member', 'other'), ('owner', 'guest', 'owner'), ('owner', 'owner', 'other')])
def test_forged_booking_context_denied(world, uid, role, workspace):
    from core.identity.workspace_context import set_context, reset_context
    _, _, binding, a, _, _, _ = world
    token = set_context(workspace_name=workspace, user_id=uid, role=role)
    try:
        assert binding.capture_booking_scope(a) is None
    finally:
        reset_context(token)


def test_missing_deleted_or_system_origin_denied(world):
    from core.runtime.db_core import connect
    _, _, binding, a, _, _, _ = world
    assert binding.capture_booking_scope() is None
    assert binding.capture_booking_scope('missing') is None
    with connect() as conn:
        conn.execute('UPDATE chat_sessions SET archived=1 WHERE session_id=?', (a,))
    assert binding.capture_booking_scope(a) is None
