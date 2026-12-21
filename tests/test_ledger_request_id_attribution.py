"""record_cost: request_id falder tilbage på inference_identity; eksplicit vinder."""
from __future__ import annotations

import sqlite3
from unittest.mock import patch

from core.costing.ledger import record_cost
from core.services import inference_identity as ii

_COLS = """id INTEGER PRIMARY KEY AUTOINCREMENT, lane TEXT NOT NULL, provider TEXT NOT NULL,
model TEXT NOT NULL, input_tokens INTEGER NOT NULL DEFAULT 0, output_tokens INTEGER NOT NULL DEFAULT 0,
cost_usd REAL NOT NULL DEFAULT 0, cache_hit_tokens INTEGER NOT NULL DEFAULT 0,
cache_miss_tokens INTEGER NOT NULL DEFAULT 0, reasoning_tokens INTEGER NOT NULL DEFAULT 0,
user_id TEXT NOT NULL DEFAULT '', run_id TEXT NOT NULL DEFAULT '', request_id TEXT NOT NULL DEFAULT '',
attempt_id TEXT NOT NULL DEFAULT '', producer TEXT NOT NULL DEFAULT '', purpose TEXT NOT NULL DEFAULT '',
provider_request_id TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL"""


def _write(tmp_path, **kw):
    con = sqlite3.connect(str(tmp_path / "c.db"))
    con.execute(f"CREATE TABLE costs ({_COLS})")

    class _Keep:
        def __enter__(s):
            return con

        def __exit__(s, *a):
            return False

    with patch("core.costing.ledger.connect", return_value=_Keep()):
        record_cost(lane="cheap", provider="groq", model="m", input_tokens=1, **kw)
    con.commit()
    return con.execute(
        "SELECT request_id, attempt_id, provider_request_id FROM costs").fetchone()


def test_request_id_falder_tilbage_paa_identitet(tmp_path):
    with ii.attempt("prod", "purp") as att:
        ii.note_provider_request_id("prov-123")
        row = _write(tmp_path)
    assert row == (att, att, "prov-123")


def test_eksplicit_request_id_bevares(tmp_path):
    with ii.attempt("prod", "purp") as att:
        row = _write(tmp_path, request_id="req-explicit")
    assert row[0] == "req-explicit" and row[1] == att


def test_uden_identitet_er_request_id_tom(tmp_path):
    assert _write(tmp_path)[0] == ""
