from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
import subprocess

import pytest
from core.services import reboot_repository_check as checks
from core.services import reboot_awareness_daemon as reboot


@pytest.mark.parametrize("kind,scheduled", [("", True), ("graceful", False)])
def test_detector_schedules_once_without_running_git_in_boot(monkeypatch, kind, scheduled):
    data = {"last_seen_at": (datetime.now(UTC) - timedelta(minutes=5)).isoformat(),
            "last_seen_pid": -1, "last_shutdown_type": kind}
    monkeypatch.setattr(reboot, "_DETECTION_RUN", False)
    monkeypatch.setattr(reboot, "_EVENT_RESULT", None)
    monkeypatch.setattr(reboot, "_load", lambda: dict(data))
    monkeypatch.setattr(reboot, "_save", lambda value: None)
    monkeypatch.setattr(reboot, "_install_signal_handlers", lambda: None)
    monkeypatch.setattr("core.eventbus.bus.event_bus.publish", lambda *a, **k: None)
    threads = []
    monkeypatch.setattr(checks.threading, "Thread", lambda **kw: SimpleNamespace(start=lambda: threads.append(kw)))
    reboot.detect_reboot()
    reboot.detect_reboot()
    assert len(threads) == int(scheduled)
    if threads:
        assert threads[0]["daemon"] is True
        assert threads[0]["target"] is checks._check_and_report


@pytest.mark.parametrize("failure", [FileNotFoundError(), subprocess.TimeoutExpired("git", 1)])
def test_missing_git_and_timeout_are_reported(monkeypatch, failure):
    def fail(*a, **kw):
        assert kw["timeout"] == 2
        raise failure
    monkeypatch.setattr(checks.subprocess, "run", fail)
    result = checks.check_repository("/repo", timeout=2)
    assert result["ok"] is False
    assert len(result["checks"]) == 2
    assert all(c["error"] for c in result["checks"])


def test_both_checks_and_bounded_output(monkeypatch):
    def run(args, **kw):
        kw["stdout"].write(b"commit\n" if "cat-file" in args else b"broken" * 2000)
        return SimpleNamespace(returncode=0 if "cat-file" in args else 1)
    monkeypatch.setattr(checks.subprocess, "run", run)
    result = checks.check_repository("/repo")
    assert not result["ok"]
    assert result["checks"][0]["ok"]
    assert len(result["checks"][1]["detail"]) == 4096


def test_check_result_is_visible_on_existing_reboot_event_family(monkeypatch):
    monkeypatch.setattr(checks, "check_repository", lambda repo: {"ok": True, "repo": repo})
    events = []
    monkeypatch.setattr("core.eventbus.bus.event_bus.publish", lambda kind, payload: events.append((kind, payload)))
    checks._check_and_report("/repo", "2026-12-08T17:00:00Z")
    assert events == [("reboot.repository_integrity", {"ok": True, "repo": "/repo", "reboot_at": "2026-12-08T17:00:00Z"})]
