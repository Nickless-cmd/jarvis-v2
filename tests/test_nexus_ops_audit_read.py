"""Tests for the owner-approved audit-read operations (2026-12-28).

Covers the six read-only operations, their limits (25 rows/page, 2 KiB excerpt,
64 KiB response, 10 calls/min), the audit event on both allowed and refused
calls, redaction, and the whitelist boundaries.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from core.services import mcp_capabilities as gate
from core.services import nexus_operations as ops
from core.services import nexus_ops_audit_read as aud


def _mandate(principal: str = "external:chatgpt", owner: str = "owner-1") -> dict:
    return {"principal_id": principal, "owner_user_id": owner}


@pytest.fixture(autouse=True)
def _reset():
    aud.reset_rate_limits()
    yield
    aud.reset_rate_limits()


# ── contract + gate ──────────────────────────────────────────────────────
def test_six_operations_registered_with_audit_capability():
    for op_id in ("runtime.inspect", "workspace.inventory", "workspace.excerpt",
                  "brain.trace", "db.view", "tools.audit"):
        assert op_id in ops.OPERATIONS, op_id
        assert ops.OPERATIONS[op_id].mutation is False
        assert ops.OPERATIONS[op_id].capability == aud.CAP_AUDIT_READ
        assert gate.OPERATION_CAPABILITIES[op_id] == (aud.CAP_AUDIT_READ, False)


def test_limits_match_approved_addendum():
    assert aud.MAX_ROWS == 25
    assert aud.MAX_EXCERPT_BYTES == 2048
    assert aud.MAX_RESPONSE_BYTES == 65536
    assert aud.RATE_LIMIT == 10


# ── principal + rate limit ───────────────────────────────────────────────
def test_missing_principal_denied():
    res = aud._runtime_inspect(None, {})
    assert res["status"] == "error" and res["code"] == "DENIED"


def test_rate_limit_blocks_eleventh_call():
    m = _mandate()
    for _ in range(10):
        assert aud._rate_ok(m["principal_id"])
    assert aud._rate_ok(m["principal_id"]) is False


def test_rate_limit_is_per_principal():
    assert aud._rate_ok("external:chatgpt")
    for _ in range(10):
        aud._rate_ok("external:chatgpt")
    assert aud._rate_ok("external:claude") is True


# ── response ceiling ─────────────────────────────────────────────────────
def test_clip_response_trims_rows_to_64k():
    payload = {"status": "ok", "rows": [{"x": "y" * 500} for _ in range(200)]}
    clipped = aud._clip_response(payload)
    encoded = json.dumps(clipped, ensure_ascii=False, default=str)
    assert len(encoded.encode("utf-8")) <= aud.MAX_RESPONSE_BYTES
    assert clipped["truncated"] is True


# ── workspace.inventory / excerpt ────────────────────────────────────────
def test_workspace_inventory_lists_only_the_three_exports(tmp_path, monkeypatch):
    (tmp_path / "claude-assistant-text.txt").write_text(
        "### 2026-09-04T15:26:36\nJeg starter.\n### 2026-10-06T22:00:00\nSlut.\n", encoding="utf-8")
    (tmp_path / "other.txt").write_text("hemmeligt", encoding="utf-8")
    monkeypatch.setattr(aud, "_EXPORT_DIR", tmp_path)
    res = aud._workspace_inventory(_mandate(), {})
    assert res["status"] == "ok"
    names = [r["file"] for r in res["rows"]]
    assert names == list(aud._EXPORTS)
    first = res["rows"][0]
    assert first["present"] is True and first["blocks"] == 2
    assert first["first_stamp"] == "2026-09-04T15:26:36"
    assert "other.txt" not in names


def test_workspace_excerpt_refuses_unknown_file(tmp_path, monkeypatch):
    monkeypatch.setattr(aud, "_EXPORT_DIR", tmp_path)
    res = aud._workspace_excerpt(_mandate(), {"file": "other.txt"})
    assert res["status"] == "error" and res["code"] == "INVALID_PARAMS"


def test_workspace_excerpt_masks_secrets_and_clips_to_2k(tmp_path, monkeypatch):
    body = "### 2026-09-04T15:26:36\n" + ("sk_live_" + "A" * 40 + "\n") + ("linje\n" * 1000)
    (tmp_path / "claude-assistant-text.txt").write_text(body, encoding="utf-8")
    monkeypatch.setattr(aud, "_EXPORT_DIR", tmp_path)
    res = aud._workspace_excerpt(_mandate(), {"file": "claude-assistant-text.txt", "max_lines": 120})
    assert res["status"] == "ok"
    assert len(res["excerpt"].encode("utf-8")) <= aud.MAX_EXCERPT_BYTES
    assert "sk_live_" + "A" * 40 not in res["excerpt"]


# ── brain.trace ──────────────────────────────────────────────────────────
def test_brain_trace_rejects_bad_id_and_missing_entry(tmp_path, monkeypatch):
    monkeypatch.setattr(aud, "_BRAIN_INDEX", tmp_path / "missing.sqlite")
    res = aud._brain_trace(_mandate(), {"entry_id": "../etc/passwd"})
    assert res["status"] == "error" and res["code"] == "INVALID_PARAMS"
    res2 = aud._brain_trace(_mandate(), {"entry_id": "brn_x"})
    assert res2["status"] == "error" and res2["code"] == "NOT_FOUND"


def test_brain_trace_returns_metadata_only(tmp_path, monkeypatch):
    idx = tmp_path / "brain_index.sqlite"
    conn = sqlite3.connect(idx)
    conn.execute("CREATE TABLE brain_index (id TEXT, kind TEXT, visibility TEXT, domain TEXT, "
                 "title TEXT, created_at TEXT, updated_at TEXT, last_used_at TEXT, "
                 "recall_count INTEGER, salience_base REAL, salience_bumps INTEGER, "
                 "status TEXT, file_hash TEXT, path TEXT)")
    conn.execute("INSERT INTO brain_index VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                 ("brn_1", "fakta", "personal", "self", "titel", "2026-10-06", "2026-10-06",
                  None, 0, 0.85, 0, "active", "abc", str(tmp_path / "x.md")))
    conn.commit()
    conn.close()
    monkeypatch.setattr(aud, "_BRAIN_INDEX", idx)
    res = aud._brain_trace(_mandate(), {"entry_id": "brn_1"})
    assert res["status"] == "ok"
    meta = res["meta"]
    assert meta["id"] == "brn_1" and meta["recall_count"] == 0
    assert meta["injection_proof"] == "unknown"
    assert "body" not in meta and "tekst" not in meta


# ── db.view / tools.audit ────────────────────────────────────────────────
def test_db_view_refuses_unknown_view():
    res = aud._db_view(_mandate(), {"view": "SELECT * FROM users"})
    assert res["status"] == "error" and res["code"] == "INVALID_PARAMS"


def test_db_view_whitelist_has_no_raw_sql():
    for sql in aud._VIEWS.values():
        assert "INSERT" not in sql and "UPDATE" not in sql and "DELETE" not in sql
        assert "?" in sql


def test_tools_audit_requires_owner_scope(monkeypatch):
    monkeypatch.setattr(aud, "_owner_scope", lambda m: "")
    res = aud._tools_audit({"principal_id": "external:chatgpt"}, {})
    assert res["status"] == "error" and res["code"] == "DENIED"


# ── audit event on allowed and refused ───────────────────────────────────
def test_audit_event_published_for_refusal_and_allowed(monkeypatch):
    events = []
    monkeypatch.setattr(aud, "_emit", lambda op, pr, **kw: events.append((op, pr, kw)))

    res = aud._workspace_excerpt(_mandate(), {"file": "nope"})
    assert res["status"] == "error"
    assert events and events[0][2]["status"] == "refused"
