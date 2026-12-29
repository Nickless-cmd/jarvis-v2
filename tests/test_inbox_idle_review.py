"""Exercise the actual scheduler batch against isolated source and inbox stores."""
from datetime import datetime, timedelta, UTC
import json

import pytest

from tests.inbox_admission_support import world
from tests.test_inbox_verified_closure import proofs
from core.runtime import db_visible, state_store
from core.services import inbox_idle_review as job, inbox_batch_sources as sources

TEXT = "Alle tre leverancer er kontrolleret og afsluttet."


@pytest.fixture
def batch(world, tmp_path, monkeypatch):
    _, db, _, session, other, *_ = world
    monkeypatch.setattr(job.proof.inbox_state, "_ejer_id", lambda: "owner")
    monkeypatch.setattr(job.proof.inbox_state, "normaliser_indbakke_bruger", lambda x: x)
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path)
    monkeypatch.setattr(job, "_idle", lambda: True)
    monkeypatch.setattr(job, "_local_review", answer)
    with db.connect() as conn:
        db_visible.ensure_visible_tables(conn)
    def add(n=1, text=TEXT, sid=session):
        rid = "autonomous-" + str(n)
        ts = (datetime.now(UTC) - timedelta(minutes=10)).isoformat()
        report = sources.autonomous_run_digest.byg_referat(session_id=sid, output=text)
        db.opret_eller_hent(bruger_id="owner", kildetype="digest", kilde_id="referat-"+rid,
                            oprettende_run_id=rid, session_id=sid, beskrivelse=report)
        with db.connect() as c:
            c.execute("UPDATE inbox_items SET created_at=? WHERE oprettende_run_id=?", (ts, rid))
            checks = json.dumps({k: {"outcome": "passed"} for k in sources._CHECKS})
            c.execute("""INSERT INTO visible_runs(run_id,lane,provider,model,status,started_at,
                finished_at,session_id,user_id,text_preview,verified_delivery,verification_basis)
                VALUES(?,'primary','local','test','completed',?,?,?,'owner',?,1,?)""",
                      (rid, ts, ts, sid, text, checks))
    return db, add, other


def answer(reports):
    return {i: {"decision": "reviewed_now", "quote": r.partition("\n\n")[2]} for i, r in reports.items()}


def ledger(db):
    with db.connect() as c:
        return job._read_state(c, job._KEY + "owner")


def items(db):
    with db.connect() as c:
        return [dict(r) for r in c.execute("SELECT * FROM inbox_items ORDER BY id")]


def test_bounded_isolated_with_evidence_and_cooldown(batch):
    db, add, other = batch
    for i in range(10):
        add(i, sid=other) if i == 1 else add(i)
    assert job.run_once() == {"reviewed_now": 8}
    assert job.run_once() is None
    data = items(db)
    assert data[1]["status"] == data[-1]["status"] == "aaben"
    receipt = json.loads(data[0]["afgjort_grund"])
    assert receipt["run"] == "autonomous-0" and receipt["quote_hash"] == sources.fingerprint(TEXT)
    assert TEXT not in data[0]["afgjort_grund"] and TEXT not in str(ledger(db))


@pytest.mark.parametrize("sql", [
    "UPDATE visible_runs SET verified_delivery=0",
    "UPDATE visible_runs SET verification_basis='{}'",
    "UPDATE visible_runs SET user_id='other'",
    "UPDATE visible_runs SET status='interrupted'",
    "UPDATE visible_runs SET session_id='different'",
    "UPDATE visible_runs SET text_preview='different'",
    "UPDATE inbox_items SET kilde_id='different'",
    "UPDATE inbox_items SET kraever_handling=1",
    "UPDATE inbox_items SET admission_state='needs_reconcile'",
    "UPDATE inbox_items SET claim_token='occupied'",
    "UPDATE inbox_items SET binding_version=1",
])
def test_source_proof_required(batch, monkeypatch, sql):
    db, add, _ = batch
    add()
    with db.connect() as c:
        c.execute(sql)
    before = items(db)
    monkeypatch.setattr(job, "_local_review", lambda reports: pytest.fail("not eligible"))
    job.run_once()
    assert items(db) == before


@pytest.mark.parametrize("reason", ["needs_work", "needs_owner", "made_up", "empty", "error", "pending"])
def test_negative_or_invalid_review_never_closes(batch, monkeypatch, reason):
    db, add, _ = batch
    add(text="Afventer godkendelse af resultatet." if reason == "pending" else TEXT)
    def respond(reports):
        if reason == "error":
            raise TimeoutError
        if reason == "empty":
            return {}
        if reason == "made_up":
            return {i: {"decision": "reviewed_now", "quote": "A hallucinated result"} for i in reports}
        assert reason != "pending"
        return {i: {"decision": reason, "quote": TEXT} for i in reports}
    monkeypatch.setattr(job, "_local_review", respond)
    job.run_once()
    assert items(db)[0]["status"] == "aaben" and len(ledger(db)["seen"]) == 1


@pytest.mark.parametrize("change", ["row", "source", "busy", "active", "pause"])
def test_source_and_idle_rechecked_after_inference(batch, monkeypatch, change):
    db, add, _ = batch
    add()
    def respond(reports):
        with db.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            if change == "source":
                c.execute("UPDATE visible_runs SET verified_delivery=0")
            elif change == "row":
                c.execute("UPDATE inbox_items SET task_id='task'")
            elif change == "active":
                c.execute("UPDATE visible_runs SET status='running'")
            elif change == "pause":
                c.execute("INSERT INTO runtime_state_kv VALUES(?,?,?)",
                          (job._KEY+"owner", '{"paused":true}', "now"))
            else:
                monkeypatch.setattr(job, "_idle", lambda: False)
        return answer(reports)
    monkeypatch.setattr(job, "_local_review", respond)
    assert job.run_once() is None
    assert items(db)[0]["status"] == "aaben" and "last" not in ledger(db)


def test_source_receipts_and_no_replay(proofs, batch):
    db, *_ = proofs
    assert job.run_once() == {"already_handled": 2}
    assert all(r["status"] == "afsluttet_af_kilde" for r in items(db))


def test_keep_unanswered_and_owner_decisions(proofs, batch, monkeypatch):
    db, msg, _, task, _, save = proofs
    msg["processing_status"] = "pending"
    task["status"] = "running"
    save()
    db.opret_eller_hent(bruger_id="owner", kildetype="worktree_decision", kilde_id="tree")
    assert job.run_once() == {"nexus_pending": 1, "source_receipt_required": 1}
    now = job.time.time()
    monkeypatch.setattr(job.time, "time", lambda: now+70)
    assert job.run_once() == {"needs_owner": 1}
    monkeypatch.setattr(job.time, "time", lambda: now+140)
    saved = ledger(db)
    assert job.run_once() is None and ledger(db) == saved
    assert all(r["status"] == "aaben" for r in items(db))


def test_no_two_workers_and_no_writes_when_idle_is_lost(batch, monkeypatch):
    db, add, _ = batch
    add()
    with state_store._path("inbox_idle_review").with_suffix(".lock").open("a+") as f:
        job.fcntl.flock(f, job.fcntl.LOCK_EX)
        assert job.run_once() is None
    monkeypatch.setattr(job, "_idle", lambda: False)
    assert job.run_once() is None
    assert not ledger(db) and items(db)[0]["status"] == "aaben"


def test_atomic_receipt_and_progress(batch):
    db, add, _ = batch
    add()
    with db.connect() as c:
        c.execute("""CREATE TRIGGER reject_progress BEFORE INSERT ON runtime_state_kv
                  BEGIN SELECT RAISE(ABORT,'no ledger'); END""")
    import sqlite3
    with pytest.raises(sqlite3.IntegrityError):
        job.run_once()
    assert items(db)[0]["status"] == "aaben"


def test_poller_schedules_after_waker_and_survives_review_failure(monkeypatch):
    from core.services import (scheduled_tasks as poll, inbox_idle_waker, nexus_inbox_routine,
                               autonomous_side_task_dispatcher)
    seen = []
    monkeypatch.setattr(poll, "_fire_due_tasks", lambda: None)
    monkeypatch.setattr(inbox_idle_waker, "vaek_alle_ejere", lambda: seen.append("wake"))
    monkeypatch.setattr(nexus_inbox_routine, "periodisk_kontrol", lambda: None)
    monkeypatch.setattr(autonomous_side_task_dispatcher, "dispatch_one", lambda: None)
    def review():
        seen.append("review")
        raise RuntimeError
    monkeypatch.setattr(job, "schedule", review)
    monkeypatch.setattr(poll._poller_stop, "is_set", lambda: "wait" in seen)
    monkeypatch.setattr(poll._poller_stop, "wait", lambda seconds: seen.append("wait"))
    poll._poller_loop()
    assert seen == ["wake", "review", "wait"]


@pytest.mark.parametrize("kind", ["unloaded", "duplicates", "unknown", "truncated", "good"])
def test_local_model_is_bounded_and_exact(monkeypatch, kind):
    import httpx
    old = httpx.Client
    def handler(req):
        assert req.url.host == "127.0.0.1"
        if req.url.path == "/api/ps":
            models = [] if kind == "unloaded" else [{"name": job._MODEL}]
            return httpx.Response(200, json={"models": models})
        assert req.url.path == "/api/chat" and kind != "unloaded"
        assert json.loads(req.content)["model"] == job._MODEL
        answer = {"id": 3 if kind == "unknown" else 2, "decision": "reviewed_now", "quote": TEXT}
        content = json.dumps({"reviews": [answer] * (2 if kind == "duplicates" else 1)})
        return httpx.Response(200, json={"model": job._MODEL, "message": {"content": content},
                               "done_reason": "length" if kind == "truncated" else "stop"})
    monkeypatch.setattr(httpx, "Client", lambda **kw: old(transport=httpx.MockTransport(handler), **kw))
    assert bool(job._review({2: "Rapport\n\n"+TEXT})) == (kind == "good")


def test_stale_reservation_cannot_freeze_unrelated_reports(batch):
    db, add, _ = batch
    add()
    add(2)
    with db.connect() as c:
        c.execute("""UPDATE inbox_items SET admission_state='starting', claim_token='old',
                     claim_expires_at='2025-01-01T10:00:00+00:00' WHERE oprettende_run_id='autonomous-1'""")
    assert job.run_once() == {"protected": 1, "reviewed_now": 1}
    assert [r["status"] for r in items(db)] == ["aaben", "done"]
