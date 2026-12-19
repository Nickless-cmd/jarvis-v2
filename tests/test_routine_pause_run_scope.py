"""Run scope capture/verify: process-local capability, fail-closed."""
import pytest

from core.services import routine_pause_run_scope as scope


def test_verify_rejects_non_scope_object():
    assert scope.verify(None, object(), ("p", "owner", "s", 0, "w"), "s1") is False


def test_verify_rejects_session_mismatch():
    s = scope.RunScope("p", "w", "s1", 1, 1)
    assert scope.verify(None, s, ("p", "owner", "s1", 0, "w"), "s2") is False


def test_verify_rejects_principal_mismatch():
    s = scope.RunScope("p", "w", "s1", 1, 1)
    assert scope.verify(None, s, ("other", "owner", "s1", 0, "w"), "s1") is False


def test_verify_rejects_workspace_mismatch():
    s = scope.RunScope("p", "w", "s1", 1, 1)
    assert scope.verify(None, s, ("p", "owner", "s1", 0, "other-w"), "s1") is False


def test_verify_returns_false_when_authority_raises():
    s = scope.RunScope("p", "w", "s1", 1, 1)
    class Boom:
        def execute(self, *a, **k):
            raise RuntimeError("db down")
    assert scope.verify(Boom(), s, ("p", "owner", "s1", 0, "w"), "s1") is False


def test_enabled_false_when_flags_missing(monkeypatch):
    class Conn:
        def execute(self, *a, **k):
            return type("R", (), {"fetchall": lambda self: []})()
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr("core.services.routine_pause_transaction._connect", lambda: Conn())
    assert scope.enabled() is False


def test_enabled_true_only_when_both_flags_true(monkeypatch):
    class Conn:
        def execute(self, *a, **k):
            return type("R", (), {"fetchall": lambda self: [
                ("routine_pause_approval_pilot", "true"),
                ("tool_client_projection_pilot", "true")]})()
        def close(self): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr("core.services.routine_pause_transaction._connect", lambda: Conn())
    assert scope.enabled() is True


def test_capture_if_enabled_returns_none_when_disabled(monkeypatch):
    monkeypatch.setattr(scope, "enabled", lambda: False)
    assert scope.capture_if_enabled("s1") is None


def test_capture_if_enabled_swallows_capture_errors(monkeypatch):
    monkeypatch.setattr(scope, "enabled", lambda: True)
    def boom(session_id):
        raise PermissionError("run scope unavailable")
    monkeypatch.setattr(scope, "capture", boom)
    assert scope.capture_if_enabled("s1") is None
