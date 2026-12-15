"""Regression: en handling bogføres ikke som leveret uden observeret udfald."""
from __future__ import annotations

import pytest

import core.services.proactivity_bridge as B
import core.services.inner_voice_notifier as N
from core.services.notification_bridge import delivery_confirmed, delivery_succeeded


def _setup_tick(monkeypatch, *, delivered: bool, sid: str, urgent: bool):
    item = {"source": "initiative_queue", "source_id": "i1", "text": "x"}
    marked: list = []
    obs: list = []
    monkeypatch.setattr("core.services.central_switches.is_enabled", lambda *a, **k: True)
    monkeypatch.setattr(B, "_owner_uid", lambda: "u1")
    monkeypatch.setattr(B, "collect_candidates", lambda: [item])
    monkeypatch.setattr(B, "select", lambda c: {"urgent": [item] if urgent else [],
                                                "normal": [] if urgent else [item]})
    monkeypatch.setattr(B, "_owner_presence", lambda uid: (False, 10 ** 9))
    monkeypatch.setattr(B, "should_reach_owner", lambda **k: (True, "ok"))
    monkeypatch.setattr(B, "_digest_is_repeat", lambda t: False)
    monkeypatch.setattr("core.services.action_router._proactive_messages_today", lambda: 0)
    monkeypatch.setattr("core.services.action_router._within_cooldown", lambda: False)
    monkeypatch.setattr("core.services.action_router._max_proactive_per_day", lambda: 5)
    monkeypatch.setattr(B, "_route", lambda *a, **k: {"delivered": delivered})
    monkeypatch.setattr(B, "_persist_as_chat", lambda *a, **k: sid)
    monkeypatch.setattr(B, "_mark_sent_items_acted", lambda items: marked.extend(items))
    monkeypatch.setattr(B, "_observe", lambda n, m: obs.append(n))
    return marked, obs


@pytest.mark.parametrize("urgent", [True, False])
def test_begge_leveringer_fejler_giver_ikke_acted(monkeypatch, urgent):
    marked, obs = _setup_tick(monkeypatch, delivered=False, sid="", urgent=urgent)
    res = B.run_proactivity_bridge_tick()
    assert res["action"] == "delivery_failed"
    assert marked == []
    assert "bridge_delivery_failed" in obs and "bridge_surfaced" not in obs


@pytest.mark.parametrize("delivered,sid", [(True, ""), (False, "chat-1"), (True, "chat-1")])
def test_mindst_et_observeret_udfald_giver_acted(monkeypatch, delivered, sid):
    marked, obs = _setup_tick(monkeypatch, delivered=delivered, sid=sid, urgent=True)
    assert B.run_proactivity_bridge_tick()["action"] == "surfaced_urgent"
    assert len(marked) == 1


def test_queued_er_antaget_men_ikke_bekraeftet():
    assert delivery_succeeded({"status": "queued"}) and not delivery_confirmed({"status": "queued"})
    assert delivery_confirmed({"status": "ok"})
    assert not delivery_confirmed({"status": "error"}) and not delivery_confirmed(None)


def _run_notifier(monkeypatch, push_result):
    sent, events = [], []
    monkeypatch.setattr(N, "_notifier_enabled", lambda: True)
    monkeypatch.setattr(N, "get_private_brain_record", lambda rid: {"summary": "en tanke"})
    monkeypatch.setattr(N, "_is_substantive", lambda **k: True)
    monkeypatch.setattr(N, "_in_quiet_hours", lambda now: False)
    monkeypatch.setattr(N, "_in_cooldown", lambda now: False)
    monkeypatch.setattr(N, "_record_sent", lambda now, record_id: sent.append(record_id))
    monkeypatch.setattr(N.event_bus, "publish", lambda name, p: events.append(name))
    monkeypatch.setattr("core.runtime.settings.load_settings",
                        lambda: type("S", (), {"nudge_system_enabled": True})())
    monkeypatch.setattr("core.services.outbound_nudges.push_nudge", lambda **k: push_result)
    N._handle_event({"created": True, "record_id": "r1"})
    return sent, events


def test_notifier_fejl_fra_push_bliver_ikke_ok(monkeypatch):
    sent, events = _run_notifier(monkeypatch, {"status": "error", "error": "x"})
    assert sent == [] and events == []


def test_notifier_koeet_kandidat_er_ikke_delivered(monkeypatch):
    sent, events = _run_notifier(monkeypatch, {"status": "ok", "route": "bridge", "nudge_id": "c1"})
    assert "inner_voice_notifier.delivered" not in events
    assert events == ["inner_voice_notifier.queued"]
    assert sent == ["r1"]  # anti-spam bevares
