"""Retained offer observations are partial and never ACK authority."""
import pytest

from core.services.flade_ack_observation import retained_cohort_locked
from core.services.flade_render_ack_state import RunScope


class _Conn:
    def __init__(self, rows, in_transaction=True):
        self.rows = rows
        self.in_transaction = in_transaction

    def execute(self, sql, params=()):
        return self

    def fetchall(self):
        return self.rows


@pytest.fixture
def no_verify(monkeypatch):
    monkeypatch.setattr("core.services.routine_pause_authority_epoch.verify_shared", lambda conn: None)


def test_requires_authorized_snapshot_and_scope():
    scope = RunScope("p1", "w1", "s1", "r1")
    with pytest.raises(ValueError):
        retained_cohort_locked(_Conn([], in_transaction=False), scope)
    with pytest.raises(ValueError):
        retained_cohort_locked(_Conn([]), {"principal": "p1"})


def test_unknown_outcomes_are_counted_as_unknown(no_verify):
    scope = RunScope("p1", "w1", "s1", "r1")
    conn = _Conn([("rendered", 2), ("weird", 1), ("interactive_ready", 3)])
    result = retained_cohort_locked(conn, scope)
    assert result["coverage"] == "partial"
    assert result["total_offers"] is None
    assert result["retained"] == 6
    assert result["client_reports"] == {
        "unknown": 1, "rendered": 2, "interactive_ready": 3, "render_failed": 0,
    }
