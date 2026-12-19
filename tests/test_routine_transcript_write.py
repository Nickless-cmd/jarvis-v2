"""Routine-transskript: ejerskabsværn og livscyklus."""
import pytest

from core.services.routine_transcript_write import PreparedRoutineTranscript


class _Conn:
    def __init__(self, row=None):
        self.row = row

    def execute(self, *a, **k):
        row = self.row
        return type("R", (), {"fetchone": lambda self: row})()


def _prepared(**kw):
    base = dict(
        run_id="run-1", holder="holder-1", generation=1, session_id="sess-1",
        owner="owner-1", role="owner", workspace="bjorn", discord_stamp=b"",
        member=None, instruction="", result="", timestamp="2026-12-16T08:00:00+00:00",
        events=[], keys={}, members=[], prepared_contents=[], handle=None,
    )
    base.update(kw)
    return PreparedRoutineTranscript(**base)


def test_write_rejects_when_ownership_changed(monkeypatch):
    monkeypatch.setattr("core.services.routine_attachment_authority._claim",
                        lambda conn, run_id, holder, gen: ("other-owner", "routine-1"))
    monkeypatch.setattr("core.services.routine_session.routine_session_id",
                        lambda rid: "sess-1")
    with pytest.raises(ValueError, match="routine transcript ownership changed"):
        _prepared().write(_Conn())


def test_write_rejects_when_session_belongs_to_another_owner(monkeypatch):
    monkeypatch.setattr("core.services.routine_attachment_authority._claim",
                        lambda conn, run_id, holder, gen: ("owner-1", "routine-1"))
    monkeypatch.setattr("core.services.routine_session.routine_session_id",
                        lambda rid: "sess-1")
    with pytest.raises(ValueError, match="routine transcript ownership changed"):
        _prepared().write(_Conn())


def test_finish_is_a_noop_before_anything_is_written():
    p = _prepared()
    p.finish()
    assert p.written is False


def test_close_closes_the_session_handle():
    class H:
        closed = False

        def close(self):
            self.closed = True

    h = H()
    _prepared(handle=h).close()
    assert h.closed is True


def test_defaults_are_not_written():
    p = _prepared()
    assert p.written is False and p.ledger_written == 0 and p.mode == ""
