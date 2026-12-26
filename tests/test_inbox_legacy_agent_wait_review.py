"""Historical agent-wait receipts are evidence, not closure authority."""
import json
import sqlite3

from core.services.inbox_closure_plan import assess_row


def _case(*, ack=True, owner="K", session="code-1"):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE agent_wait_contracts (contract_id TEXT, wake_task_id TEXT,
            assignment_ids_json TEXT, owner_user_id TEXT, origin_session_id TEXT,
            status TEXT, condition TEXT, updated_at TEXT);
        CREATE TABLE agent_assignments (assignment_id TEXT, status TEXT,
            owner_user_id TEXT, origin_session_id TEXT, terminal_at TEXT);
        CREATE TABLE agent_result_outbox (message_id TEXT, assignment_id TEXT,
            result_type TEXT, delivery_status TEXT, owner_user_id TEXT,
            origin_session_id TEXT);
        CREATE TABLE agent_feed_refs (ref_kind TEXT, ref_id TEXT,
            acknowledged_at TEXT, owner_user_id TEXT, origin_session_id TEXT);
    """)
    conn.execute("INSERT INTO agent_wait_contracts VALUES (?,?,?,?,?,?,?,?)",
                 ("wait-1", "agentwake-wait-1", json.dumps(["a1"]), owner,
                  session, "fired", "all_terminal", "2026-12-26T12:00Z"))
    conn.execute("INSERT INTO agent_assignments VALUES (?,?,?,?,?)",
                 ("a1", "completed", owner, session, "2026-12-26T11:00Z"))
    conn.execute("INSERT INTO agent_result_outbox VALUES (?,?,?,?,?,?)",
                 ("m1", "a1", "agent_result", "acknowledged" if ack else "pending",
                  owner, session))
    conn.execute("INSERT INTO agent_feed_refs VALUES (?,?,?,?,?)",
                 ("agent", "a1", "2026-12-26T12:00Z" if ack else "", owner, session))
    row = {"id": 1, "bruger_id": "K", "session_id": "", "task_id": "agentwake-wait-1",
           "kildetype": "vaekning", "kilde_id": "agentwake-wait-1",
           "status": "aaben", "binding_version": 0, "binding_json": ""}
    return conn, row


def test_double_ack_still_needs_owner_home_treatment_and_followup():
    conn, row = _case(owner="L")
    before = conn.total_changes
    result = assess_row(conn, row)
    assert result["disposition"] == "review"
    assert result["target_status"] is None
    assert result["reason_code"] == "agent_wait_ack_not_treatment"
    assert result["acknowledged_assignments"] == 1
    assert result["owner_relation"] == "needs_fresh_two_way_alias_proof"
    assert result["home_relation"] == "historical_home_unverified"
    assert result["source_revision"]
    assert conn.total_changes == before
    conn.close()


def test_missing_receipt_and_scope_conflict_stay_under_review():
    conn, row = _case(ack=False)
    assert assess_row(conn, row)["reason_code"] == "agent_wait_result_ack_pending"
    conn.execute("UPDATE agent_result_outbox SET owner_user_id='other'")
    assert assess_row(conn, row)["reason_code"] == "agent_wait_result_scope_conflict"
    conn.close()


def test_duplicate_result_receipts_are_ambiguous():
    conn, row = _case()
    conn.execute("INSERT INTO agent_result_outbox VALUES (?,?,?,?,?,?)",
                 ("m2", "a1", "agent_result", "acknowledged", "K", "code-1"))
    result = assess_row(conn, row)
    assert result["disposition"] == "review"
    assert result["reason_code"] == "agent_wait_ambiguous_result_receipts"
    conn.close()


def test_missing_contract_or_unavailable_schema_never_becomes_empty_success():
    conn, row = _case()
    conn.execute("DELETE FROM agent_wait_contracts")
    assert assess_row(conn, row)["reason_code"] == "agent_wait_contract_missing"
    conn.execute("DROP TABLE agent_wait_contracts")
    assert assess_row(conn, row)["disposition"] == "unavailable"
    conn.close()


def test_other_wake_without_exact_contract_is_unknown():
    conn, row = _case()
    row["task_id"] = "scheduled-1"
    result = assess_row(conn, row)
    assert result["reason_code"] == "legacy_wake_source_unknown"
    assert result["target_status"] is None
    conn.close()
