"""Regressionstests for preflight-cache-invalidering ved observeret 429 / CLI_QUOTA_EXHAUSTED.

Dækker de to adfærdsgarantier på den faktiske produktionskode (ingen kopier):
(a) Efter en 429 / ``CLI_QUOTA_EXHAUSTED`` returnerer ``quota_preflight`` ikke
    længere et forældet, cachet «der er plads»-svar inden for ``CACHE_TTL_SECONDS``.
(b) Et efterfølgende run på samme backend blokeres i preflight med
    ``CLI_QUOTA_BLOCKED`` uden at spawne en ny CLI-proces.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from core.services import agent_cli_backend as cli_backend
from core.services import cli_stream
from core.services import dispatch_quota


class _Resp:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def read(self) -> bytes:
        return self._body

    def close(self) -> None:
        pass

    def __enter__(self) -> "_Resp":
        return self

    def __exit__(self, *args) -> None:
        return None


def _usage_payload(five_hour_pct: float, seven_day_pct: float = 20.0) -> bytes:
    return json.dumps({
        "five_hour": {"utilization": five_hour_pct, "resets_at": "2026-12-09T23:00:00Z"},
        "seven_day": {"utilization": seven_day_pct, "resets_at": "2026-12-15T00:00:00Z"},
    }).encode("utf-8")


@pytest.fixture(autouse=True)
def _clean_quota_cache(monkeypatch):
    dispatch_quota.reset_cache()
    monkeypatch.setattr(dispatch_quota, "_claude_token", lambda: ("test-token-live", "env"))
    yield
    dispatch_quota.reset_cache()


def _write_codex_rollout(root: Path, primary_pct: float) -> None:
    day = root / "2026" / "12" / "09"
    day.mkdir(parents=True, exist_ok=True)
    future = time.time() + 3600
    event = {
        "type": "event_msg",
        "payload": {
            "type": "token_count",
            "rate_limits": {
                "limit_id": "codex",
                "plan_type": "plus",
                "primary": {"used_percent": primary_pct, "window_minutes": 300, "resets_at": future},
                "secondary": {"used_percent": 10.0, "window_minutes": 10080, "resets_at": future + 86400},
            },
        },
    }
    (day / "rollout-2026-12-09T20-00-00-test.jsonl").write_text(
        json.dumps({"type": "session_meta"}) + "\n" + json.dumps(event) + "\n",
        encoding="utf-8",
    )


def test_invalidate_cache_rydder_kun_valgt_backend_inkl_claude_credential_noegle(monkeypatch, tmp_path):
    """Claude-cachen er nøglet ``claude:<fingerprint>``; kun den backend må ryddes."""
    responses = [_usage_payload(95.0), _usage_payload(100.0)]
    calls: list[int] = []

    def fake_urlopen(req, timeout=None):
        calls.append(1)
        idx = min(len(calls) - 1, len(responses) - 1)
        return _Resp(responses[idx])

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    _write_codex_rollout(tmp_path, primary_pct=25.0)
    monkeypatch.setattr(dispatch_quota, "_CODEX_SESSIONS", str(tmp_path))

    dispatch_quota._mark_dead("already-dead-token")
    assert dispatch_quota._is_dead("already-dead-token") is True

    # Prime begge caches
    c1 = dispatch_quota.quota_preflight("claude")
    x1 = dispatch_quota.quota_preflight("codex")
    assert c1["allow"] is True and c1["reading"].cached is False
    assert x1["allow"] is True and x1["reading"].cached is False
    assert dispatch_quota.quota_preflight("claude")["reading"].cached is True
    assert len(calls) == 1

    # Invalider kun claude
    removed = dispatch_quota.invalidate_cache("claude")
    assert removed == 1

    # (a) Claude genmåles i stedet for at returnere cachet «der er plads»
    c2 = dispatch_quota.quota_preflight("claude")
    assert len(calls) == 2
    assert c2["reading"].cached is False
    assert c2["allow"] is False
    assert c2["severity"] == "block"

    # Codex-cachen og _DEAD_TOKENS er urørte
    x2 = dispatch_quota.quota_preflight("codex")
    assert x2["reading"].cached is True
    assert dispatch_quota._is_dead("already-dead-token") is True


def test_429_i_run_task_cli_invaliderer_cache_og_blokerer_naeste_run(monkeypatch, tmp_path):
    """End-to-end gennem ``run_task_cli`` -> ``admission_reason`` -> ``quota_preflight``."""
    responses = [_usage_payload(96.0), _usage_payload(100.0)]
    probe_calls: list[int] = []

    def fake_urlopen(req, timeout=None):
        probe_calls.append(1)
        idx = min(len(probe_calls) - 1, len(responses) - 1)
        return _Resp(responses[idx])

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    monkeypatch.setattr(cli_backend, "resolve_executable", lambda p: "/bin/claude")
    monkeypatch.setattr(cli_backend, "_assignment", lambda aid: {"assignment_id": "asg-429"})
    monkeypatch.setattr(cli_backend, "_working_root", lambda agent, asg: (str(tmp_path), False))
    monkeypatch.setattr(cli_backend, "_claude_spawn_env", lambda p: {})
    monkeypatch.setattr(cli_backend, "_skriv_abort_checkpoint", lambda **kw: None)
    monkeypatch.setattr("core.services.agentic_checkpoints.cli_resume_decision",
                        lambda *a, **k: {"decision": "fresh", "reason": ""})

    class _ExitedProc:
        returncode = 1
        pid = 99991

    spawn_calls: list[list[str]] = []

    def fake_popen(cmd, **kwargs):
        spawn_calls.append(cmd)
        return _ExitedProc()

    monkeypatch.setattr(cli_backend.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(cli_stream, "stream_process", lambda *a, **k: {
        "stdout": "",
        "stderr": "Error: HTTP 429 Too Many Requests (rate_limit_error)",
        "session_id": "",
        "cancelled": False,
        "timed_out": False,
        "still_running": False,
    })

    agent = {
        "agent_id": "agent-1",
        "provider": "claude-cli",
        "model": "sonnet",
        "tool_policy": "read-only-runtime",
    }

    # Run 1: preflight ser 96 % (allow=True) og cacher det; selve kørslen rammer 429.
    with pytest.raises(cli_backend.CliBackendError) as first_err:
        cli_backend.run_task_cli(agent=agent, prompt="opgave 1", run_id="run-1")
    assert first_err.value.error_code == "CLI_QUOTA_EXHAUSTED"
    assert len(probe_calls) == 1
    assert len(spawn_calls) == 1

    # (a) Preflight må IKKE returnere et cachet «der er plads» efter 429
    after = dispatch_quota.quota_preflight("claude")
    assert len(probe_calls) == 2
    assert after["reading"].cached is False
    assert after["allow"] is False
    assert after["severity"] == "block"

    # (b) Næste run på samme backend blokeres i preflight uden at spawne ny proces
    with pytest.raises(cli_backend.CliBackendError) as second_err:
        cli_backend.run_task_cli(agent=agent, prompt="opgave 2", run_id="run-2")
    assert second_err.value.error_code == "CLI_QUOTA_BLOCKED"
    assert second_err.value.error_phase == "preflight"
    assert second_err.value.provider_status == "quota_blocked"
    assert len(spawn_calls) == 1, "andet run måtte ikke spawne en CLI-proces"


def test_claude_exit_zero_stream_quota_fejl_invaliderer_cache_og_blokerer_naeste_run(monkeypatch, tmp_path):
    """Claude kan afslutte exit 0 med is_error=true og kvote-besked i stream-json."""
    responses = [_usage_payload(97.0), _usage_payload(100.0)]
    probe_calls: list[int] = []

    def fake_urlopen(req, timeout=None):
        probe_calls.append(1)
        idx = min(len(probe_calls) - 1, len(responses) - 1)
        return _Resp(responses[idx])

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    monkeypatch.setattr(cli_backend, "resolve_executable", lambda p: "/bin/claude")
    monkeypatch.setattr(cli_backend, "_assignment", lambda aid: {"assignment_id": "asg-stream-429"})
    monkeypatch.setattr(cli_backend, "_working_root", lambda agent, asg: (str(tmp_path), False))
    monkeypatch.setattr(cli_backend, "_claude_spawn_env", lambda p: {})
    monkeypatch.setattr(cli_backend, "_skriv_abort_checkpoint", lambda **kw: None)
    monkeypatch.setattr("core.services.agentic_checkpoints.cli_resume_decision",
                        lambda *a, **k: {"decision": "fresh", "reason": ""})

    class _ZeroProc:
        returncode = 0
        pid = 99992

    spawn_calls: list[int] = []
    monkeypatch.setattr(cli_backend.subprocess, "Popen", lambda *a, **k: spawn_calls.append(1) or _ZeroProc())
    monkeypatch.setattr(cli_stream, "stream_process", lambda *a, **k: {
        "stdout": '{"type":"result","is_error":true,"result":"You\'ve hit your 5-hour limit"}',
        "stderr": "",
        "session_id": "",
        "cancelled": False,
        "timed_out": False,
        "still_running": False,
    })

    agent = {
        "agent_id": "agent-2",
        "provider": "claude-cli",
        "model": "sonnet",
        "tool_policy": "read-only-runtime",
    }

    with pytest.raises(cli_backend.CliBackendError) as err1:
        cli_backend.run_task_cli(agent=agent, prompt="opgave 1", run_id="run-1")
    assert err1.value.error_code == "CLI_QUOTA_EXHAUSTED"
    assert len(probe_calls) == 1

    with pytest.raises(cli_backend.CliBackendError) as err2:
        cli_backend.run_task_cli(agent=agent, prompt="opgave 2", run_id="run-2")
    assert err2.value.error_code == "CLI_QUOTA_BLOCKED"
    assert len(probe_calls) == 2
    assert len(spawn_calls) == 1


def test_ikke_kvote_fejl_bevarer_preflight_cache(monkeypatch, tmp_path):
    """En almindelig CLI-fejl (ikke kvote/429) må ikke tømme preflight-cachen."""
    probe_calls: list[int] = []

    def fake_urlopen(req, timeout=None):
        probe_calls.append(1)
        return _Resp(_usage_payload(50.0))

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    monkeypatch.setattr(cli_backend, "resolve_executable", lambda p: "/bin/claude")
    monkeypatch.setattr(cli_backend, "_assignment", lambda aid: {"assignment_id": "asg-other"})
    monkeypatch.setattr(cli_backend, "_working_root", lambda agent, asg: (str(tmp_path), False))
    monkeypatch.setattr(cli_backend, "_claude_spawn_env", lambda p: {})
    monkeypatch.setattr(cli_backend, "_skriv_abort_checkpoint", lambda **kw: None)
    monkeypatch.setattr("core.services.agentic_checkpoints.cli_resume_decision",
                        lambda *a, **k: {"decision": "fresh", "reason": ""})

    class _BadArgProc:
        returncode = 2
        pid = 99993

    monkeypatch.setattr(cli_backend.subprocess, "Popen", lambda *a, **k: _BadArgProc())
    monkeypatch.setattr(cli_stream, "stream_process", lambda *a, **k: {
        "stdout": "",
        "stderr": "invalid command line option",
        "session_id": "",
        "cancelled": False,
        "timed_out": False,
        "still_running": False,
    })

    agent = {
        "agent_id": "agent-3",
        "provider": "claude-cli",
        "model": "sonnet",
        "tool_policy": "read-only-runtime",
    }

    with pytest.raises(cli_backend.CliBackendError) as err:
        cli_backend.run_task_cli(agent=agent, prompt="opgave", run_id="run-1")
    assert err.value.error_code == "CLI_BACKEND_FAILED"

    still_cached = dispatch_quota.quota_preflight("claude")
    assert len(probe_calls) == 1
    assert still_cached["reading"].cached is True
    assert still_cached["allow"] is True


def test_claude_dispatch_runner_invaliderer_cache_ved_quota_exhausted(monkeypatch, tmp_path):
    """Også ``claude_dispatch.runner.run_dispatch`` skal invalidere cachen ved kvote-fejl."""
    from core.tools.claude_dispatch import runner
    from core.tools.claude_dispatch.spec import parse_spec

    responses = [_usage_payload(95.0), _usage_payload(100.0)]
    probe_calls: list[int] = []

    def fake_urlopen(req, timeout=None):
        probe_calls.append(1)
        idx = min(len(probe_calls) - 1, len(responses) - 1)
        return _Resp(responses[idx])

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "test-token-live")
    monkeypatch.setattr(runner, "BudgetTracker", lambda: MagicMock())
    monkeypatch.setattr(runner, "start_audit_row", lambda *a, **k: None)
    monkeypatch.setattr(runner, "finalize_audit_row", lambda *a, **k: None)
    monkeypatch.setattr(runner, "create_worktree", lambda tid: tmp_path)
    monkeypatch.setattr(runner, "worktree_diff", lambda tid: "")
    monkeypatch.setattr(runner, "_head", lambda wt: "a" * 40)

    proc = MagicMock()
    proc.stdout = iter(["You've hit your 5-hour limit · resets 11:30pm\n"])
    proc.stderr = iter([])
    proc.wait.return_value = 1
    proc.poll.return_value = 1
    proc.returncode = 1
    monkeypatch.setattr(runner.subprocess, "Popen", lambda *a, **k: proc)

    spec = parse_spec({
        "goal": "Test cache invalidation",
        "scope_files": ["core/foo.py"],
        "allowed_tools": ["Read"],
        "max_tokens": 5_000,
        "max_wall_seconds": 30,
    })

    result = runner.run_dispatch(spec, MagicMock())
    assert result["status"] == "error"
    assert result["failure_kind"] == "quota_exhausted"
    assert len(probe_calls) == 1

    # Næste preflight må ikke returnere det cachede 95 %-svar
    after = dispatch_quota.quota_preflight("claude")
    assert len(probe_calls) == 2
    assert after["reading"].cached is False
    assert after["allow"] is False
    assert after["severity"] == "block"
