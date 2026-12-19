"""Tests for core/services/import_head_guard.py (incident 19393).

Vagten gemmer træets HEAD ved boot og alarmerer (én gang) ved divergens.
Testene kører mod en midlertidig git-repo og en JSON-state-fil, så de
ikke rører hverken /media/projects/jarvis-v2 eller den levende DB.
"""
from __future__ import annotations

import json
import sqlite3
import subprocess
from pathlib import Path

import pytest

from core.services import import_head_guard as g


@pytest.fixture()
def git_repo(tmp_path: Path) -> str:
    """Midlertidigt git-repo med én commit."""
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.email", "t@example.com"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.name", "t"], check=True)
    (tmp_path / "f.txt").write_text("one\n")
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-qm", "one"], check=True)
    return str(tmp_path)


@pytest.fixture()
def state_file(tmp_path: Path) -> str:
    return str(tmp_path / "guard_state.json")


def _head(repo: str) -> str:
    return g._run_git(repo, "rev-parse", "HEAD").strip()


def test_snapshot_writes_boot_head(git_repo: str, state_file: str) -> None:
    snap = g.snapshot_boot_head(repo_path=git_repo, state_path=state_file)
    assert snap is not None
    assert snap["head"] == _head(git_repo)
    data = json.loads(Path(state_file).read_text())
    assert data[g.BOOT_KEY]["head"] == snap["head"]


def test_snapshot_clears_stale_restart_flag(git_repo: str, state_file: str) -> None:
    g._save_state(g.FLAG_KEY, json.dumps({"x": 1}), state_path=state_file)
    assert g._load_state(g.FLAG_KEY, state_path=state_file)
    g.snapshot_boot_head(repo_path=git_repo, state_path=state_file)
    assert not g._load_state(g.FLAG_KEY, state_path=state_file)


def test_first_check_snapshots_without_alert(git_repo: str, state_file: str, monkeypatch: pytest.MonkeyPatch) -> None:
    called: list[tuple] = []
    monkeypatch.setattr(g, "_alert", lambda *a, **k: called.append(a) or True)
    res = g.check_import_head_divergence(repo_path=git_repo, state_path=state_file, force=True)
    assert res["status"] == "snapshot_created"
    assert called == []


def test_same_head_is_ok(git_repo: str, state_file: str, monkeypatch: pytest.MonkeyPatch) -> None:
    called: list[tuple] = []
    monkeypatch.setattr(g, "_alert", lambda *a, **k: called.append(a) or True)
    g.snapshot_boot_head(repo_path=git_repo, state_path=state_file)
    res = g.check_import_head_divergence(repo_path=git_repo, state_path=state_file, force=True)
    assert res["status"] == "ok"
    assert called == []


def test_divergence_alerts_once_then_idempotent(git_repo: str, state_file: str, monkeypatch: pytest.MonkeyPatch) -> None:
    called: list[tuple] = []
    monkeypatch.setattr(g, "_alert", lambda *a, **k: called.append(a) or True)
    g.snapshot_boot_head(repo_path=git_repo, state_path=state_file)
    (Path(git_repo) / "f.txt").write_text("two\n")
    subprocess.run(["git", "-C", git_repo, "commit", "-qam", "two"], check=True)

    res = g.check_import_head_divergence(repo_path=git_repo, state_path=state_file, force=True)
    assert res["status"] == "divergent"
    assert res["alerted"] is True
    assert len(called) == 1

    # Anden tjek efter samme divergens: flag er sat, ingen ny alarm.
    res2 = g.check_import_head_divergence(repo_path=git_repo, state_path=state_file, force=True)
    assert res2["status"] == "divergent"
    assert res2["alerted"] is False
    assert len(called) == 1

    # Ny boot (nyt snapshot) rydder flaget, så en senere divergens alarmerer igen.
    g.snapshot_boot_head(repo_path=git_repo, state_path=state_file)
    assert not g._load_state(g.FLAG_KEY, state_path=state_file)


def test_throttle_skips_without_force(git_repo: str, state_file: str) -> None:
    g.check_import_head_divergence(repo_path=git_repo, state_path=state_file, force=True)
    res = g.check_import_head_divergence(repo_path=git_repo, state_path=state_file, force=False)
    assert res["status"] == "throttled"


def test_kv_roundtrip(tmp_path: Path) -> None:
    db = str(tmp_path / "kv.db")
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE runtime_state_kv ("
        "key TEXT PRIMARY KEY, value_json TEXT NOT NULL DEFAULT '{}', updated_at TEXT NOT NULL)"
    )
    conn.commit()
    conn.close()
    assert g._save_state("k", '{"a": 1}', db_path=db)
    assert g._load_state("k", db_path=db) == '{"a": 1}'
