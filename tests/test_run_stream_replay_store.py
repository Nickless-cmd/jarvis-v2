"""Terminal-commit i run_stream_replay_store: idempotens og ejerskab."""
from core.services import in_flight_runs as ifr
from core.services import run_stream_replay_store as store

STOP = 'event: message_stop\ndata: {"type": "message_stop"}\n\n'


def _pending_run(run_id):
    ifr.mark_started(run_id=run_id, session_id="s", user_message="x")
    assert store.record_frame(run_id, replay_run_id=run_id, session_id="s",
                              frame_index=0, frame="release")
    ifr.settle_terminal(run_id, status="completed")


def test_terminal_commit_is_idempotent_and_releases_completion(isolated_runtime):
    _pending_run("r-idem")
    assert ifr.get_record("r-idem")["status"] == "running"
    args = dict(replay_run_id="r-idem", session_id="s", frame_index=1,
                frame=STOP, terminal=True)
    assert store.record_frame("r-idem", **args) is True
    assert store.record_frame("r-idem", **args) is True
    assert len(store.load("r-idem")["frames"]) == 2
    assert ifr.get_record("r-idem")["status"] == "completed"


def test_orphan_commit_leaves_a_living_producer_alone(isolated_runtime):
    _pending_run("r-live")  # ejeren er denne proces
    assert store.commit_orphaned_terminals() == 0
    assert store.load("r-live") is None
    assert ifr.get_record("r-live")["completion_pending"] is True
