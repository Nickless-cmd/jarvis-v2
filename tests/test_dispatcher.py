"""Nexus MCP Events: the dispatcher thread's tick and its start-once contract."""
from __future__ import annotations

import sys
import threading
from pathlib import Path

from core.services.nexus_events import dispatcher, emit, outbox

sys.path.insert(0, str(Path(__file__).resolve().parent))  # tests/ is not a package: share the fixtures by path
from nexus_events_support import PUBLIC, T0, Receiver, isolated_state, payload, subscribe  # noqa: E402,F401


def test_an_empty_outbox_costs_no_locked_claim(monkeypatch):
    def forbidden(**kw):
        raise AssertionError("claimed although nothing is due")
    monkeypatch.setattr(outbox, "dispatch_due", forbidden)
    assert dispatcher.tick(now=T0) == {"delivered": 0, "retry": 0, "dead": 0, "dropped": 0, "superseded": 0}


def test_a_due_event_is_delivered_by_a_tick_and_a_leased_or_future_one_is_not(monkeypatch):
    rx = Receiver()
    subscribe(rx, arguments={})
    emit.emit("nexus.message.created", "external:chatgpt", payload(), dedupe_key="d1", now=T0)
    real = outbox.dispatch_due
    monkeypatch.setattr(outbox, "dispatch_due", lambda **kw: real(post=rx, resolver=PUBLIC, **kw))
    outbox.claim_due(owner="someone-else", now=T0)                                 # a live lease: not ours to take
    assert dispatcher.tick(now=T0 + 1)["delivered"] == 0
    assert dispatcher.tick(now=T0 + outbox.LEASE_SECONDS + 1)["delivered"] == 1
    assert len(rx.deliveries) == 1


def test_the_thread_is_started_once_per_process(monkeypatch):
    started = []
    monkeypatch.setattr(dispatcher, "_started", False)
    monkeypatch.setattr(threading.Thread, "start", lambda self: started.append(self.name))
    assert dispatcher.start_dispatcher() is True and dispatcher.start_dispatcher() is False
    assert started == ["nexus-events-dispatcher"]


def test_a_failing_tick_does_not_kill_the_loop(monkeypatch, caplog):
    calls = []

    def flaky(now=None):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("boom")
        return {"delivered": 0, "retry": 0, "dead": 0, "dropped": 0, "superseded": 0}
    monkeypatch.setattr(dispatcher, "tick", flaky)

    class StopLoop(Exception):
        pass

    class FakeEvent:
        n = 0

        def wait(self, seconds):
            FakeEvent.n += 1
            if FakeEvent.n >= 2:
                raise StopLoop

    monkeypatch.setattr(dispatcher.threading, "Event", FakeEvent)
    try:
        dispatcher._worker()
    except StopLoop:
        pass
    assert len(calls) == 2 and "nexus events dispatch failed: RuntimeError: boom" in caplog.text
