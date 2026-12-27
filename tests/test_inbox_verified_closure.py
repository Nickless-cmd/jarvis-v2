"""Source-specific reconciliation must never convert delivery into treatment."""
from datetime import datetime, UTC, timedelta
import json
import sqlite3

import pytest

from tests.inbox_admission_support import world
from core.services import inbox_verified_closure as service
from core.runtime import state_store, db_inbox_admission as admission

MID = "nxm_abc123"
REF = "nxm_abc124"


@pytest.fixture
def proofs(world, tmp_path, monkeypatch):
    _, db, _, session, *_ = world
    monkeypatch.setattr(service.inbox_state, "_ejer_id", lambda: "owner")
    monkeypatch.setattr(service.inbox_state, "normaliser_indbakke_bruger", lambda x: x)
    monkeypatch.setattr(service.nexus_inbox, "_root", lambda: tmp_path)
    monkeypatch.setattr(service.nexus_sender_proof, "verify_record",
                        lambda m: {"state": m.get("verified", "verified")})
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path)
    now = datetime.now(UTC)
    ts = now.isoformat()
    def message(mid, sender, recipient):
        path = tmp_path / (mid + ".md")
        path.write_text("data")
        return dict(message_id=mid, sender_principal=sender, recipient_principal=recipient,
                    thread_id="thread", delivery_status="stored", created_at=now.timestamp(),
                    body_path=str(path), body_bytes=4, priority="normal", summary="sample")
    msg = message(MID, "external:test", "jarvis")
    reply = message(REF, "jarvis", "external:test")
    reply.update(reply_to=MID, message_type="answer")
    msg.update(processing_status="processed", message_type="question", read_by={"jarvis": 1},
               read_status="read", model_activation_status="observed_reply",
               response_refs=[REF], processed_at=ts, processed_evidence="besvaret af jarvis med " + REF)
    db.opret_eller_hent(bruger_id="owner", kildetype="nexus", kilde_id=MID,
                       output_sti=msg["body_path"], output_bytes=4,
                       beskrivelse=service.nexus_attention.beskrivelse_for(msg))
    tid = "task1"
    admission.register_occurrence(owner="owner", kind="side_task", source_id=tid,
                                  occurrence="attempt:1", payload=dict(tekst="task", task_id=tid,
                                                                       origin="side-task-inspect"))
    ended = datetime.now(UTC).isoformat()
    task = dict(side_task_id=tid, owner_user_id="owner", origin_session_id=session, status="completed",
                resolved_at=ended, created_at=(now-timedelta(seconds=2)).isoformat(),
                transition_history=[{"from":"running", "to":"completed", "at":ended}],
                bevis="Source completion report")
    payload = dict(principal_id="jarvis", message_id=MID, response_ref=REF, evidence=msg["processed_evidence"])
    with db.connect() as conn:
        conn.execute("INSERT INTO events(kind, created_at, payload_json) VALUES(?,?,?)",
                     ("nexus.message_processed", ts, json.dumps(payload)))
    stores = { "nexus_messages": {MID: msg, REF: reply}, "nexus_response_gate": {}, "side_tasks": [task]}
    def save():
        for key, data in stores.items():
            with state_store.med_laas(key):
                state_store.save_json_private(key, data)
    save()
    return db, msg, reply, task, stores, save


def test_proof_preview_apply_idempotent(proofs):
    db, *_ = proofs
    plan = service.reconcile()
    assert plan["verified"] == {"nexus": 1, "vaekning": 1}
    assert not plan["closed"]
    assert service.reconcile(expected=plan["plan"])["closed"] == 2
    assert service.reconcile()["verified"] == {}
    with db.connect() as c:
        rows = c.execute("SELECT id,status,afgjort_grund FROM inbox_items WHERE bruger_id='owner'").fetchall()
    assert len(rows) == 2
    for row in rows:
        assert row[1] == "afsluttet_af_kilde" and json.loads(row[2])["row"] == row[0]


@pytest.mark.parametrize("fault", ["gate","read_only","wrong_thread","changed","anonymous","delivery",
                                   "wrong_owner","no_proof","wrong_attempt","other_home","forged","lost_event"])
def test_negative_proofs_and_changed_preview(proofs, fault):
    db, msg, reply, task, stores, save = proofs
    plan = service.reconcile()
    if fault == "gate":
        stores["nexus_response_gate"][MID] = {"obligation_open":True}
    elif fault == "read_only":
        msg["processing_status"] = "pending"
    elif fault == "wrong_thread":
        reply["thread_id"] = "unrelated"
    elif fault == "changed":
        msg["summary"] = "changed"
    elif fault == "anonymous":
        reply["sender_principal"] = "external:other"
    elif fault == "delivery":
        msg["processed_evidence"] = "delivered"
    elif fault == "wrong_owner":
        task["owner_user_id"] = "other"
    elif fault == "no_proof":
        task["bevis"] = ""
    elif fault == "wrong_attempt":
        task["autonomy_attempts"] = 1
    elif fault == "other_home":
        task["origin_session_id"] = "unknown"
    elif fault == "forged":
        reply["verified"] = "unverified"
    elif fault == "lost_event":
        with db.connect() as c:
            c.execute("DELETE FROM events WHERE kind='nexus.message_processed'")
    save()
    assert sum(service.reconcile()["verified"].values()) == 1
    with pytest.raises(ValueError):
        service.reconcile(expected=plan["plan"])
    with db.connect() as c:
        assert c.execute("SELECT COUNT(*) FROM inbox_items WHERE status='aaben'").fetchone()[0] == 2


def test_second_update_failure_rolls_back_first(proofs):
    db, *_ = proofs
    plan = service.reconcile()
    with db.connect() as c:
        c.execute("""CREATE TRIGGER stop_update BEFORE UPDATE ON inbox_items
                   WHEN OLD.kildetype='vaekning' BEGIN SELECT RAISE(ABORT,'test'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        service.reconcile(expected=plan["plan"])
    assert service.reconcile() == plan
