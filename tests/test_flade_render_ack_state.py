"""Bounded client-reported render evidence; never a source of backend success."""

from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor

import pytest

from core.services import flade_render_ack_state as ack


@pytest.fixture
def scope():
    return ack.RunScope(principal="user-a", workspace="ws-a", session="session-a", run="run-a")


@pytest.fixture
def clock():
    return [100.0]


def test_disabled_and_invalid_deadlines_fail_closed(scope, clock):
    disabled = ack.RenderAckRun(scope, enabled=False, clock=lambda: clock[0])
    assert disabled.create_surface() is None
    run = ack.RenderAckRun(scope, enabled=True, clock=lambda: clock[0])
    surface = run.create_surface()
    for deadline in (0, -1, 2.01, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            run.offer(surface, "connection-a", deadline_seconds=deadline)


def test_ack_is_bound_to_exact_scope_connection_revision_and_nonce(scope, clock):
    run = ack.RenderAckRun(scope, enabled=True, clock=lambda: clock[0])
    surface = run.create_surface()
    ticket = run.offer(surface, "connection-a", deadline_seconds=2)
    for other_scope in (replace(scope, principal="user-b"), replace(scope, workspace="ws-b"),
                        replace(scope, session="session-b"), replace(scope, run="run-b")):
        assert run.record(other_scope, "connection-a", ticket, "rendered") == "rejected"
    assert run.record(scope, "connection-b", ticket, "rendered") == "rejected"
    assert run.record(scope, "connection-a", replace(ticket, nonce="forged"), "rendered") == "rejected"
    assert run.record(scope, "connection-a", replace(ticket, nonce="æ"), "rendered") == "rejected"
    assert run.record(scope, "connection-a", replace(ticket, surface_id=[]), "rendered") == "rejected"
    assert run.record(scope, "connection-a", replace(ticket, revision=2), "rendered") == "rejected"
    assert run.record(scope, "connection-a", replace(ticket, revision=True), "rendered") == "rejected"
    assert run.record(scope, "connection-a", ticket, "rendered") == "accepted"
    assert run.record(scope, "connection-a", ticket, "rendered") == "duplicate"
    assert run.record(scope, "connection-a", ticket, "interactive_ready") == "accepted"
    assert run.record(scope, "connection-a", ticket, "rendered") == "rejected"


def test_reoffering_cannot_extend_deadline(scope, clock):
    run = ack.RenderAckRun(scope, enabled=True, clock=lambda: clock[0])
    surface = run.create_surface()
    ticket = run.offer(surface, "a", deadline_seconds=1)
    clock[0] += 0.9
    assert run.offer(surface, "a", deadline_seconds=2) == ticket
    clock[0] += 0.1
    assert run.record(scope, "a", ticket, "rendered") == "expired"


def test_disconnect_revokes_ticket_and_connection_cannot_be_reused(scope, clock):
    run = ack.RenderAckRun(scope, enabled=True, clock=lambda: clock[0])
    surface = run.create_surface()
    ticket = run.offer(surface, "connection-a", deadline_seconds=2)
    run.disconnect("connection-a")
    assert run.record(scope, "connection-a", ticket, "rendered") == "rejected"
    with pytest.raises(ValueError):
        run.offer(surface, "connection-a", deadline_seconds=2)
    replacement = run.offer(surface, "connection-b", deadline_seconds=2)
    assert run.record(scope, "connection-b", replacement, "rendered") == "accepted"


def test_timeout_new_revision_and_terminal_are_not_success(scope, clock):
    run = ack.RenderAckRun(scope, enabled=True, clock=lambda: clock[0])
    surface = run.create_surface()
    old = run.offer(surface, "a", deadline_seconds=2)
    clock[0] += 2
    assert run.status(scope, "a", old) == "ack_timeout"
    assert run.record(scope, "a", old, "rendered") == "expired"
    revision = run.revise(surface)
    assert revision == 2
    current = run.offer(surface, "a", deadline_seconds=2)
    assert run.record(scope, "a", old, "rendered") == "rejected"
    run.close()
    assert run.record(scope, "a", current, "render_failed") == "closed"
    assert run.create_surface() is None


def test_two_clients_have_independent_evidence_and_bounded_capacity(scope, clock):
    run = ack.RenderAckRun(scope, enabled=True, clock=lambda: clock[0], max_surfaces=1, max_connections=2)
    surface = run.create_surface()
    a = run.offer(surface, "a", deadline_seconds=2)
    b = run.offer(surface, "b", deadline_seconds=2)
    assert run.record(scope, "a", a, "render_failed") == "accepted"
    assert run.record(scope, "b", b, "rendered") == "accepted"
    assert run.status(scope, "a", a) == "render_failed"
    assert run.status(scope, "b", b) == "rendered"
    with pytest.raises(ack.CapacityExceeded):
        run.offer(surface, "c", deadline_seconds=2)
    with pytest.raises(ack.CapacityExceeded):
        run.create_surface()


def test_concurrent_duplicate_reports_have_one_accepted_transition(scope, clock):
    run = ack.RenderAckRun(scope, enabled=True, clock=lambda: clock[0])
    surface = run.create_surface()
    ticket = run.offer(surface, "connection-a", deadline_seconds=2)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: run.record(scope, "connection-a", ticket, "rendered"), range(32)))
    assert results.count("accepted") == 1
    assert results.count("duplicate") == 31


def test_feature_flag_is_off_when_unset_or_unreadable(monkeypatch):
    from core.services import canonical_token_authority
    monkeypatch.setattr(canonical_token_authority, "writer_enabled", lambda: True)
    monkeypatch.setattr(ack, "_read_flag", lambda: None)
    assert not ack.enabled()
    monkeypatch.setattr(ack, "_read_flag", lambda: "on")
    assert ack.enabled()
    monkeypatch.setattr(canonical_token_authority, "writer_enabled", lambda: False)
    assert not ack.enabled()

    def broken_writer():
        raise RuntimeError("unavailable")

    monkeypatch.setattr(canonical_token_authority, "writer_enabled", broken_writer)
    assert not ack.enabled()

    def broken():
        raise RuntimeError("unavailable")

    monkeypatch.setattr(ack, "_read_flag", broken)
    assert not ack.enabled()


def test_closed_run_exposes_closed_status_only_for_its_valid_ticket(scope, clock):
    run = ack.RenderAckRun(scope, enabled=True, clock=lambda: clock[0])
    surface = run.create_surface()
    ticket = run.offer(surface, 'a', deadline_seconds=2)
    assert run.record(scope, 'a', ticket, 'rendered') == 'accepted'
    run.close()
    assert run.status(scope, 'a', ticket) == 'closed'
    assert run.status(replace(scope, principal='other'), 'a', ticket) == 'rejected'
    assert run.status(scope, 'a', replace(ticket, nonce='bad')) == 'rejected'


def test_closed_run_record_does_not_disclose_status_to_foreign_ticket(scope, clock):
    run = ack.RenderAckRun(scope, enabled=True, clock=lambda: clock[0])
    surface = run.create_surface()
    ticket = run.offer(surface, 'a', deadline_seconds=2)
    run.close()
    assert run.record(replace(scope, principal='other'), 'a', ticket, 'rendered') == 'rejected'
    assert run.record(scope, 'a', replace(ticket, nonce='bad'), 'rendered') == 'rejected'
    assert run.record(scope, 'a', ticket, 'rendered') == 'closed'


def test_server_release_identity_must_be_explicitly_bound_to_ack_run(scope, clock):
    run = ack.RenderAckRun(scope, enabled=True, clock=lambda: clock[0])
    foreign_id = 'surface-from-server-release-123456'
    with pytest.raises(ValueError):
        run.offer(foreign_id, 'a', deadline_seconds=2)
    assert run.bind_surface(foreign_id, 1) is True
    assert run.bind_surface(foreign_id, 1) is False
    ticket = run.offer(foreign_id, 'a', deadline_seconds=2)
    assert ticket.surface_id == foreign_id
    assert run.record(scope, 'a', ticket, 'rendered') == 'accepted'
    with pytest.raises(ValueError):
        run.bind_surface(foreign_id, 2)
