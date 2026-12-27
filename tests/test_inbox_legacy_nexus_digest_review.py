"""A historical delivery, read or expiry never proves source treatment."""
import sqlite3

from core.services.inbox_closure_plan import assess_all, assess_row


def _row(kind, source_id, run_id=""):
    return {"id": 1, "bruger_id": "L", "session_id": "", "kildetype": kind,
            "kilde_id": source_id, "oprettende_run_id": run_id,
            "status": "aaben", "binding_version": 0, "binding_json": "",
            "vist_at": "2026-12-26T12:00Z", "leveret_at": "2026-12-26T12:01Z",
            "expires_at": "2026-12-20T00:00Z"}


def test_nexus_delivery_and_view_still_require_fenced_message_and_gate():
    conn = sqlite3.connect(":memory:")
    before = conn.total_changes
    result = assess_row(conn, _row("nexus", "nxm_abc123"))
    assert result["disposition"] == "review"
    assert result["target_status"] is None
    assert result["reason_code"] == "nexus_cross_store_snapshot_required"
    assert result["source_id"] == "nxm_abc123"
    assert "treatment" in result["obligations"]
    assert conn.total_changes == before
    assert assess_row(conn, _row("nexus", "thread-abc"))["reason_code"] == (
        "nexus_message_identity_unverified")
    conn.close()


def test_digest_exact_run_and_expiry_still_need_owner_review_policy():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE visible_runs (run_id,user_id,session_id,status)")
    conn.execute("INSERT INTO visible_runs VALUES ('run-1','L','chat','completed')")
    row = _row("digest", "referat-run-1", "run-1")
    row["session_id"] = "chat"
    result = assess_row(conn, row)
    assert result["disposition"] == "review"
    assert result["target_status"] is None
    assert result["reason_code"] == "digest_treatment_unverified"
    assert result["source_id"] == "run-1"
    assert result["evidence_refs"] == ["visible_runs:run-1"]
    assert assess_row(conn, _row("digest", "referat-run-2", "run-1"))[
        "reason_code"] == "digest_run_identity_unverified"
    conn.close()


def test_historical_k_l_inventory_does_not_reduce_criterion_8_from_reviews():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE inbox_items (id INTEGER PRIMARY KEY, bruger_id TEXT, "
                 "session_id TEXT, kildetype TEXT, kilde_id TEXT, "
                 "oprettende_run_id TEXT, status TEXT, binding_version INTEGER, "
                 "binding_json TEXT, vist_at TEXT, leveret_at TEXT, expires_at TEXT)")
    conn.execute("CREATE TABLE visible_runs (run_id,user_id,session_id,status)")
    rows = [(i, "K" if i <= 195 else "L", "nexus" if i <= 71 else "digest",
             f"nxm_{i}" if i <= 71 else f"referat-run-{i}",
             "" if i <= 71 else f"run-{i}") for i in range(1, 404)]
    conn.executemany("INSERT INTO inbox_items (id,bruger_id,kildetype,kilde_id,"
                     "oprettende_run_id,status,binding_version,binding_json,"
                     "vist_at,leveret_at,expires_at) VALUES (?,?,?,?,?,'aaben',0,'',"
                     "'seen','delivered','2026-12-20T00:00Z')", rows)
    conn.commit()
    before = conn.total_changes
    snapshot = assess_all(conn, canonical_owner="K", legacy_owner="L")
    assert snapshot["criterion_8"]["open"] == 403
    assert snapshot["criterion_8"]["breach"] is True
    assert snapshot["dispositions"] == {"review": 403}
    assert all(row["target_status"] is None for row in snapshot["rows"])
    assert conn.total_changes == before
    conn.close()
