"""Chat cannot receive side tasks. Even the authorized Code home must be idle.

The canonical inbox replaced creation of an arbitrary auto-* background silo.
Neither a session prefix nor a quiet conversation establishes authority.
"""
import pytest

from core.services import autonomous_side_task_dispatcher as dispatcher
from core.services import run_event_log, side_tasks
from tests import side_task_admission_support as support

world = support.world
lane = support.lane


def test_active_code_turn_blocks_until_finished(lane):
    tid = lane.task()
    run_event_log.create("user-turn", lane.code)
    assert dispatcher.dispatch_one()["side_task_id"] == tid
    result = lane.wake()
    assert result["vaekket"] == 0 and result["denials"] == ["session_busy"]
    assert lane.post(tid)["admission_state"] == "bound"
    assert not lane.starts and not lane.charged
    assert run_event_log.mark_done("user-turn")
    assert lane.wake()["vaekket"] == 1
    assert len(lane.starts) == 1 and lane.starts[0]["session_id"] == lane.code
    assert lane.charged == [tid]


@pytest.mark.parametrize("busy", [True, False])
def test_chat_origin_cannot_start_even_after_becoming_idle(lane, busy):
    tid = lane.task(sid=lane.chat)
    if busy:
        run_event_log.create("live-chat", lane.chat)
    result = dispatcher.dispatch_one()
    assert result["started"] == result["queued"] == 0
    post = lane.post(tid)
    assert post["admission_state"] == "unassigned" and not post["session_id"]
    assert lane.wake()["vaekket"] == 0
    if busy:
        assert run_event_log.mark_done("live-chat")
    assert lane.wake()["vaekket"] == 0 and not lane.starts
    assert side_tasks.get(tid)["status"] == "pending"


def test_auto_logbook_never_displaces_the_verified_code_home(lane):
    tid = lane.task()
    with side_tasks.med_laas(side_tasks._STATE_KEY):
        rows = side_tasks._load_all()
        record = next(r for r in rows if r["side_task_id"] == tid)
        record["arbejds_session"] = "auto-work-20261126"
        side_tasks._save_all(rows)
    assert dispatcher.dispatch_one()["side_task_id"] == tid
    assert lane.wake()["vaekket"] == 1
    assert side_tasks.get(tid)["arbejds_session"] == lane.code
    assert lane.starts[0]["session_id"] == lane.code


@pytest.mark.parametrize("address", ["disc-origin", "auto-heartbeat-1", "telegram-source"])
def test_supplied_address_cannot_replace_authenticated_identity(lane, address):
    tid = lane.task(supplied=address)
    assert dispatcher.dispatch_one()["queued"] == 0
    post = lane.post(tid)
    assert not post["session_id"] and not post["binding"]
    assert lane.wake()["vaekket"] == 0 and not lane.starts


def test_session_kind_alone_does_not_authorize_another_code_home(lane):
    from core.services import chat_sessions
    other = chat_sessions.create_chat_session(
        kind="code", workspace_kind="container", workspace_root="/fixture/other",
    )["id"]
    assert other != lane.code
    tid = lane.task(supplied=other)
    assert dispatcher.dispatch_one()["queued"] == 0
    assert not lane.post(tid)["session_id"]
    assert lane.wake()["vaekket"] == 0 and not lane.starts
