"""Timer routing uses a durable side-task binding, never a fallback address."""
from datetime import UTC, datetime, timedelta

from core.services import inbox_binding, side_tasks
from tests import side_task_admission_support as support

world = support.world
lane = support.lane


def _book(tid):
    due = (datetime.now(UTC) + timedelta(minutes=10)).isoformat()
    result = side_tasks.snooze(tid, until=due)
    assert result["status"] == "ok" and result["not_before"] == due
    return result


def test_logbook_cannot_replace_bound_home_and_due_timer_can_start(lane, monkeypatch):
    tid = lane.task()
    with side_tasks.med_laas(side_tasks._STATE_KEY):
        rows = side_tasks._load_all()
        next(r for r in rows if r["side_task_id"] == tid)["arbejds_session"] = "auto-heartbeat-20261213"
        side_tasks._save_all(rows)
    result = _book(tid)
    post = lane.post(tid)
    assert post["kilde_id"] == result["vaekning_id"]
    assert post["session_id"] == lane.code
    assert post["binding"]["due_at"] == result["not_before"]
    assert inbox_binding.decision_for_item(post).reason == "not_due"
    assert lane.wake()["vaekket"] == 0 and not lane.starts

    class AfterDeadline(datetime):
        @classmethod
        def now(cls, tz=UTC):
            return datetime.now(tz) + timedelta(minutes=11)

    monkeypatch.setattr(side_tasks, "datetime", AfterDeadline)
    monkeypatch.setattr(inbox_binding, "datetime", AfterDeadline)
    assert side_tasks.fej_faerdige()["vaagnede_ids"] == [tid]
    assert lane.wake()["vaekket"] == 1
    assert len(lane.starts) == 1 and lane.starts[0]["session_id"] == lane.code
    assert side_tasks.get(tid)["arbejds_run_id"] == lane.starts[0]["run"]


def test_verified_code_session_is_preserved(lane):
    tid = lane.task()
    result = _book(tid)
    post = lane.post(tid)
    assert result["vaekning_id"] == post["kilde_id"]
    assert post["session_id"] == post["permission_session"] == lane.code
    assert post["binding"]["source_id"] == tid
    assert inbox_binding.decision_for_item(post, action="read").allowed


def test_auto_logbook_without_verified_origin_has_no_destination(lane):
    tid = lane.task(supplied="auto-heartbeat-1")
    assert _book(tid)["vaekning_id"] == ""
    post = lane.post(tid)
    assert post["session_id"] == post["permission_session"] == ""
    assert not inbox_binding.decision_for_item(post, action="read").allowed
    assert lane.wake()["vaekket"] == 0 and not lane.starts
