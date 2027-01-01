"""Optælling i prompten skal stemme med den fulde status."""
from core.services.prompt_sections.pool_status_section import pool_status_line


def test_status_bruger_samme_antal_og_undlader_kvoter(monkeypatch):
    from core.services import agent_pool_router, cheap_provider_runtime_selection as lane
    from core.services import provider_health_check, shared_cache

    monkeypatch.setattr(agent_pool_router, "route_agent_task", lambda **kw: {"provider": "p", "model": "m"})
    monkeypatch.setattr(provider_health_check, "build_provider_health_surface", lambda: {"summary": "ok"})
    providers = [{"provider": "a", "model": m} for m in ("m1", "m2")]
    calls = []
    cached = {}
    monkeypatch.setattr(shared_cache, "get", cached.get)
    monkeypatch.setattr(shared_cache, "set", lambda key, value, **kw: cached.update({key: value}))
    monkeypatch.setattr(lane, "_configured_cheap_candidates",
                        lambda **kw: calls.append(kw) or providers)
    monkeypatch.setattr(lane, "list_cheap_provider_runtime_states", lambda **kw: [])
    monkeypatch.setattr(lane, "select_cheap_lane_target", lambda **kw: {})
    monkeypatch.setattr(lane, "_candidate_quota_snapshot", lambda c: calls.append("quota") or {"status": "ok"})
    monkeypatch.setattr(lane, "_candidate_adaptive_snapshot",
                        lambda c, state: dict(effective_priority=1, adaptive_penalty=0))
    assert lane.cheap_lane_status_surface()["provider_count"] == 2
    calls.clear()
    text = pool_status_line()
    assert "2 providers." in text and "p/m" in text and calls == []
    cached.clear()
    assert pool_status_line() == text
    assert calls == [{"include_public_proxy": True}]
    providers.pop()
    assert "1 providers." in pool_status_line()
