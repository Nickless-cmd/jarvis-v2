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
    for table in (rel._RUNS, rel._DURABLE_PENDING, rel._UNPERSISTED, rel._ALIASER, rel._ALIASER_OMVENDT):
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
    """Lader release-skrivninger lykkes og terminal-skrivninger fejle.

    ``release=True`` får også release-skrivningerne til at fejle.
    """

    def __init__(self, monkeypatch, release=False):
        self.broken, self.attempts = True, 0
        real = store.record_frame

        def record(*args, **kwargs):
            if (release or kwargs.get("terminal")) and self.broken:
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


def _detached(monkeypatch, run_id):
    """Produktionskæden hvor ALLEREDE første record_frame (release) fejler."""
    import core.services.push_dispatcher as push
    import core.services.visible_runs as vr
    import core.services.visible_runs_sse_v2 as v2
    from core.services.visible_runs_sections.detached_run import start_user_run_detached
    from core.services.visible_runs_sections.run_finalization import finalize_in_flight

    disk, pushed = Disk(monkeypatch, release=True), []
    monkeypatch.setattr(push, "on_run_done", pushed.append)
    monkeypatch.setattr(vr, "start_visible_run", lambda **kw: iter(()))

    def translate(_legacy, **kw):
        async def frames():
            yield _release(run_id)
            finalize_in_flight(run_id=run_id, session_id=SESSION, status="completed")
            yield rel.SYNTHETIC_MESSAGE_STOP
        return frames()

    monkeypatch.setattr(v2, "translate_to_v2", translate)
    ifr.mark_started(run_id=run_id, session_id=SESSION, user_message="x")
    rel.create(run_id, SESSION)
    start_user_run_detached(message="x", session_id=SESSION, run_id=run_id)
    _until(lambda: disk.attempts >= 4)
    return disk, pushed


def test_first_write_failure_blocks_chain_until_release_and_terminal_saved(monkeypatch):
    run_id = "visible-" + "e" * 32
    disk, pushed = _detached(monkeypatch, run_id)

    assert _live(run_id) == ("", False) and rel.mark_done(run_id) is False
    rec = ifr.get_record(run_id)
    assert rec["status"] == "running" and rec["completion_pending"] is True
    assert rec["stream_replay"]["release_missing"] is True and not pushed

    disk.broken = False
    _until(lambda: pushed)
    text, done = _live(run_id)
    assert done is True and text.count("event: message_stop") == 1
    assert text.count('"kind": "flade_surface_release"') == 1
    assert text.index("flade_surface_release") < text.index("message_stop")
    rec = ifr.get_record(run_id)
    assert rec["status"] == "completed" and "release_missing" not in rec["stream_replay"]
    assert [i for i, _ in rec["stream_replay"]["frames"]] == [0, 1]


def test_first_write_failure_restart_replay_never_becomes_success(monkeypatch):
    run_id = "visible-" + "f" * 32
    ifr.mark_started(run_id=run_id, session_id=SESSION, user_message="x")
    rel.create(run_id, SESSION)
    disk = Disk(monkeypatch, release=True)
    assert rel.append(run_id, _release(run_id)) is False
    assert rel.append(run_id, rel.SYNTHETIC_MESSAGE_STOP) is False
    ifr.settle_terminal(run_id, status="completed")

    rel._RUNS.clear()
    rel._DURABLE_PENDING.clear()
    rel._UNPERSISTED.clear()
    monkeypatch.setattr(ifr, "owner_still_alive", lambda _: False)
    disk.broken = False
    ifr.settle_recovering(run_id, reason="boot")
    ifr.mark_completed(run_id)
    ifr.settle_terminal(run_id, status="completed")

    assert store.commit_orphaned_terminals() == 0
    rec = ifr.get_record(run_id)
    assert rec["status"] == "running" and rec["completion_pending"] is True
    assert _live(run_id) == ("", False)


def test_unwritable_marker_is_written_at_settlement(monkeypatch):
    run_id = "visible-" + "1" * 32
    ifr.mark_started(run_id=run_id, session_id=SESSION, user_message="x")
    rel.create(run_id, SESSION)
    Disk(monkeypatch, release=True)

    def fail_marker(*args, **kwargs):
        raise OSError("disk unavailable")

    monkeypatch.setattr(store, "mark_release_missing", fail_marker)
    assert rel.append(run_id, _release(run_id)) is False
    assert "stream_replay" not in ifr.get_record(run_id)
    ifr.settle_terminal(run_id, status="completed")
    rec = ifr.get_record(run_id)
    assert rec["status"] == "running" and rec["stream_replay"]["release_missing"] is True


def test_autonomous_relay_follows_nothing_unpersisted(monkeypatch):
    from core.services import run_follow
    from core.services.autonomous_frame_relay import AutonomousFrameRelay

    disk = Disk(monkeypatch, release=True)
    run_id = "autonomous-" + "2" * 32
    followed, ended = [], []
    monkeypatch.setattr(run_follow, "publish_follow_frame", lambda _s, f: followed.append(f))
    monkeypatch.setattr(run_follow, "end_follow", ended.append)
    monkeypatch.setattr(run_follow, "begin_follow", lambda *_: None)
    ifr.mark_started(run_id=run_id, session_id=SESSION, user_message="x")
    relay = AutonomousFrameRelay(run_id, SESSION, legacy_follow=True)
    relay.register()
    release = _release(run_id)
    relay.publish(release)
    relay.publish(rel.SYNTHETIC_MESSAGE_STOP)

    finisher = threading.Thread(target=relay.finish, daemon=True)
    finisher.start()
    _until(lambda: disk.attempts >= 4)
    assert finisher.is_alive() and not ended and not followed

    disk.broken = False
    finisher.join(10)
    assert not finisher.is_alive() and ended == [SESSION]
    assert followed == [release, rel.SYNTHETIC_MESSAGE_STOP]


def test_autonomous_relay_withholds_ordinary_frame_behind_pending_release(monkeypatch):
    """En almindelig frame må ikke lække eller komme foran en tilbageholdt release."""
    from core.services import run_follow
    from core.services.autonomous_frame_relay import AutonomousFrameRelay

    disk = Disk(monkeypatch, release=True)
    run_id = "autonomous-" + "3" * 32
    followed, ended = [], []
    monkeypatch.setattr(run_follow, "publish_follow_frame", lambda _s, f: followed.append(f))
    monkeypatch.setattr(run_follow, "end_follow", ended.append)
    monkeypatch.setattr(run_follow, "begin_follow", lambda *_: None)
    ifr.mark_started(run_id=run_id, session_id=SESSION, user_message="x")
    relay = AutonomousFrameRelay(run_id, SESSION, legacy_follow=True)
    relay.register()
    release = _release(run_id)
    ordinary = (
        'event: message_delta\ndata: {"type":"content_block_delta",'
        '"delta":{"type":"text_delta","text":"hej"}}\n\n'
    )
    relay.publish(release)
    relay.publish(ordinary)
    assert not followed  # intet må lække foran den tilbageholdte release

    relay.publish(rel.SYNTHETIC_MESSAGE_STOP)
    finisher = threading.Thread(target=relay.finish, daemon=True)
    finisher.start()
    _until(lambda: disk.attempts >= 4)
    assert finisher.is_alive() and not ended and not followed

    disk.broken = False
    finisher.join(10)
    assert not finisher.is_alive() and ended == [SESSION]
    assert followed == [release, ordinary, rel.SYNTHETIC_MESSAGE_STOP]


# --- Samlet produktionskæde: persistensfejl → finalisering → genstart → replay ---

_FRESH_PROCESS_READER = (
    "import json,sys; sys.path.insert(0, sys.argv[1]);"
    "from core.services import run_stream_replay_store as s;"
    "r = s.load(sys.argv[2]);"
    "print(json.dumps(None if r is None else [list(map(str, f)) if not isinstance(f, str) else f for f in r['frames']] if isinstance(r, dict) and 'frames' in r else repr(r)))"
)


def _fresh_process_load(run_id):
    """Læs replay i en HELT ny Python-proces (samme HOME, ingen delt hukommelse)."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    root = str(Path(__file__).resolve().parents[1])
    # state_store._STATE_DIR er monkeypatchet til en tmp-mappe pr. test af conftest,
    # mens en frisk proces regner stien ud fra HOME. Giv den den faktiske mappe.
    from core.runtime import state_store

    env = dict(os.environ)
    env["JARVIS_STATE_DIR"] = str(state_store._STATE_DIR)
    out = subprocess.run(
        [sys.executable, "-I", "-c", _FRESH_PROCESS_READER, root, run_id],
        capture_output=True, text=True, timeout=60, env=env, check=True,
    )
    return json.loads(out.stdout.strip().splitlines()[-1])


def _restart(monkeypatch):
    """Simuler procesdød: al hukommelse væk, ejeren beviseligt død."""
    for table in (rel._RUNS, rel._DURABLE_PENDING, rel._UNPERSISTED, rel._ALIASER, rel._ALIASER_OMVENDT):
        table.clear()
    monkeypatch.setattr(ifr, "owner_still_alive", lambda _: False)


def test_chain_release_persist_failure_finalize_restart_replay(monkeypatch):
    """record_frame(release) fejler → finalisering → genstart → replay er aldrig succes."""
    from core.services import run_follow
    from core.services.autonomous_frame_relay import AutonomousFrameRelay

    disk = Disk(monkeypatch, release=True)
    run_id = "autonomous-" + "9" * 32
    followed, ended = [], []
    monkeypatch.setattr(run_follow, "publish_follow_frame", lambda _s, f: followed.append(f))
    monkeypatch.setattr(run_follow, "end_follow", ended.append)
    monkeypatch.setattr(run_follow, "begin_follow", lambda *_: None)
    ifr.mark_started(run_id=run_id, session_id=SESSION, user_message="x")
    relay = AutonomousFrameRelay(run_id, SESSION, legacy_follow=True)
    relay.register()
    ordinary = (
        'event: message_delta\ndata: {"type":"content_block_delta",'
        '"delta":{"type":"text_delta","text":"hej"}}\n\n'
    )

    # 1) Releasen fejler ved persistens; en almindelig frame må hverken lække
    #    eller komme foran den (fejler på koden før c8f7a30df).
    relay.publish(_release(run_id))
    relay.publish(ordinary)
    relay.publish(rel.SYNTHETIC_MESSAGE_STOP)
    assert disk.attempts >= 1 and not followed

    # 2) Finalisering: journalen afregnes, men succes må ikke frigives.
    ifr.settle_terminal(run_id, status="completed")
    rec = ifr.get_record(run_id)
    assert rec["status"] == "running" and rec["completion_pending"] is True
    assert rec["stream_replay"]["release_missing"] is True
    assert not ended and not followed

    # 3) Genstart; disken er nu rask, men releasen er tabt med processen.
    _restart(monkeypatch)
    disk.broken = False
    ifr.settle_recovering(run_id, reason="boot")
    assert store.commit_orphaned_terminals() == 0

    # 4) Replay — i denne proces og i en ny: intet fuldført replay, ingen succes.
    assert _live(run_id) == ("", False)
    assert store.load(run_id) is None
    assert _fresh_process_load(run_id) is None
    rec = ifr.get_record(run_id)
    assert rec["status"] == "running" and rec["completion_pending"] is True
    assert not followed


def test_chain_terminal_persist_failure_finalize_restart_replay_complete(monkeypatch):
    """Release gemt, terminal fejler → genstart committer terminalen → komplet replay."""
    from core.services import run_follow
    from core.services.autonomous_frame_relay import AutonomousFrameRelay

    disk = Disk(monkeypatch)  # kun terminal-skrivninger fejler
    run_id = "autonomous-" + "8" * 32
    followed = []
    monkeypatch.setattr(run_follow, "publish_follow_frame", lambda _s, f: followed.append(f))
    monkeypatch.setattr(run_follow, "end_follow", lambda _s: None)
    monkeypatch.setattr(run_follow, "begin_follow", lambda *_: None)
    ifr.mark_started(run_id=run_id, session_id=SESSION, user_message="x")
    relay = AutonomousFrameRelay(run_id, SESSION, legacy_follow=True)
    relay.register()
    release = _release(run_id)
    relay.publish(release)
    relay.publish(rel.SYNTHETIC_MESSAGE_STOP)
    assert disk.attempts >= 1 and followed == [release]  # terminalen er holdt tilbage
    ifr.settle_terminal(run_id, status="completed")
    assert ifr.get_record(run_id)["completion_pending"] is True
    assert store.load(run_id) is None

    _restart(monkeypatch)
    assert store.commit_orphaned_terminals() == 0  # disken fejler stadig
    assert store.load(run_id) is None
    disk.broken = False
    ifr.settle_recovering(run_id, reason="boot")
    assert store.commit_orphaned_terminals() == 1
    assert store.commit_orphaned_terminals() == 0

    replay = store.load(run_id)
    assert replay is not None
    assert ifr.get_record(run_id)["status"] == "completed"
    fresh = _fresh_process_load(run_id)
    assert fresh is not None and "flade_surface_release" in json.dumps(fresh)
    assert sum(1 for _i, frame in fresh if "message_stop" in frame) == 1
    assert _live(run_id)[1] is True
