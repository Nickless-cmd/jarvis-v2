import asyncio

from unittest.mock import patch

from tests.conftest import kald_rute


def test_runs_list_shapes_and_absorbs():
    from apps.api.jarvis_api.routes import central_absorb_routes as m
    fake_runs = [
        {"run_id": "r-0", "lane": "primary", "status": "running", "model": "deepseek"},
        {"run_id": "r-1", "lane": "primary", "status": "completed", "model": "deepseek"},
        {"run_id": "r-2", "lane": "primary", "status": "failed", "model": "glm"},
        {"run_id": "r-3", "lane": "cheap", "status": "cancelled", "model": "kimi"},
    ]
    calls = {"absorb": [], "query": []}

    def _fake_recent(limit=5, **kwargs):
        calls["query"].append((limit, kwargs))
        return fake_runs

    with patch.object(m, "require_central_owner", lambda: None), \
         patch("core.runtime.db.recent_visible_runs", _fake_recent), \
         patch.object(m, "absorb", lambda *a, **k: calls["absorb"].append((a, k))):
        out = kald_rute(m.get_runs())
    assert out["runs"] == fake_runs
    assert out["count"] == 4
    assert out["failed_count"] == 2  # failed + cancelled
    assert "degraded" not in out
    assert calls["query"] == [(20, {"include_running": True})]
    assert calls["absorb"], "absorb skal kaldes"
    a, k = calls["absorb"][0]
    assert a[0] == "run" and a[1] == "list"


def test_runs_detail_found():
    from apps.api.jarvis_api.routes import central_absorb_routes as m
    fake_runs = [
        {"run_id": "r-1", "lane": "primary", "status": "running", "model": "deepseek"},
        {"run_id": "r-2", "lane": "primary", "status": "failed", "model": "glm"},
    ]
    seen_kwargs = []

    def _fake_recent(limit=50, **kwargs):
        seen_kwargs.append((limit, kwargs))
        return fake_runs

    with patch.object(m, "require_central_owner", lambda: None), \
         patch("core.runtime.db.recent_visible_runs", _fake_recent), \
         patch.object(m, "absorb", lambda *a, **k: None):
        out = kald_rute(m.get_run_detail("r-1"))
    assert out["found"] is True
    assert out["run"]["run_id"] == "r-1"
    assert out["run"]["status"] == "running"
    assert seen_kwargs == [(50, {"include_running": True})]


def test_runs_detail_not_found():
    from apps.api.jarvis_api.routes import central_absorb_routes as m
    fake_runs = [
        {"run_id": "r-1", "lane": "primary", "status": "completed", "model": "deepseek"},
    ]
    with patch.object(m, "require_central_owner", lambda: None), \
         patch("core.runtime.db.recent_visible_runs", lambda limit=50, **kw: fake_runs), \
         patch.object(m, "absorb", lambda *a, **k: None):
        out = kald_rute(m.get_run_detail("nope"))
    assert out["found"] is False
    assert out["run"] is None
    assert "degraded" not in out


def test_runs_list_self_safe_on_producer_error():
    from apps.api.jarvis_api.routes import central_absorb_routes as m
    def boom(*a, **k): raise RuntimeError("nej")
    with patch.object(m, "require_central_owner", lambda: None), \
         patch("core.runtime.db.recent_visible_runs", boom), \
         patch.object(m, "absorb", lambda *a, **k: None):
        out = kald_rute(m.get_runs())
    assert out["runs"] == [] and out["count"] == 0 and out["failed_count"] == 0
    assert out["degraded"] is True
    assert out["error_type"] == "RuntimeError"


def test_runs_detail_self_safe_on_producer_error():
    from apps.api.jarvis_api.routes import central_absorb_routes as m
    def boom(*a, **k): raise RuntimeError("nej")
    with patch.object(m, "require_central_owner", lambda: None), \
         patch("core.runtime.db.recent_visible_runs", boom), \
         patch.object(m, "absorb", lambda *a, **k: None):
        out = kald_rute(m.get_run_detail("r-1"))
    assert out["found"] is False and out["run"] is None
    assert out["degraded"] is True
    assert out["error_type"] == "RuntimeError"


def test_scheduled_and_events_mark_degraded_on_producer_error():
    from apps.api.jarvis_api.routes import central_absorb_routes as m
    def boom(*a, **k): raise RuntimeError("db nede")
    with patch.object(m, "require_central_owner", lambda: None), \
         patch("core.services.scheduled_tasks.list_pending_for_current_user", boom), \
         patch.object(m, "absorb", lambda *a, **k: None):
        sched = kald_rute(m.get_scheduled())
    assert sched["tasks"] == [] and sched["count"] == 0
    assert sched["degraded"] is True and sched["error_type"] == "RuntimeError"

    with patch.object(m, "require_central_owner", lambda: None), \
         patch("core.eventbus.bus.event_bus.recent", boom), \
         patch.object(m, "absorb", lambda *a, **k: None):
        ev = kald_rute(m.get_events())
    assert ev["items"] == [] and ev["count"] == 0
    assert ev["degraded"] is True and ev["error_type"] == "RuntimeError"
