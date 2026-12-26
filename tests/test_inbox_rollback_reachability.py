"""Synthetic rollback preflight: absence of a pilot marker never proves safety."""
from __future__ import annotations

import sqlite3

from scripts.inbox_rollback_reachability import assess


def _db(tmp_path):
    conn = sqlite3.connect(tmp_path / "inbox.db")
    conn.execute("CREATE TABLE inbox_items (bruger_id TEXT, session_id TEXT, status TEXT, "
                 "kraever_handling INTEGER, vist_at TEXT, leveret_at TEXT)")
    return conn


def test_no_skriv_t0_but_viewed_nongating_k_row_is_unsafe(tmp_path):
    conn = _db(tmp_path)
    conn.execute("INSERT INTO inbox_items VALUES ('K','code-1','aaben',0,'seen','delivered')")
    conn.commit()
    result = assess(conn, canonical_owner="K", legacy_owner="L")
    assert result["verdict"] == "unsafe"
    assert result["canonical_open"] == 1
    assert result["homes"]["code-1"]["open"] == 1
    assert result["automatic_rollback_safe"] is False
    conn.close()


def test_no_skriv_t0_and_unread_k_row_is_unsafe(tmp_path):
    conn = _db(tmp_path)
    conn.execute("INSERT INTO inbox_items VALUES ('K','code-2','aaben',0,'','')")
    conn.commit()
    result = assess(conn, canonical_owner="K", legacy_owner="L")
    assert result["verdict"] == "unsafe"
    assert result["canonical_open"] == 1
    conn.close()


def test_closed_history_must_remain_reachable_after_rollback(tmp_path):
    conn = _db(tmp_path)
    conn.execute("INSERT INTO inbox_items VALUES ('K','chat-1','done',0,'','')")
    conn.commit()
    result = assess(conn, canonical_owner="K", legacy_owner="L")
    assert result["verdict"] == "unsafe"
    assert result["reason"] == "canonical_history_unreachable"
    conn.close()


def test_empty_snapshot_is_unknown_until_reader_and_transition_are_proven(tmp_path):
    conn = _db(tmp_path)
    result = assess(conn, canonical_owner="K", legacy_owner="L")
    assert result["verdict"] == "unknown"
    assert result["automatic_rollback_safe"] is False
    assert result["needs_serialized_revalidation"] is True
    conn.close()


def test_missing_source_and_invalid_scope_fail_closed(tmp_path):
    conn = sqlite3.connect(tmp_path / "empty.db")
    assert assess(conn, canonical_owner="K", legacy_owner="L")["verdict"] == "unknown"
    assert assess(conn, canonical_owner="K", legacy_owner="K")["reason"] == "invalid_owner_scope"
    conn.close()
