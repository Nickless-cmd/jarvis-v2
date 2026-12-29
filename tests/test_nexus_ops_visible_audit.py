"""Tests for the owner-approved visible-conversation audit v2 (2026-12-28).

Five read-only operations behind nexus.audit.read:
visible.audit.runs / rounds / calls / script / summary.
The tests build a small sqlite fixture with the deployed table shapes
(visible_runs, chat_sessions, visible_prompt_rounds, costs, events).
"""
from __future__ import annotations

import json
import sqlite3

import pytest

from core.services import mcp_capabilities as gate
from core.services import nexus_operations as ops
from core.services import nexus_ops_audit_read as aud
from core.services import nexus_ops_visible_audit as va

OWNER = "owner-1"


def _mandate(principal: str = "external:chatgpt", owner: str = OWNER) -> dict:
    return {"principal_id": principal, "owner_user_id": owner}


@pytest.fixture(autouse=True)
def _reset():
    aud.reset_rate_limits()
    yield
    aud.reset_rate_limits()


def _make_db(path):
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE visible_runs (id INTEGER PRIMARY KEY, run_id TEXT, lane TEXT,
            provider TEXT, model TEXT, status TEXT, started_at TEXT, finished_at TEXT,
            text_preview TEXT, error TEXT, capability_id TEXT, user_id TEXT,
            workspace_name TEXT, profile_name TEXT, profile_hash TEXT,
            profile_schema_version INTEGER, tool_scope TEXT, recovery_attempt INTEGER,
            recovery_task_id TEXT, recovery_wake_kind TEXT, post_run_claimed_at TEXT,
            post_run_stages_done TEXT, session_id TEXT, user_message_preview TEXT,
            verified_delivery INTEGER, verification_basis TEXT);
        CREATE TABLE chat_sessions (id INTEGER PRIMARY KEY, session_id TEXT, kind TEXT);
        CREATE TABLE visible_prompt_rounds (run_id TEXT, round_num INTEGER,
            provider TEXT, model TEXT, prompt_chars INTEGER, section_count INTEGER,
            created_at TEXT);
        CREATE TABLE costs (id INTEGER PRIMARY KEY, lane TEXT, provider TEXT, model TEXT,
            input_tokens INTEGER, output_tokens INTEGER, cost_usd REAL, created_at TEXT,
            cache_hit_tokens INTEGER, cache_miss_tokens INTEGER, user_id TEXT, run_id TEXT,
            reasoning_tokens INTEGER, request_id TEXT, attempt_id TEXT, producer TEXT,
            purpose TEXT, provider_request_id TEXT);
        CREATE TABLE events (id INTEGER PRIMARY KEY, kind TEXT, payload_json TEXT,
            created_at TEXT, actor_json TEXT);
        """
    )
    conn.execute(
        "INSERT INTO visible_runs (run_id, lane, provider, model, status, started_at, "
        "finished_at, user_id, session_id, recovery_attempt) VALUES "
        "('visible-aaa', 'primary', 'deepseek', 'deepseek-v4-flash', 'completed', "
        "'2026-12-28T19:00:00+00:00', '2026-12-28T19:01:00+00:00', ?, 'chat-1', 0)",
        (OWNER,),
    )
    conn.execute(
        "INSERT INTO visible_runs (run_id, lane, provider, model, status, started_at, "
        "finished_at, user_id, session_id, recovery_attempt) VALUES "
        "('visible-bbb', 'primary', 'deepseek', 'deepseek-v4-flash', 'failed', "
        "'2026-12-28T19:05:00+00:00', '2026-12-28T19:06:00+00:00', ?, 'code-1', 0)",
        (OWNER,),
    )
    conn.execute(
        "INSERT INTO visible_runs (run_id, lane, provider, model, status, started_at, "
        "finished_at, user_id, session_id, recovery_attempt) VALUES "
        "('visible-foreign', 'primary', 'deepseek', 'deepseek-v4-flash', 'completed', "
        "'2026-12-28T19:00:00+00:00', NULL, 'other-owner', 'chat-x', 0)"
    )
    conn.executemany("INSERT INTO chat_sessions (session_id, kind) VALUES (?, ?)",
                     [("chat-1", "chat"), ("code-1", "code"), ("chat-x", "chat")])
    conn.execute(
        "INSERT INTO visible_prompt_rounds VALUES "
        "('visible-aaa', 1, 'deepseek', 'deepseek-v4-flash', 100, 2, "
        "'2026-12-28T19:00:10+00:00')"
    )
    conn.execute(
        "INSERT INTO visible_prompt_rounds VALUES "
        "('visible-aaa', 2, 'deepseek', 'deepseek-v4-flash', 120, 2, "
        "'2026-12-28T19:00:20+00:00')"
    )
    conn.execute(
        "INSERT INTO costs (lane, provider, model, input_tokens, output_tokens, cost_usd, "
        "created_at, cache_hit_tokens, cache_miss_tokens, user_id, run_id, purpose) VALUES "
        "('primary', 'deepseek', 'deepseek-v4-flash', 500, 50, 0.01, "
        "'2026-12-28T19:00:10+00:00', 400, 100, ?, 'visible-aaa', 'agentic_round')",
        (OWNER,),
    )
    conn.execute(
        "INSERT INTO events (kind, payload_json, created_at) VALUES "
        "('tool.completed', ?, '2026-12-28T19:00:30+00:00')",
        (json.dumps({"tool": "bash", "status": "ok", "run_id": "visible-aaa",
                     "call_id": "call-1", "tool_use_id": "call-1",
                     "round_key": "visible-aaa:round:1", "exit_code": 0,
                     "command": "ls -la && curl -H \"Authorization: Bearer abcdef1234567890\""}),),
    )
    conn.execute(
        "INSERT INTO events (kind, payload_json, created_at) VALUES "
        "('tool.completed', ?, '2026-12-28T19:00:40+00:00')",
        (json.dumps({"tool": "run_code", "status": "ok", "run_id": "visible-aaa",
                     "call_id": "call-2", "tool_use_id": "call-2",
                     "round_key": "visible-aaa:round:2"}),),
    )
    conn.execute(
        "INSERT INTO events (kind, payload_json, created_at) VALUES "
        "('tool.execution_timing', ?, '2026-12-28T19:00:30+00:00')",
        (json.dumps({"tool": "bash", "run_id": "visible-aaa", "tool_use_id": "call-1",
                     "total_visible_ms": 123}),),
    )
    conn.execute(
        "INSERT INTO events (kind, payload_json, created_at) VALUES "
        "('runtime.agentic_round_start', ?, '2026-12-28T19:00:10+00:00')",
        (json.dumps({"run_id": "visible-aaa", "round": 1}),),
    )
    conn.commit()
    conn.close()


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "jarvis.db"
    _make_db(path)
    monkeypatch.setattr(aud, "_MAIN_DB", path)
    return path


# ── contract + gate ──────────────────────────────────────────────────────
def test_five_operations_registered_with_audit_capability():
    for op_id in ("visible.audit.runs", "visible.audit.rounds", "visible.audit.calls",
                  "visible.audit.script", "visible.audit.summary"):
        assert op_id in ops.OPERATIONS, op_id
        assert ops.OPERATIONS[op_id].mutation is False
        assert ops.OPERATIONS[op_id].capability == aud.CAP_AUDIT_READ
        assert gate.OPERATION_CAPABILITIES[op_id] == (aud.CAP_AUDIT_READ, False)


def test_missing_principal_denied():
    res = va._runs(None, {"mode": "chat"})
    assert res["status"] == "error" and res["code"] == "DENIED"


def test_invalid_mode_rejected():
    res = va._runs(_mandate(), {"mode": "other"})
    assert res["status"] == "error" and res["code"] == "INVALID_PARAMS"


# ── runs ─────────────────────────────────────────────────────────────────
def test_runs_mode_filter_and_coverage(db):
    res = va._runs(_mandate(), {"mode": "chat", "from_utc": "2026-12-28T00:00:00Z",
                                "to_utc": "2026-12-29T00:00:00Z"})
    assert res["status"] == "ok"
    ids = [r["run_id"] for r in res["rows"]]
    assert ids == ["visible-aaa"]
    assert res["rows"][0]["mode"] == "chat"
    assert res["rows"][0]["trigger"] == "user"
    assert res["rows"][0]["session_ref"].startswith("sess_")
    assert res["rows"][0]["counts"]["tool_calls"] == 2
    assert res["rows"][0]["counts"]["rounds"] == 2
    assert res["coverage"]["total_matching"] == 1


def test_runs_foreign_owner_never_returned(db):
    res = va._runs(_mandate(), {"mode": "chat", "run_id": "visible-foreign",
                                "from_utc": "2026-12-28T00:00:00Z",
                                "to_utc": "2026-12-29T00:00:00Z"})
    assert res["status"] == "ok"
    assert res["rows"] == []


def test_runs_rejects_window_over_90_days(db):
    from core.services.nexus_ops_repo import OperationRefused

    with pytest.raises(OperationRefused) as exc:
        va._runs(_mandate(), {"mode": "chat", "from_utc": "2026-01-01T00:00:00Z",
                              "to_utc": "2026-12-29T00:00:00Z"})
    assert exc.value.code == "INVALID_PARAMS"


# ── rounds ───────────────────────────────────────────────────────────────
def test_rounds_returns_rows_and_run_attributed_cost(db):
    res = va._rounds(_mandate(), {"run_id": "visible-aaa"})
    assert res["status"] == "ok"
    assert [r["round_num"] for r in res["rows"]] == [1, 2]
    assert res["cost"]["attribution"] == "run"
    assert res["cost"]["input_tokens"] == 500
    assert res["cost"]["cost_usd"] == pytest.approx(0.01)
    assert res["coverage"]["agentic_round_start_events"] == 1


def test_rounds_foreign_run_not_found(db):
    res = va._rounds(_mandate(), {"run_id": "visible-foreign"})
    assert res["status"] == "error" and res["code"] == "NOT_FOUND"


# ── calls ────────────────────────────────────────────────────────────────
def test_calls_returns_journal_rows_with_timing(db):
    res = va._calls(_mandate(), {"run_id": "visible-aaa"})
    assert res["status"] == "ok"
    assert len(res["rows"]) == 2
    first = res["rows"][0]
    assert first["tool"] == "bash" and first["call_id"] == "call-1"
    assert first["duration_ms"] == 123
    assert first["parent_call_id"] is None
    assert res["coverage"]["parentage_recorded"] is False
    assert res["coverage"]["observed_children"] == 0
    assert res["coverage"]["children_unknown"] is True
    assert res["coverage"]["timing_joined"] == 1
    assert res["coverage"]["round_key_present"] == 2
    assert res["proxy"]["kind"] == "parent_duration_upper_bound"
    assert res["proxy"]["ptc_parents"] == 1


def test_calls_round_filter(db):
    res = va._calls(_mandate(), {"run_id": "visible-aaa", "round_id": 2})
    assert res["status"] == "ok"
    assert [r["call_id"] for r in res["rows"]] == ["call-2"]


# ── script ───────────────────────────────────────────────────────────────
def test_script_masks_command_and_reports_gaps(db):
    res = va._script(_mandate(), {"run_id": "visible-aaa", "call_id": "call-1"})
    assert res["status"] == "ok"
    assert res["execution_kind"] == "compound_shell"
    assert "abcdef1234567890" not in (res["excerpt"] or "")  # pragma: allowlist secret
    assert res["redacted"] is True
    assert res["observed_children"] == 0
    assert res["coverage"]["children_recorded"] is False


def test_script_run_code_is_ptc_dispatch_without_excerpt(db):
    res = va._script(_mandate(), {"run_id": "visible-aaa", "call_id": "call-2"})
    assert res["status"] == "ok"
    assert res["execution_kind"] == "ptc_dispatch"
    assert res["excerpt_available"] is False


def test_script_unknown_call_not_found(db):
    res = va._script(_mandate(), {"run_id": "visible-aaa", "call_id": "nope"})
    assert res["status"] == "error" and res["code"] == "NOT_FOUND"


# ── summary ──────────────────────────────────────────────────────────────
def test_summary_aggregates_one_mode(db):
    res = va._summary(_mandate(), {"mode": "chat", "cutoff_utc": "2026-12-29T00:00:00Z",
                                   "window_days": 7})
    assert res["status"] == "ok"
    assert res["runs"] == 1
    assert res["completed"] == 1
    assert res["rounds"] == 2
    assert res["tool_calls"] == 2
    assert res["ptc_calls"] == 1
    assert res["shell_calls"] == 1
    assert res["cost_usd"] == pytest.approx(0.01)


def test_summary_code_mode_is_separate(db):
    res = va._summary(_mandate(), {"mode": "code", "cutoff_utc": "2026-12-29T00:00:00Z",
                                   "window_days": 7})
    assert res["status"] == "ok"
    assert res["runs"] == 1
    assert res["failed"] == 1
    assert res["tool_calls"] == 0
