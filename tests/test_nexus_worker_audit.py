"""Tests for the append-only Nexus worker audit receiver (fase 1)."""
from __future__ import annotations

import json

import pytest

from core.services import nexus_worker_audit as audit


@pytest.fixture
def isolated_state(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_STATE_DIR", str(tmp_path))
    return tmp_path


def _lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_append_writes_one_line_and_returns_record(isolated_state):
    rec = audit.append_event({
        "event": "access_attempt",
        "grant_id": "g-1",
        "principal": "external:chatgpt",
        "operation": "inspect.read",
        "decision": "allow",
        "host": "nexus",
    })
    path = audit.audit_path()
    assert path.exists()
    rows = _lines(path)
    assert len(rows) == 1
    assert rows[0]["event"] == "access_attempt"
    assert rows[0]["grant_id"] == "g-1"
    assert rows[0]["ts"] == rec["ts"]
    assert "ts" in rows[0]


def test_unknown_field_refuses_and_writes_nothing(isolated_state):
    with pytest.raises(audit.AuditWriteError):
        audit.append_event({"event": "x", "content": "hemmelig data"})
    assert not audit.audit_path().exists()


def test_missing_event_refuses(isolated_state):
    with pytest.raises(audit.AuditWriteError):
        audit.append_event({"grant_id": "g-1"})
    assert not audit.audit_path().exists()


def test_too_long_value_refuses(isolated_state):
    with pytest.raises(audit.AuditWriteError):
        audit.append_event({"event": "x", "reason": "a" * 500})
    assert not audit.audit_path().exists()


def test_io_failure_raises_audit_write_error(isolated_state):
    # Gør state-roden til en fil, så mkdir/open fejler.
    blocker = isolated_state / "nexus-worker-audit"
    blocker.write_text("not a dir", encoding="utf-8")
    with pytest.raises(audit.AuditWriteError):
        audit.append_event({"event": "access_attempt"})


def test_file_grows_monotonically(isolated_state):
    audit.append_event({"event": "access_attempt", "grant_id": "g-1"})
    first = audit.audit_path().read_text(encoding="utf-8")
    audit.append_event({"event": "access_denied", "grant_id": "g-1", "reason": "expired"})
    second = audit.audit_path().read_text(encoding="utf-8")
    assert second.startswith(first)
    rows = _lines(audit.audit_path())
    assert [r["event"] for r in rows] == ["access_attempt", "access_denied"]


def test_ts_is_set_when_absent(isolated_state):
    rec = audit.append_event({"event": "access_attempt"})
    assert rec["ts"].endswith("+00:00")
