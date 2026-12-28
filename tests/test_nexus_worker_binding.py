"""Tests for the server-side Nexus worker binding store (fase 1)."""
from __future__ import annotations

import json

import pytest

from core.services import nexus_worker_binding as binding


@pytest.fixture
def isolated_state(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_STATE_DIR", str(tmp_path))
    return tmp_path


def _bind(**overrides):
    kwargs = {
        "principal": "external:chatgpt",
        "grant_id": "grt-abc123",
        "host": "nexus",
        "workspace_root": "/srv/nexus-snapshot",
        "allowed_operations": ["inspect.read", "inspect.status"],
        "created_by": "owner-1",
    }
    kwargs.update(overrides)
    return binding.bind_grant(**kwargs)


def test_bind_and_get_returns_record(isolated_state):
    rec = _bind()
    assert rec["principal"] == "external:chatgpt"
    assert rec["grant_id"] == "grt-abc123"
    assert rec["host"] == "nexus"
    assert rec["session_max_seconds"] == binding.DEFAULT_SESSION_MAX_SECONDS
    assert rec["idle_seconds"] == binding.DEFAULT_IDLE_SECONDS
    assert rec["revoked_at"] == ""
    got = binding.get_binding("external:chatgpt")
    assert got is not None and got["grant_id"] == "grt-abc123"


def test_unknown_principal_is_none(isolated_state):
    _bind()
    assert binding.get_binding("external:other") is None
    assert binding.get_binding("") is None


def test_missing_required_fields_refuse(isolated_state):
    with pytest.raises(binding.BindingError):
        _bind(principal="")
    with pytest.raises(binding.BindingError):
        _bind(grant_id="")
    with pytest.raises(binding.BindingError):
        _bind(allowed_operations=[])
    with pytest.raises(binding.BindingError):
        _bind(created_by="")


def test_non_positive_limits_refuse(isolated_state):
    with pytest.raises(binding.BindingError):
        _bind(session_max_seconds=0)
    with pytest.raises(binding.BindingError):
        _bind(idle_seconds=0)


def test_revoke_marks_record_and_keeps_it(isolated_state):
    _bind()
    revoked = binding.revoke_binding("external:chatgpt", reason="pilot slut")
    assert revoked["revoked_at"] != ""
    assert revoked["revoke_reason"] == "pilot slut"
    got = binding.get_binding("external:chatgpt")
    assert got is not None and got["revoked_at"] != ""


def test_revoke_unknown_principal_refuses(isolated_state):
    with pytest.raises(binding.BindingError):
        binding.revoke_binding("external:nobody")


def test_bindings_file_is_private_and_valid_json(isolated_state):
    _bind()
    path = isolated_state / "nexus-worker-bindings.json"
    assert path.exists()
    assert (path.stat().st_mode & 0o777) == 0o600
    data = json.loads(path.read_text(encoding="utf-8"))
    assert "external:chatgpt" in data


def test_corrupt_bindings_file_refuses(isolated_state):
    (isolated_state / "nexus-worker-bindings.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(binding.BindingError):
        binding.get_binding("external:chatgpt")


def test_list_bindings_is_sorted_by_principal(isolated_state):
    _bind(principal="external:zed")
    _bind(principal="external:alpha")
    assert [b["principal"] for b in binding.list_bindings()] == ["external:alpha", "external:zed"]
