from dataclasses import replace

from core.services.flade_render_ack_state import RunScope
from core.services.flade_ack_connections import AckConnections


def test_scoped_live_connection_offer_rejects_foreign_and_expires():
    now = [1.0]
    broker = AckConnections(clock=lambda: now[0])
    scope = RunScope('user', 'ws', 'session', 'run')
    connection = broker.open(scope)
    ticket = broker.offer(connection, 'surface-1', 1)
    assert ticket is not None
    assert broker.record(replace(scope, principal='foreign'), connection, ticket, 'rendered') == 'rejected'
    assert broker.record(scope, 'other', ticket, 'rendered') == 'rejected'
    assert broker.record(scope, connection, replace(ticket, nonce='bad'), 'rendered') == 'rejected'
    assert broker.record(scope, connection, ticket, 'rendered') == 'accepted'
    assert broker.record(scope, connection, ticket, 'rendered') == 'duplicate'
    broker.close(connection)
    assert broker.record(scope, connection, ticket, 'rendered') == 'rejected'


def test_capacity_and_deadline_do_not_extend_on_replay():
    now = [1.0]
    broker = AckConnections(clock=lambda: now[0], max_connections=1)
    scope = RunScope('user', 'ws', 'session', 'run')
    connection = broker.open(scope)
    assert broker.open(scope) is None
    ticket = broker.offer(connection, 'surface-1', 1)
    now[0] += 1.5
    assert broker.offer(connection, 'surface-1', 1) == ticket
    now[0] += 0.5
    assert broker.record(scope, connection, ticket, 'rendered') == 'expired'


def test_active_failure_is_consumed_only_for_exact_scope_and_server_owned_surface():
    from dataclasses import replace
    from core.services.flade_render_ack_state import RunScope
    from core.services.flade_ack_connections import AckConnections
    scope = RunScope('user', 'ws', 'session', 'run')
    broker = AckConnections()
    conn = broker.open(scope)
    ticket = broker.offer(conn, 'server-surface', 1)
    assert broker.record(scope, conn, ticket, 'render_failed') == 'accepted'
    assert not broker.consume_failure(replace(scope, principal='foreign'), {'server-surface'})
    assert not broker.consume_failure(scope, {'other-surface'})
    assert broker.consume_failure(scope, {'server-surface'})
    assert not broker.consume_failure(scope, {'server-surface'})


def test_active_recovery_ignores_late_and_disconnected_reports():
    from core.services.flade_render_ack_state import RunScope
    from core.services.flade_ack_connections import AckConnections
    now = [0.0]
    scope = RunScope('user', 'ws', 'session', 'run')
    broker = AckConnections(clock=lambda: now[0])
    assert not broker.consume_failure(scope, {'surface'})
    conn = broker.open(scope)
    ticket = broker.offer(conn, 'surface', 1)
    now[0] = 2.0
    assert broker.record(scope, conn, ticket, 'render_failed') == 'expired'
    assert not broker.consume_failure(scope, {'surface'})
    conn2 = broker.open(scope)
    ticket2 = broker.offer(conn2, 'surface', 1)
    assert broker.record(scope, conn2, ticket2, 'render_failed') == 'accepted'
    broker.close(conn2)
    assert not broker.consume_failure(scope, {'surface'})


def test_active_recovery_accepts_only_verified_native_alias():
    from core.services import run_event_log as relay
    from core.services.flade_terminal_provenance import origin, register_detached
    from core.services.flade_render_ack_state import RunScope
    from core.services.flade_ack_connections import AckConnections
    relay.create('wrapper-recovery', 'session-recovery')
    relay.alias('producer-recovery', 'wrapper-recovery')
    source = origin('wrapper-recovery', 'session-recovery', object(), producer_run='producer-recovery')
    register_detached(source)
    broker = AckConnections()
    wire = RunScope('p', 'w', 'session-recovery', 'wrapper-recovery')
    native = RunScope('p', 'w', 'session-recovery', 'producer-recovery')
    conn = broker.open(wire)
    ticket = broker.offer(conn, 'surface-recovery', 1)
    assert broker.record(wire, conn, ticket, 'render_failed') == 'accepted'
    assert broker.consume_failure(RunScope('foreign', 'w', 'session-recovery', 'producer-recovery'), {'surface-recovery'}) is None
    assert broker.consume_failure(native, {'surface-recovery'}) == 'surface-recovery'
    assert broker.was_recovered(wire)


def test_failure_after_final_checkpoint_is_pending_not_accepted():
    from core.services.flade_ack_connections import AckConnections
    from core.services.flade_render_ack_state import RunScope, Ticket
    broker = AckConnections()
    scope = RunScope('p', 'w', 'session', 'run')
    connection = broker.open(scope)
    ticket = broker.offer(connection, 'surface', 1)
    assert broker.consume_failure(scope, {'surface'}, final=True) is None
    assert broker.record(scope, connection, Ticket('surface', 1, 'forged'), 'render_failed') == 'rejected'
    assert broker.record(scope, connection, ticket, 'render_failed') == 'pending_terminal'


def test_concurrent_final_checkpoint_and_failure_have_no_lost_acceptance():
    import threading
    from core.services.flade_ack_connections import AckConnections
    from core.services.flade_render_ack_state import RunScope
    for _ in range(100):
        broker = AckConnections()
        scope = RunScope('p', 'w', 'session', 'run')
        connection = broker.open(scope)
        ticket = broker.offer(connection, 'surface', 1)
        barrier = threading.Barrier(2)
        result = {}
        def checkpoint():
            barrier.wait()
            result['checkpoint'] = broker.consume_failure(scope, {'surface'}, final=True)
        thread = threading.Thread(target=checkpoint)
        thread.start()
        barrier.wait()
        result['ack'] = broker.record(scope, connection, ticket, 'render_failed')
        thread.join(timeout=1)
        assert not thread.is_alive()
        assert (result['ack'], result['checkpoint']) in {('accepted', 'surface'), ('pending_terminal', None)}


def test_final_checkpoint_handles_many_producer_surfaces_without_losing_accepted_failure():
    from core.services.flade_ack_connections import AckConnections
    from core.services.flade_render_ack_state import RunScope
    broker = AckConnections()
    scope = RunScope('p', 'w', 'session', 'run')
    connection = broker.open(scope)
    ticket = broker.offer(connection, 'surface', 1)
    assert broker.record(scope, connection, ticket, 'render_failed') == 'accepted'
    identities = {f'surface-{n}' for n in range(120)} | {'surface'}
    assert broker.consume_failure(scope, identities, final=True) == 'surface'


def test_recovery_capacity_does_not_ack_a_failure_that_cannot_be_consumed():
    from core.services.flade_ack_connections import AckConnections
    from core.services.flade_render_ack_state import RunScope
    broker = AckConnections(clock=lambda: 0.0)
    broker._recovered = {RunScope('p', 'w', 'session', f'old-{i}'):600 for i in range(256)}
    scope = RunScope('p', 'w', 'session', 'run')
    connection = broker.open(scope)
    ticket = broker.offer(connection, 'surface', 1)
    assert broker.record(scope, connection, ticket, 'render_failed') == 'rejected'


def test_second_surface_failure_is_not_acknowledged_after_one_recovery():
    from core.services.flade_ack_connections import AckConnections
    from core.services.flade_render_ack_state import RunScope
    broker = AckConnections()
    scope = RunScope('p', 'w', 'session', 'run')
    connection = broker.open(scope)
    first = broker.offer(connection, 'first', 1)
    second = broker.offer(connection, 'second', 1)
    assert broker.record(scope, connection, first, 'render_failed') == 'accepted'
    assert broker.consume_failure(scope, {'first', 'second'}, final=True) == 'first'
    assert broker.record(scope, connection, second, 'render_failed') == 'rejected'


def test_only_one_failure_can_be_accepted_before_the_checkpoint():
    from core.services.flade_ack_connections import AckConnections
    from core.services.flade_render_ack_state import RunScope
    broker = AckConnections()
    scope = RunScope('p', 'w', 'session', 'run')
    connection = broker.open(scope)
    first = broker.offer(connection, 'first', 1)
    second = broker.offer(connection, 'second', 1)
    assert broker.record(scope, connection, first, 'render_failed') == 'accepted'
    assert broker.record(scope, connection, first, 'render_failed') == 'duplicate'
    assert broker.record(scope, connection, second, 'render_failed') == 'rejected'
    assert broker.consume_failure(scope, {'first', 'second'}, final=True) == 'first'


def test_aliases_share_one_recovery_reservation_in_either_order():
    from core.services import run_event_log as relay
    from core.services.flade_terminal_provenance import origin, register_detached
    relay.create('wrapper-reservation', 'session-reservation')
    relay.alias('producer-reservation', 'wrapper-reservation')
    register_detached(origin('wrapper-reservation', 'session-reservation', object(), producer_run='producer-reservation'))
    a = RunScope('p', 'w', 'session-reservation', 'wrapper-reservation')
    b = RunScope('p', 'w', 'session-reservation', 'producer-reservation')
    for first, second in [(a, b), (b, a)]:
        broker = AckConnections()
        c1, c2 = broker.open(first), broker.open(second)
        t1, t2 = broker.offer(c1, 's1', 1), broker.offer(c2, 's2', 1)
        assert broker.record(first, c1, t1, 'render_failed') == 'accepted'
        assert broker.record(second, c2, t2, 'render_failed') == 'rejected'
