"""Behavioral trust outcomes: recovery must not hide independent failures."""
import pytest
from core.services.visible_run_trust import RunTrustEvidence
from core.services import model_trust


def test_recovered_hollow_promise_is_clean():
    evidence = RunTrustEvidence()
    evidence.mark('hollow_pending')
    evidence.hollow_outcome(tool_calls=1)
    assert not evidence.degenerated('completed')


@pytest.mark.parametrize('status', ['failed', 'interrupted', 'cancelled'])
def test_recovered_nudge_does_not_hide_terminal_failure(status):
    evidence = RunTrustEvidence()
    evidence.mark('hollow_pending')
    evidence.hollow_outcome(tool_calls=1)
    assert evidence.degenerated(status)


@pytest.mark.parametrize('reason', ['no_progress', 'hollow_exhausted', 'pending_tool_intent'])
def test_hollow_recovery_preserves_other_causes(reason):
    evidence = RunTrustEvidence()
    evidence.mark(reason)
    evidence.mark('hollow_pending')
    evidence.hollow_outcome(tool_calls=1)
    assert evidence.degenerated('completed')


def test_no_followthrough_and_repeated_promises_remain_degenerated():
    evidence = RunTrustEvidence()
    evidence.mark('hollow_pending')
    evidence.hollow_outcome(tool_calls=0)
    assert evidence.degenerated('completed')
    evidence.hollow_outcome(tool_calls=1)
    evidence.mark('hollow_pending')
    assert evidence.degenerated('completed')


def test_recovered_nudge_advances_existing_streak_without_overriding_pin(isolated_runtime, monkeypatch):
    monkeypatch.setattr(model_trust, '_PROMOTE_THRESHOLD', 2)
    model_trust.record_run_outcome('trust-fixture', degenerated=False)
    model_trust.set_pin('trust-fixture', 'weak')
    evidence = RunTrustEvidence()
    evidence.mark('hollow_pending')
    evidence.hollow_outcome(tool_calls=2)
    evidence.record('trust-fixture', status='completed')
    assert model_trust.earned_strength('trust-fixture') == 'strong'
    assert model_trust.model_strength('trust-fixture') == 'weak'
    model_trust.set_pin('trust-fixture', 'auto')
    assert model_trust.model_strength('trust-fixture') == 'strong'
