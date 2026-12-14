"""/health og /status bærer kørende commit-SHA; /status/public gør ikke."""
from apps.api.jarvis_api.routes import health as health_mod
from apps.api.jarvis_api.routes import status as status_mod


def _reset():
    health_mod._running_commit.cache_clear()
    status_mod._running_commit.cache_clear()


def test_commit_present_and_cached(monkeypatch):
    calls = []
    monkeypatch.setattr(health_mod, "get_current_git_sha", lambda: calls.append(1) or "abc1234")
    monkeypatch.setattr(status_mod, "get_current_git_sha", lambda: "abc1234")
    _reset()
    assert health_mod.health().commit == "abc1234"
    health_mod.health(); health_mod.health()
    assert len(calls) == 1
    assert status_mod.status()["commit"] == "abc1234"
    assert "commit" not in status_mod.status_public()
    _reset()


def test_routes_survive_git_failure(monkeypatch):
    monkeypatch.setattr(health_mod, "get_current_git_sha", lambda: "")
    monkeypatch.setattr(status_mod, "get_current_git_sha", lambda: (_ for _ in ()).throw(OSError("x")))
    _reset()
    assert health_mod.health().commit == ""
    assert status_mod.status()["commit"] == ""
    _reset()
