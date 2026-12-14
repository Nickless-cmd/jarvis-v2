"""Tests for nexus_ops_review + nexus_review_store: isolation, gate, persistence."""
from __future__ import annotations

import pytest

from core.runtime import db_core
from core.services import nexus_review_store as store
from core.services.nexus_ops_review import OPERATIONS, OperationRefused

READ, SUBMIT = "nexus.review.read", "nexus.review.submit"


def _m(pid, *caps):
    return {"principal_id": pid, "state": "active", "capabilities": frozenset(caps)}


@pytest.fixture()
def db(monkeypatch, tmp_path):
    db_core.close_pooled_connection()
    monkeypatch.setattr(db_core, "DB_PATH", tmp_path / "t.db")
    yield
    db_core.close_pooled_connection()


def _mk(pid="alice"):
    return store.create_review(principal_id=pid, requested_by="jarvis",
                               target_kind="commit", target_ref="abc123", base_commit="def456")


def test_operations_have_handlers_and_service_names():
    assert set(OPERATIONS) == {"review.list", "review.read", "review.submit"}
    for op in OPERATIONS.values():
        assert op.load is not None and op.status == "implemented"
        assert op.service.startswith("nexus_ops_review.")


def test_principal_isolation(db):
    mine, theirs = _mk("alice"), _mk("bob")
    out = OPERATIONS["review.list"].load(_m("alice", READ), {})
    assert [r["review_id"] for r in out["reviews"]] == [mine["review_id"]]
    foreign = OPERATIONS["review.read"].load(_m("alice", READ), {"review_id": theirs["review_id"]})
    assert foreign["found"] is False
    assert OPERATIONS["review.read"].load(_m("alice", READ), {"review_id": mine["review_id"]})["found"]
    with pytest.raises(OperationRefused):
        OPERATIONS["review.submit"].load(
            _m("alice", SUBMIT), {"review_id": theirs["review_id"], "verdict": "accepted", "rationale": "x"})
    assert store.get_review("bob", theirs["review_id"])["status"] == "requested"


@pytest.mark.parametrize("op_id,cap", [("review.list", SUBMIT), ("review.read", SUBMIT),
                                       ("review.submit", READ)])
def test_capability_gate(db, op_id, cap):
    r = _mk()
    with pytest.raises(OperationRefused):
        OPERATIONS[op_id].load(_m("alice", cap), {"review_id": r["review_id"], "verdict": "accepted", "rationale": "x"})
    with pytest.raises(OperationRefused):
        OPERATIONS[op_id].load(None, {})


def test_submit_persists(db):
    r = _mk()
    out = OPERATIONS["review.submit"].load(
        _m("alice", SUBMIT), {"review_id": r["review_id"], "verdict": "accepted", "rationale": "looks right"})
    assert out["review"]["status"] == "decided"
    stored = store.get_review("alice", r["review_id"])
    assert (stored["decision"], stored["rationale"]) == ("accepted", "looks right")
    assert stored["decided_at"]
    with pytest.raises(OperationRefused):  # no second verdict
        OPERATIONS["review.submit"].load(
            _m("alice", SUBMIT), {"review_id": r["review_id"], "verdict": "rejected", "rationale": "y"})


def test_submit_validation(db):
    r = _mk()
    for params in ({"review_id": r["review_id"], "verdict": "maybe", "rationale": "x"},
                   {"review_id": r["review_id"], "verdict": "accepted", "rationale": " "},
                   {"verdict": "accepted", "rationale": "x"}):
        with pytest.raises(OperationRefused):
            OPERATIONS["review.submit"].load(_m("alice", SUBMIT), params)
    assert store.get_review("alice", r["review_id"])["status"] == "requested"


def test_lifecycle_claim(db):
    r = _mk()
    assert store.claim_review("alice", r["review_id"])["status"] == "claimed"
    assert store.decide_review("alice", r["review_id"], "rejected", "no")["status"] == "decided"
    with pytest.raises(store.ReviewStoreError):
        store.claim_review("alice", r["review_id"])
    with pytest.raises(store.ReviewStoreError):
        store.claim_review("bob", r["review_id"])


def _delivery_fixture(monkeypatch, tmp_path):
    """Real producer path: write_terminal_artifacts against a real agent_runs row."""
    from core.runtime import db_agent_artifacts as art
    from core.runtime import db_agent_contract as contract
    monkeypatch.setenv("HOME", str(tmp_path))
    conn = contract._conn()
    now = "2026-01-01T00:00:00Z"
    conn.execute("INSERT INTO agent_assignments (assignment_id, agent_id, owner_user_id, "
                 "origin_session_id, goal, status, created_at, updated_at) "
                 "VALUES ('asg-1','agent-1','owner','s','g','completed',?,?)", (now, now))
    cols = [r["name"] for r in conn.execute("PRAGMA table_info(agent_runs)").fetchall()]
    vals = {"run_id": "run-1", "assignment_id": "asg-1", "agent_id": "agent-1",
            "attempt_no": 1, "created_at": now, "updated_at": now}
    use = [c for c in cols if c in vals]
    conn.execute(f"INSERT INTO agent_runs ({','.join(use)}) VALUES ({','.join('?'*len(use))})",
                 [vals[c] for c in use])
    conn.commit()
    res = art.write_terminal_artifacts(agent_id="agent-1", assignment_id="asg-1",
                                       owner_user_id="owner", status="completed",
                                       reply="done", summary="s")
    assert res["artifact_error"] == ""
    return art, res["artifact_ref"]


def _read(pid, rid):
    return OPERATIONS["review.read"].load(_m(pid, READ), {"review_id": rid})


def test_review_read_shows_real_delivery(db, monkeypatch, tmp_path):
    art, ref = _delivery_fixture(monkeypatch, tmp_path)
    r = store.create_review(principal_id="alice", requested_by="jarvis",
                            target_kind="artifact", target_ref=ref)
    d = _read("alice", r["review_id"])["delivery"]
    assert d["found"] is True and d["assignment_id"] == "asg-1" and d["run_id"] == "run-1"
    assert d["artifact_integrity"] == "ok"
    assert d["result"]["found"] and d["result"]["status"] == "completed"
    assert d["assignment"] == {"found": True, "status": "completed", "terminal_at": ""}
    assert "worktree" not in d["result"]
    # corrupting the file is surfaced, not hidden
    from pathlib import Path
    Path(art.get_artifact_record(run_id="run-1", name="result.json")["path"]).write_text("{}")
    assert _read("alice", r["review_id"])["delivery"]["artifact_integrity"] == "corrupt"


def test_review_read_missing_delivery_is_found_false(db, monkeypatch, tmp_path):
    _delivery_fixture(monkeypatch, tmp_path)
    for kind, ref in (("artifact", "run-nope/result.json"), ("artifact", "garbage"),
                      ("commit", "abc123")):
        r = store.create_review(principal_id="alice", requested_by="jarvis",
                                target_kind=kind, target_ref=ref)
        d = _read("alice", r["review_id"])["delivery"]
        assert d["found"] is False and d["reason"]
