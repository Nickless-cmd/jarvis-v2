from datetime import UTC, datetime, timedelta

import pytest

from core.services import autonomous_side_task_dispatcher as dispatcher
from core.services import side_tasks
from tests import side_task_admission_support as support

world = support.world
lane = support.lane


@pytest.fixture(autouse=True)
def _budget(monkeypatch):
    monkeypatch.setattr(dispatcher, "_daily_budget_allows", lambda: True)
    monkeypatch.setattr(dispatcher, "_note_daily_start", lambda _task_id: None)


def _state(monkeypatch):
    rows = []
    monkeypatch.setattr(side_tasks, "load_json", lambda _key, _default: list(rows))
    monkeypatch.setattr(
        side_tasks, "save_json", lambda _key, value: rows.__setitem__(slice(None), value),
    )
    return rows


def test_plain_side_task_is_never_claimed(monkeypatch):
    _state(monkeypatch)
    side_tasks.flag(title="Manuel", prompt="Vent på Bjørn")
    assert side_tasks.claim_autonomous(worker_id="worker-1") is None


def test_explicit_inspection_task_can_be_claimed_once(monkeypatch):
    rows = _state(monkeypatch)
    task_id = side_tasks.flag(
        title="Undersøg", prompt="Find årsagen", autonomy_mode="inspect",
    )["side_task_id"]

    claimed = side_tasks.claim_autonomous(worker_id="worker-1")

    assert claimed is not None and claimed["side_task_id"] == task_id
    assert claimed["status"] == "activated"
    assert claimed["autonomy_lease_owner"] == "worker-1"
    assert side_tasks.claim_autonomous(worker_id="worker-2") is None
    assert rows[0]["autonomy_attempts"] == 1


def test_expired_lease_can_be_reclaimed(monkeypatch):
    rows = _state(monkeypatch)
    side_tasks.flag(title="Undersøg", prompt="Find årsagen", autonomy_mode="inspect")
    first = side_tasks.claim_autonomous(worker_id="worker-1", lease_minutes=1)
    rows[0]["autonomy_lease_until"] = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()

    second = side_tasks.claim_autonomous(worker_id="worker-2", lease_minutes=1)

    assert first and second
    assert second["autonomy_lease_owner"] == "worker-2"
    assert rows[0]["autonomy_attempts"] == 2


def test_three_expired_attempts_are_escalated_once(monkeypatch):
    rows = _state(monkeypatch)
    side_tasks.flag(title="Undersøg", prompt="Find årsagen", autonomy_mode="inspect")
    rows[0].update({
        "status": "activated",
        "autonomy_attempts": 3,
        "autonomy_lease_owner": "old-worker",
        "autonomy_lease_until": (datetime.now(UTC) - timedelta(minutes=1)).isoformat(),
    })
    reported = []
    monkeypatch.setattr(
        "core.services.background_attention.report_background_outcome",
        lambda **kwargs: reported.append(kwargs) or {"inbox": "ok"},
    )

    dispatcher._report_exhausted()
    dispatcher._report_exhausted()

    assert len(reported) == 1
    assert rows[0].get("autonomy_exhausted_reported_at")


def test_runtime_budget_stops_tools_after_ceiling(monkeypatch):
    from core.services import run_autonomy_context as context

    token = context.set_autonomous(True)
    context.set_run_identity("run-budget", "side-task-inspect")
    context.set_autonomous_budget(max_tool_calls=2, max_seconds=60)
    try:
        assert context.consume_autonomous_tool_budget() is True
        assert context.consume_autonomous_tool_budget() is True
        assert context.consume_autonomous_tool_budget() is False
        assert context.autonomous_budget_state()["tool_calls_used"] == 2
    finally:
        context.set_run_identity("", "")
        context.reset_autonomous(token)


def test_dispatcher_starts_one_task_only_when_idle(lane):
    first, second = lane.task(), lane.task()
    lane.idle = False
    result = dispatcher.dispatch_one()
    assert result["queued"] == 1 and result["started"] == 0
    assert result["side_task_id"] in {first, second}
    tid = result["side_task_id"]
    assert lane.post(tid)["admission_state"] == "bound"
    assert lane.wake()["vaekket"] == 0
    assert not lane.starts and not lane.charged
    lane.idle = True
    assert lane.wake()["vaekket"] == 1
    assert len(lane.starts) == 1 and lane.charged == [tid]
    start = lane.starts[0]
    assert start["origin"] == "side-task-inspect" and start["task_id"] == tid
    assert "STOPREGLER" in start["text"]
    assert side_tasks.get(({first, second} - {tid}).pop())["status"] == "pending"


def test_dispatch_callbacks_own_running_and_exit_state(lane):
    tid = lane.task()
    assert dispatcher.dispatch_one()["side_task_id"] == tid
    assert lane.wake()["vaekket"] == 1
    start, = lane.starts
    task = side_tasks.get(tid)
    assert task["status"] == "running" and task["arbejds_run_id"] == start["run"]
    assert task["arbejds_session"] == lane.code
    assert lane.post(tid)["admission_state"] == "accepted"
    finish = start["completion_callback"]
    finish(visible_run_id="wrong-run", outcome="failed", error="timeout")
    assert side_tasks.get(tid)["status"] == "running"
    finish(visible_run_id=start["run"], outcome="failed", error="timeout")
    assert side_tasks.get(tid)["status"] == "failed"
    post = lane.post(tid)
    assert post["admission_state"] == "terminal" and post["afgjort_grund"] == "failed"


def test_rejected_start_releases_claim(lane):
    tid = lane.task()
    lane.accept = False
    dispatcher.dispatch_one()
    result = lane.wake()
    assert result["vaekket"] == 0 and result["denials"] == ["start_rejected"]
    assert len(lane.starts) == 1 and not lane.charged
    post = lane.post(tid)
    assert post["admission_state"] == "bound" and not post["claim_token"]
    assert not side_tasks.get(tid).get("autonomy_lease_owner")
    lane.accept = True
    assert lane.wake()["vaekket"] == 1
    assert lane.charged == [tid] and side_tasks.get(tid)["autonomy_attempts"] == 1


def test_only_bound_code_home_receives_run_not_latest_chat(lane):
    tid = lane.task()
    assert dispatcher.dispatch_one()["side_task_id"] == tid
    assert not lane.starts
    assert lane.wake()["vaekket"] == 1
    start, = lane.starts
    assert start["session_id"] == start["permission_session"] == lane.code != lane.chat
    assert start["force_user_id"] == "owner" and start["tool_scope"] == "code"


@pytest.mark.parametrize("address", ["", "disc-origin", "telegram-origin"])
def test_missing_or_external_origin_never_borrows_a_conversation(lane, address):
    tid = lane.task()
    with side_tasks.med_laas(side_tasks._STATE_KEY):
        rows = side_tasks._load_all()
        record = next(r for r in rows if r["side_task_id"] == tid)
        record["session_id"] = record["origin_session_id"] = address
        if not address:
            record.pop("inbox_origin")
        side_tasks._save_all(rows)
    assert dispatcher.dispatch_one()["queued"] == 0
    post = lane.post(tid)
    assert post["session_id"] == "" and post["admission_state"] == "unassigned"
    assert lane.wake()["vaekket"] == 0 and not lane.starts
