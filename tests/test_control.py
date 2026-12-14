"""Nexus MCP Events: the owner's delivery pause (core/services/nexus_events/control.py)."""
from __future__ import annotations

import sys
from pathlib import Path

from core.services.nexus_events import control, dispatcher, emit, outbox

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nexus_events_support import PUBLIC, T0, Receiver, isolated_state, payload, subscribe  # noqa: E402,F401

ZERO = {"delivered": 0, "retry": 0, "dead": 0, "dropped": 0, "superseded": 0}


def test_a_paused_delivery_queues_without_sending_and_a_resume_delivers_what_waited_unchanged(monkeypatch):
    rx = Receiver()
    subscribe(rx, arguments={})
    real = outbox.dispatch_due
    monkeypatch.setattr(outbox, "dispatch_due", lambda **kw: real(post=rx, resolver=PUBLIC, **kw))
    control.set_paused(True, "recovery test", now=T0)
    out = emit.emit("nexus.message.created", "external:chatgpt", payload(), dedupe_key="held", now=T0)
    assert out["status"] != "error"
    assert dispatcher.tick(now=T0 + 600) == ZERO and rx.deliveries == []
    assert outbox.snapshot()["by_state"] == {"pending": 1} and outbox.snapshot()["delivery_paused"] is True
    control.set_paused(False, now=T0 + 700)
    assert dispatcher.tick(now=T0 + 701)["delivered"] == 1 and len(rx.deliveries) == 1
    assert outbox.snapshot()["delivery_paused"] is False
    assert [h["paused"] for h in control.state()["history"]] == [True, False]


def test_the_pause_is_durable_and_its_reason_is_cleared_on_resume():
    control.set_paused(True, "x")
    assert control.is_paused() is True and control.state()["reason"] == "x"
    control.set_paused(False)
    assert control.is_paused() is False and control.state()["reason"] == ""
