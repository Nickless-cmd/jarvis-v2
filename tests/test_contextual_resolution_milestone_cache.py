"""Chronological, bounded session sources for contextual resolution."""
from __future__ import annotations

from core.services import contextual_resolution as cr
from core.services import conversation_history as history
from core.services import session_milestones as sm
from core.services import shared_cache


def _seed(monkeypatch, texts):
    turns = [{"id": f"m{i}", "text": text} for i, text in enumerate(texts)]
    monkeypatch.setattr(sm, "_user_turns", lambda sid: turns)
    monkeypatch.setattr(history, "_user_turns", lambda sid, **kw: turns)
    return [t["id"] for t in turns]


def test_warm_navigation_title_cannot_override_history(monkeypatch):
    ids = _seed(monkeypatch, ["kør E-målingen nu"] + ["stille"] * 9 + ["tjek vejret"])
    rail = [{"anchor_id": ids[-1], "title": "vejret og E-måling status"}]
    key = sm._CACHE_PREFIX + "warm"
    shared_cache.set(key, {"turn_count": len(ids), "milestones": rail}, ttl_seconds=300)
    assert shared_cache.get(key)["milestones"] == rail
    query = "E-målingen status"
    pool = cr._milestone_candidates(query, "warm")
    chosen = cr.select_candidates(pool, user_message=query, current_message_id="m11")
    assert [c.ref for c in chosen.candidates] == ["m0"]
    assert [c.ref for c in pool] == ids
    assert sm.get_session_milestones("warm") == rail
