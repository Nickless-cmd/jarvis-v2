from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
import subprocess

import pytest
from core.services import reboot_repository_check as checks
from core.services import reboot_awareness_daemon as reboot


@pytest.mark.parametrize("kind,scheduled", [("", True), ("graceful", False),
                                            ("legacy_graceful", True)])
def test_detector_schedules_once_without_running_git_in_boot(
        monkeypatch, tmp_path, kind, scheduled):
    """R12: graceful-fixturen bærer nu gyldig evidens (samme pid, gyldig
    kronologi). Legacy-fixturen uden pid/tid er negativ test: den må
    IKKE klassificere som ren, så repository-check planlægges."""
    import json
    boot = datetime.now(UTC) - timedelta(minutes=1)
    data = {"last_seen_at": (boot - timedelta(minutes=5)).isoformat(),
            "last_seen_pid": -1,
            "last_shutdown_type": "graceful" if kind else ""}
    if kind == "graceful":
        data.update(last_shutdown_pid=-1,
                    last_shutdown_at=(boot - timedelta(seconds=30)).isoformat())
    marker = tmp_path / "reboot_markers_jarvis-runtime.json"
    marker.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(reboot, "_DETECTION_RUN", False)
    monkeypatch.setattr(reboot, "_EVENT_RESULT", None)
    monkeypatch.setattr(reboot, "_storage_dir", lambda: tmp_path)
    monkeypatch.setattr(reboot, "_process_start_at", lambda: boot)
    monkeypatch.setattr(reboot, "_install_signal_handlers",
                        lambda: {"installed": True})
    monkeypatch.setattr(reboot, "_deliver_pending_quietly", lambda: None)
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


def test_real_zero_byte_object_in_disposable_worktree_is_detected_without_repair(tmp_path):
    repo = tmp_path / 'repo'
    worktree = tmp_path / 'worktree'
    def git(*args):
        return subprocess.check_output(['git', '-C', str(repo), *args], text=True).strip()
    subprocess.run(['git', 'init', '-q', str(repo)], check=True)
    (repo / 'file.txt').write_text('isolated fixture\n')
    git('add', 'file.txt')
    git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
        '-c', 'commit.gpgsign=false', 'commit', '-qm', 'fixture')
    git('worktree', 'add', '--detach', str(worktree), 'HEAD')
    assert checks.check_repository(worktree)['ok']
    oid = git('rev-parse', 'HEAD')
    obj = repo / '.git' / 'objects' / oid[:2] / oid[2:]
    obj.chmod(0o600)
    obj.write_bytes(b'')  # Only the disposable repository shares these objects.
    result = checks.check_repository(worktree)
    assert not result['ok']
    assert all(not c['ok'] for c in result['checks'])
    assert obj.exists() and obj.stat().st_size == 0
