"""Synthetic, read-only closure assessments; no live source or owner migration."""
from __future__ import annotations

import json
import sqlite3

from core.services.agent_result_inbox_adapter import _assignment_lineage
from core.services.inbox_closure_plan import assess_all, assess_row


def _db():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE inbox_items (id INTEGER PRIMARY KEY, bruger_id TEXT, session_id TEXT,
            kildetype TEXT, kilde_id TEXT, status TEXT, binding_version INTEGER,
            binding_json TEXT, vist_at TEXT, leveret_at TEXT, expires_at TEXT);
        CREATE TABLE agent_assignments (assignment_id TEXT, agent_id TEXT,
            owner_user_id TEXT, origin_session_id TEXT, parent_agent_id TEXT,
            parent_run_id TEXT, operation TEXT, created_at TEXT, status TEXT,
            terminal_at TEXT, source_binding_json TEXT);
        CREATE TABLE agent_result_outbox (message_id TEXT, assignment_id TEXT,
            result_type TEXT, owner_user_id TEXT, origin_session_id TEXT,
            sender_agent_id TEXT, delivery_status TEXT, updated_at TEXT);
        CREATE TABLE agent_feed_refs (ref_kind TEXT, ref_id TEXT, owner_user_id TEXT,
            origin_session_id TEXT, acknowledged_at TEXT, acknowledged_by TEXT);
    """)
    return conn


def _result(conn, *, owner="K", session="code-1", delivery="acknowledged", ack="2026-12-26T12:00Z"):
    scope = {"owner_id": owner, "session_id": session, "domain": "code",
             "workspace": "/tmp/work", "workspace_kind": "repo", "workspace_root": "/tmp"}
    binding = {"source_kind": "agent_result", "source_id": "assignment-1",
               "occurrence_id": "message-1", "scope": scope,
               "authority_ref": "agent_result:assignment-1:message-1"}
    lineage = _assignment_lineage(
        assignment_id="assignment-1", agent_id="agent-1", owner_id=owner,
        session_id=session, parent_agent_id="", parent_run_id="", operation="dispatch",
        created_at="2026-12-26T11:00Z")
    source_binding = {"version": 1, "source_kind": "agent_result", "scope": scope,
                      "role": "owner", "assignment_id": "assignment-1",
                      "agent_id": "agent-1", "parent_agent_id": "", "parent_run_id": "",
                      "operation": "dispatch", "created_at": "2026-12-26T11:00Z",
                      "lineage": lineage}
    binding["lineage"] = lineage
    conn.execute("INSERT INTO inbox_items VALUES (1,?,?,?,?,?,?,?,?,?,?)",
                 (owner, session, "agent_result", "message-1", "aaben", 1,
                  json.dumps(binding), "seen", "delivered", "2026-12-25T00:00Z"))
    conn.execute("INSERT INTO agent_assignments VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                 ("assignment-1", "agent-1", owner, session, "", "", "dispatch",
                  "2026-12-26T11:00Z", "completed", "2026-12-26T11:30Z", json.dumps(source_binding)))
    conn.execute("INSERT INTO agent_result_outbox VALUES (?,?,?,?,?,?,?,?)",
                 ("message-1", "assignment-1", "agent_result", owner, session,
                  "agent-1", delivery, "2026-12-26T12:00Z"))
    conn.execute("INSERT INTO agent_feed_refs VALUES (?,?,?,?,?,?)",
                 ("agent", "assignment-1", owner, session, ack, owner if ack else ""))
    conn.commit()


def _assess(conn):
    return assess_row(conn, dict(conn.execute("SELECT * FROM inbox_items WHERE id=1").fetchone()))


def test_exact_agent_result_with_both_acks_still_lacks_treatment():
    conn = _db()
    _result(conn)
    result = _assess(conn)
    assert result["disposition"] == "review"
    assert result["target_status"] is None
    assert result["reason_code"] == "agent_result_treatment_unverified"
    assert result["delivery_proven"] is True and result["treatment_proven"] is False
    assert result["source_revision"] and len(result["evidence_refs"]) == 3
    assert conn.execute("SELECT status FROM inbox_items").fetchone()[0] == "aaben"
    conn.close()


def test_model_delivery_and_expiry_do_not_replace_feed_ack():
    conn = _db()
    _result(conn, delivery="claimed_by_model_step", ack="")
    result = _assess(conn)
    assert result["disposition"] == "retain"
    assert result["reason_code"] == "result_ack_pending"
    conn.close()


def test_foreign_owner_or_session_receipt_cannot_close():
    conn = _db()
    _result(conn)
    conn.execute("UPDATE agent_feed_refs SET owner_user_id='other', origin_session_id='other-session'")
    conn.commit()
    result = _assess(conn)
    assert result["disposition"] == "review"
    assert result["reason_code"] == "result_receipt_scope_conflict"
    conn.close()


def test_acked_failed_result_keeps_followup_under_review():
    conn = _db()
    _result(conn)
    conn.execute("UPDATE agent_assignments SET status='failed'")
    conn.commit()
    result = _assess(conn)
    assert result["disposition"] == "review"
    assert result["reason_code"] == "terminal_failure_followup_unverified"
    assert result["target_status"] is None
    conn.close()


def test_wrong_occurrence_and_malformed_binding_fail_closed():
    conn = _db()
    _result(conn)
    conn.execute("UPDATE agent_result_outbox SET message_id='another-message'")
    conn.commit()
    assert _assess(conn)["reason_code"] == "result_receipt_scope_conflict"
    conn.execute("UPDATE inbox_items SET binding_json=?", (json.dumps({
        "source_kind": "agent_result", "source_id": "assignment-1",
        "occurrence_id": "message-1", "scope": ["malformed"]}),))
    conn.commit()
    assert _assess(conn)["disposition"] == "review"
    conn.close()


def test_full_inventory_keeps_unknown_and_legacy_rows_visible():
    conn = _db()
    _result(conn)
    conn.execute("INSERT INTO inbox_items VALUES (2,'L','chat-1','digest','digest-1',"
                 "'aaben',0,'','seen','delivered','2026-12-20T00:00Z')")
    conn.execute("INSERT INTO inbox_items VALUES (3,'unknown','chat-2','future_type','x',"
                 "'aaben',0,'','','','')")
    conn.commit()
    snapshot = assess_all(conn)
    assert snapshot["total_open"] == 3
    assert {row["row_id"] for row in snapshot["rows"]} == {1, 2, 3}
    assert snapshot["dispositions"] == {"review": 3}
    assert all(row["target_status"] is None for row in snapshot["rows"])
    assert snapshot["rows"][1]["reason_code"] == "digest_run_identity_unverified"
    assert snapshot["transition_authorized"] is False
    assert snapshot["criterion_8"]["status"] == "unavailable"
    conn.close()


def test_missing_source_schema_is_unavailable_not_empty_success():
    conn = sqlite3.connect(":memory:")
    row = {"id": 1, "bruger_id": "K", "session_id": "code-1",
           "kildetype": "agent_result", "kilde_id": "message-1", "status": "aaben",
           "binding_version": 1, "binding_json": json.dumps({
               "source_kind": "agent_result", "source_id": "assignment-1",
               "occurrence_id": "message-1", "scope": {"owner_id": "K", "session_id": "code-1"}})}
    result = assess_row(conn, row)
    assert result["disposition"] == "unavailable"
    assert result["reason_code"] == "source_unavailable"
    conn.close()


def test_full_inventory_beyond_500_and_criterion_8_boundary():
    conn = _db()
    conn.executemany("INSERT INTO inbox_items (id,bruger_id,session_id,kildetype,kilde_id,"
                     "status,binding_version,binding_json) VALUES (?,?,?,?,?,'aaben',0,'')",
                     [(i, "K" if i <= 399 else "unresolved", "chat", "future", str(i))
                      for i in range(1, 601)])
    conn.commit()
    before = conn.total_changes
    result = assess_all(conn, canonical_owner="K", legacy_owner="L")
    assert result["total_open"] == 600
    assert len({r["row_id"] for r in result["rows"]}) == 600
    assert result["criterion_8"] == {"scope": "canonical_plus_legacy_owner",
                                     "open": 399, "threshold": 400, "breach": False,
                                     "other_or_unresolved_open": 201}
    assert conn.total_changes == before
    conn.close()


def test_criterion_8_breaches_at_exactly_400():
    conn = _db()
    conn.executemany("INSERT INTO inbox_items (id,bruger_id,kildetype,kilde_id,status) "
                     "VALUES (?,'K','future',?,'aaben')",
                     [(i, str(i)) for i in range(1, 401)])
    conn.commit()
    result = assess_all(conn, canonical_owner="K", legacy_owner="L")
    assert result["criterion_8"]["open"] == 400
    assert result["criterion_8"]["breach"] is True
    conn.close()


def test_historical_shape_195_plus_208_plus_13_keeps_every_row():
    conn = _db()
    conn.execute("CREATE TABLE agent_worktrees (assignment_id,worktree_id,owner_user_id,status,decision,decided_at)")
    conn.execute("CREATE TABLE scheduled_tasks (task_id,owner_id,scheduled_for_user_id,session_id,"
                 "occurrence_id,status,accepted_run_id,terminal_outcome,terminal_at)")
    groups = [("K", "vaekning", 193), ("K", "digest", 2),
              ("L", "vaekning", 2), ("L", "digest", 87),
              ("L", "nexus", 71), ("L", "worktree_decision", 20),
              ("L", "scheduled", 13), ("L", "routine_event", 7),
              ("L", "genstart", 4), ("L", "run_closure", 3),
              ("L", "background_attention", 1),
              ("unresolved", "mixed_unknown", 13)]
    values = []
    for owner, kind, n in groups:
        values.extend((owner, kind) for _ in range(n))
    # Give each row a stable unique ID; this fixture describes measured shape,
    # not a copy of production contents or a cleanup candidate set.
    values = [(i, owner, kind) for i, (owner, kind) in enumerate(values, 1)]
    conn.executemany("INSERT INTO inbox_items (id,bruger_id,kildetype,kilde_id,status) "
                     "VALUES (?,?,?,?,'aaben')",
                     [(i, owner, kind, str(i)) for i, owner, kind in values])
    conn.commit()
    snapshot = assess_all(conn, canonical_owner="K", legacy_owner="L")
    assert snapshot["total_open"] == 416
    assert snapshot["criterion_8"] == {"scope": "canonical_plus_legacy_owner",
                                       "open": 403, "threshold": 400, "breach": True,
                                       "other_or_unresolved_open": 13}
    assert len(snapshot["rows"]) == len({row["row_id"] for row in snapshot["rows"]})
    assert snapshot["dispositions"] == {"review": 416}
    assert sum(1 for row in snapshot["rows"] if row["stored_owner"] == "unresolved") == 13
    conn.close()
