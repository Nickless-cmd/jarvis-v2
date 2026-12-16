"""Fejlet terminalpersistens må aldrig blive til succes i produktionskæden."""
import json
import threading
import time

import pytest

from core.services import in_flight_runs as ifr
from core.services import run_event_log as rel
from core.services import run_stream_replay_store as store

SESSION = "s-terminal-fail"


@pytest.fixture(autouse=True)
def _clean(isolated_runtime, monkeypatch):
    for table in (rel._RUNS, rel._DURABLE_PENDING, rel._ALIASER, rel._ALIASER_OMVENDT):
        table.clear()
    monkeypatch.setattr(rel, "_RETRY_START_S", 0.01)
    monkeypatch.setattr(rel, "_RETRY_MAX_S", 0.02)


def _release(run_id):
    from core.services.flade_surface_provenance import provenance

    item = {"surface_id": "surf-" + run_id, "revision": 1, "block_index": 0,
            "start": 0, "end": 4}
    span = {k: item[k] for k in ("surface_id", "revision", "start", "end")}
    assert provenance.remember(run_id, item["surface_id"], "abcd")
    assert provenance.bind(run_id, run_id, "abcd", [span], [item])
    return "event: system_event\ndata: " + json.dumps({
        "type": "system_event", "kind": "flade_surface_release",
        "payload": {"run_id": run_id, "surfaces": [item]}}) + "\n\n"


class Disk:
    """Lader release-skrivninger lykkes og terminal-skrivninger fejle."""

    def __init__(self, monkeypatch):
        self.broken, self.attempts = True, 0
        real = store.record_frame

        def record(*args, **kwargs):
            if kwargs.get("terminal") and self.broken:
                self.attempts += 1
                raise OSError("disk unavailable")
            return real(*args, **kwargs)

        monkeypatch.setattr(store, "record_frame", record)


def _until(predicate):
    deadline = time.monotonic() + 10
    while not predicate():
        assert time.monotonic() < deadline, "timeout"
        time.sleep(0.01)


def _live(run_id):
    frames, done, _ = rel.read_from(run_id, 0)
    return "".join(frames), done


def test_detached_producer_releases_nothing_until_terminal_is_durable(monkeypatch):
    import core.services.push_dispatcher as push
    import core.services.visible_runs as vr
    import core.services.visible_runs_sse_v2 as v2
    from core.services.visible_runs_sections.detached_run import start_user_run_detached
    from core.services.visible_runs_sections.run_finalization import finalize_in_flight

    disk = Disk(monkeypatch)
    pushed, run_id = [], "visible-" + "a" * 32
    monkeypatch.setattr(push, "on_run_done", pushed.append)
    monkeypatch.setattr(vr, "start_visible_run", lambda **kw: iter(()))

    def translate(_legacy, **kw):
        async def frames():
            yield _release(run_id)
            # Produktionen afregner journalen før terminal-framen.
            finalize_in_flight(run_id=run_id, session_id=SESSION, status="completed")
            yield rel.SYNTHETIC_MESSAGE_STOP
        return frames()

    monkeypatch.setattr(v2, "translate_to_v2", translate)
    ifr.mark_started(run_id=run_id, session_id=SESSION, user_message="x")
    rel.create(run_id, SESSION)
    start_user_run_detached(message="x", session_id=SESSION, run_id=run_id)

    _until(lambda: disk.attempts >= 3)
    text, done = _live(run_id)
    assert "flade_surface_release" in text and "message_stop" not in text
    assert done is False and rel.mark_done(run_id) is False
    rec = ifr.get_record(run_id)
    assert rec["status"] == "running" and rec["completion_pending"] is True
    assert rec["stream_replay"]["terminal"] is False
    assert run_id in rel._DURABLE_PENDING and not pushed

    disk.broken = False
    _until(lambda: pushed)
    text, done = _live(run_id)
    assert done is True and text.count("event: message_stop") == 1
    assert ifr.get_record(run_id)["status"] == "completed"


def test_failure_restart_replay_keeps_evidence_and_retries_once(monkeypatch):
    from core.services.flade_surface_provenance import SurfaceProvenance
    import core.services.flade_surface_provenance as provenance_module

    disk = Disk(monkeypatch)
    run_id = "visible-" + "b" * 32
    ifr.mark_started(run_id=run_id, session_id=SESSION, user_message="x")
    rel.create(run_id, SESSION)
    assert rel.append(run_id, _release(run_id)) is True
    assert rel.append(run_id, rel.SYNTHETIC_MESSAGE_STOP) is False
    ifr.settle_terminal(run_id, status="completed")

    # Genstart: hukommelsen er væk, ejerprocessen er død.
    rel._RUNS.clear()
    rel._DURABLE_PENDING.clear()
    monkeypatch.setattr(provenance_module, "provenance", SurfaceProvenance())
    monkeypatch.setattr(ifr, "owner_still_alive", lambda _: False)
    ifr.settle_recovering(run_id, reason="boot")
    ifr.mark_interrupted(run_id, reason="boot")
    ifr.mark_completed(run_id)
    ifr.mark_started(run_id="visible-next", session_id=SESSION, user_message="y")

    assert store.commit_orphaned_terminals() == 0  # disken fejler stadig
    rec = ifr.get_record(run_id)
    assert rec["status"] == "running" and rec["completion_pending"] is True
    assert "flade_surface_release" in rec["stream_replay"]["frames"][0][1]
    assert _live(run_id) == ("", False)

    disk.broken = False
    assert store.commit_orphaned_terminals() == 1
    assert store.commit_orphaned_terminals() == 0
    text, done = _live(run_id)
    assert done is True and "flade_surface_release" in text
    assert text.count("event: message_stop") == 1
    assert ifr.get_record(run_id)["status"] == "completed"


def test_live_retry_is_idempotent(monkeypatch):
    disk = Disk(monkeypatch)
    run_id = "visible-" + "c" * 32
    ifr.mark_started(run_id=run_id, session_id=SESSION, user_message="x")
    rel.create(run_id, SESSION)
    rel.append(run_id, _release(run_id))
    assert rel.append(run_id, rel.SYNTHETIC_MESSAGE_STOP) is False
    assert rel.retry_terminal(run_id) is False

    disk.broken = False
    assert rel.retry_terminal(run_id) is True
    assert rel.retry_terminal(run_id) is True
    assert rel.append(run_id, rel.SYNTHETIC_MESSAGE_STOP) is True
    assert _live(run_id)[0].count("event: message_stop") == 1
    assert len(ifr.get_record(run_id)["stream_replay"]["frames"]) == 2


def test_autonomous_relay_does_not_finish_before_terminal_is_durable(monkeypatch):
    from core.services import run_follow
    from core.services.autonomous_frame_relay import AutonomousFrameRelay

    disk = Disk(monkeypatch)
    run_id = "autonomous-" + "d" * 32
    followed, ended = [], []
    monkeypatch.setattr(run_follow, "publish_follow_frame", lambda _s, f: followed.append(f))
    monkeypatch.setattr(run_follow, "end_follow", ended.append)
    monkeypatch.setattr(run_follow, "begin_follow", lambda *_: None)
    ifr.mark_started(run_id=run_id, session_id=SESSION, user_message="x")
    relay = AutonomousFrameRelay(run_id, SESSION, legacy_follow=True)
    relay.register()
    relay.publish(_release(run_id))
    relay.publish(rel.SYNTHETIC_MESSAGE_STOP)

    finisher = threading.Thread(target=relay.finish, daemon=True)
    finisher.start()
    _until(lambda: disk.attempts >= 3)
    assert finisher.is_alive() and not ended and len(followed) == 1
    assert _live(run_id)[1] is False

    disk.broken = False
    finisher.join(10)
    assert not finisher.is_alive() and ended == [SESSION]
    assert followed[-1] == rel.SYNTHETIC_MESSAGE_STOP
    assert _live(run_id)[1] is True
