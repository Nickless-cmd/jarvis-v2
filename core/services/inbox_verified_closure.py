"""Reconcile owner's historical projections against terminal source evidence.

A direct Nexus answer closes only its message. A completed side task can
supersede its own unstarted wake. No delivery, age or generic ACK suffices.
Nothing here authorizes a model run, changes a source or toggles a pilot.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from contextlib import ExitStack, closing, contextmanager
from datetime import datetime, UTC
import fcntl
import hashlib
import os
import json
from pathlib import Path
import re
import sqlite3

from core.runtime import db_inbox_admission as admission, state_store
from core.services import inbox_binding, inbox_state, nexus_attention, nexus_inbox, nexus_sender_proof
from core.services.routine_migration import canonical_identity_aliases

_STORES = ("nexus_messages", "nexus_response_gate", "side_tasks")
_OPEN = """status='aaben' AND binding_version=0 AND admission_state='unassigned'
    AND binding_json='{}' AND claim_token='' AND claim_epoch=0 AND admitted_run_id=''
    AND source_accepted_ack=0 AND source_terminal_ack=0 AND source_callback_error=''
    AND session_id='' AND permission_session='' AND sidste_vaekning_tur=''
    AND leveret_til_run_id='' AND oprettende_run_id='' AND afgjort_at=''
    AND kraever_handling=0 AND bloker=0
    AND (kildetype='nexus' OR (kildetype='vaekning' AND origin IN
        ('side-task-inspect','side-task-local_write')))"""


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("ambiguous source identity")
        result[key] = value
    return result


@contextmanager
def _snapshot():
    # The source writers atomically replace files under these locks. Parse
    # outside the locks, then fence all three revisions together before use.
    paths = [state_store._path(name) for name in _STORES]
    with ExitStack() as stack:
        handles = [stack.enter_context(path.open("rb")) for path in paths]
        messages, gates, tasks = [json.load(f, object_pairs_hook=_unique) for f in handles]
        if not isinstance(messages, dict) or not isinstance(gates, dict) or not isinstance(tasks, list):
            raise ValueError("invalid source snapshot")
        index = _unique((t["side_task_id"], t) for t in tasks)
        for path in paths:
            lock = stack.enter_context(path.with_suffix(".lock").open("rb"))
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        for path, handle in zip(paths, handles):
            if path.is_symlink() or not os.path.samestat(path.stat(), os.fstat(handle.fileno())):
                raise RuntimeError("source changed, retry")
        yield messages, gates, index


def _stamp(value):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("unscoped time")
    return dt.timestamp()


def _message_file(record):
    mid = record["message_id"]
    if not re.fullmatch(r"nxm_[a-z0-9]+", mid):
        return False
    path = nexus_inbox._root() / (mid + ".md")
    return (record.get("body_path") == str(path) and not path.is_symlink()
            and path.is_file() and path.stat().st_size == record.get("body_bytes")
            and record.get("body_bytes", 0) > 0
            and nexus_sender_proof.verify_record(record)["state"] == "verified")


def _direct(row, messages, gates, events):
    mid = row["kilde_id"]
    msg = messages.get(mid)
    if not msg or mid in gates or row["task_id"] or row["origin"]:
        return None
    sender = msg.get("sender_principal", "")
    if (msg.get("message_id") != mid or not sender.startswith("external:")
            or msg.get("recipient_principal") != "jarvis"
            or msg.get("recipient_principals") not in (None, [], ["jarvis"])
            or msg.get("message_type") not in {"followup", "question", "review", "evidence", "answer"}
            or msg.get("processing_status") != "processed" or msg.get("delivery_status") != "stored"
            or msg.get("read_status") != "read" or not msg.get("read_by", {}).get("jarvis")
            or msg.get("model_activation_status") != "observed_reply"
            or not msg.get("thread_id") or not msg.get("processed_at")
            or row["output_sti"] != msg.get("body_path") or row["output_bytes"] != msg.get("body_bytes")
            or row["beskrivelse"] != nexus_attention.beskrivelse_for(msg)
            or abs(_stamp(row["created_at"]) - msg["created_at"]) > 5):
        return None
    evidence = msg.get("processed_evidence", "")
    ref = evidence.removeprefix("besvaret af jarvis med ")
    refs = msg.get("response_refs")
    if (ref == evidence or not isinstance(refs, list) or ref not in refs
            or not _message_file(msg)):
        return None
    for rid in refs:
        reply = messages.get(rid)
        if (not reply or reply.get("message_id") != rid or reply.get("reply_to") != mid
                or reply.get("sender_principal") != "jarvis" or reply.get("recipient_principal") != sender
                or reply.get("recipient_principals") not in (None, [], [sender])
                or reply.get("thread_id") != msg["thread_id"] or rid in gates
                or reply.get("delivery_status") not in {"stored", "notification_queued", "notification_delivered"}
                or reply.get("message_type") != "answer" or not _message_file(reply)
                or reply["created_at"] < msg["created_at"]):
            return None
        if any(m.get(k) for m in (msg, reply) for k in (
            "room_id", "task_id", "run_id", "assignment_id", "automatic", "auto_reply", "archived_reason")):
            return None
    processed = _stamp(msg["processed_at"])
    if processed + 1 < messages[ref]["created_at"]:
        return None
    for event_id, ts, payload in events.get(mid, ()):
        if (payload.get("principal_id") == "jarvis" and payload.get("evidence") == evidence
                and payload.get("response_ref") == ref and abs(_stamp(ts) - processed) < 60):
            return {"message": mid, "answer": ref, "event": event_id, "processed": msg["processed_at"]}
    return None


def _completed_task(row, tasks, owner, aliases):
    from core.services import side_task_lifecycle, side_task_resolution, side_tasks

    tid = row["task_id"]
    task = tasks.get(tid)
    if (not tid or not task or task["side_task_id"] != tid or task.get("status") != "completed"
            or not str(task.get("bevis") or "").strip() or not task.get("resolved_at")
            or row["bruger_id"] != owner or task.get("owner_user_id") not in aliases
            or row["origin"] != "side-task-" + str(task.get("autonomy_mode") or "inspect")
            or not task.get("origin_session_id") or row["admission_reason"] != "unbound"):
        return None
    history = task.get("transition_history") or []
    if (not history or history[-1].get("to") != "completed"
            or history[-1].get("at") != task["resolved_at"]
            or not isinstance(task["bevis"], str)
            or side_task_resolution.validate_resolve_args(
                "completed", bevis=task["bevis"], min_bevis=side_tasks._MIN_BEVIS)[1]
            or side_task_lifecycle.validate_transition(
                history[-1].get("from"), "completed", bevis=task["bevis"])
            or not _stamp(task["created_at"]) <= _stamp(row["created_at"]) <= _stamp(task["resolved_at"])):
        return None
    attempt = "attempt:" + str(int(task.get("autonomy_attempts") or 0) + 1)
    if (row["kilde_id"] != admission.occurrence_key(owner, "side_task", tid, attempt)
            or not inbox_binding._session_scope(owner, task["origin_session_id"])):
        return None
    return {"task": tid, "occurrence": attempt, "completed": task["resolved_at"],
            "evidence": hashlib.sha256(task["bevis"].encode()).hexdigest()}


def owner_scope():
    user = inbox_state.normaliser_indbakke_bruger(inbox_state._ejer_id())
    owner = inbox_binding.canonical_owner(user)
    if not user or not owner:
        raise ValueError("unknown owner")
    aliases = {owner, *canonical_identity_aliases(owner)}
    if user not in aliases or any(inbox_binding.canonical_owner(uid) != owner for uid in aliases):
        raise ValueError("owner mismatch")
    return user, owner, aliases


def _plan(conn, sources, *, ids=None):
    messages, gates, tasks = sources
    user, owner, aliases = owner_scope()
    events = defaultdict(list)
    for eid, timestamp, raw in conn.execute(
        "SELECT id, created_at, payload_json FROM events WHERE kind='nexus.message_processed'"):
        obj = json.loads(raw, object_pairs_hook=_unique)
        events[obj["message_id"]].append((eid, timestamp, obj))
    ambiguous = {r[0] for r in conn.execute(
        "SELECT kilde_id FROM inbox_items GROUP BY kilde_id HAVING COUNT(*) > 1")}
    plan = {}
    clause = "" if ids is None else " AND id IN (" + ",".join("?" for _ in ids) + ")"
    for row in conn.execute(f"SELECT * FROM inbox_items WHERE {_OPEN}{clause} ORDER BY id", ids or ()):
        if row["kilde_id"] in ambiguous or row["bruger_id"] not in aliases:
            continue
        if row["kildetype"] == "nexus":
            if row["bruger_id"] != user:
                continue
            receipt = _direct(row, messages, gates, events)
        else:
            receipt = _completed_task(row, tasks, owner, aliases)
        if receipt:
            receipt["revision"] = hashlib.sha256(admission._json(dict(row)).encode()).hexdigest()
            receipt["row"] = row["id"]
            receipt["v"] = 1
            plan[row["id"]] = (row["kildetype"], row["bruger_id"], row["kilde_id"], receipt)
    return plan


def reconcile(*, expected: str = ""):
    """Preview by default. Apply only an identical, freshly checked receipt set."""
    from core.runtime import db_core

    with closing(sqlite3.connect(Path(db_core.DB_PATH).resolve().as_uri() + "?mode=ro", uri=True)) as reader:
        reader.row_factory = sqlite3.Row
        with _snapshot() as sources:
            reader.execute("BEGIN")
            plan = _plan(reader, sources)
    digest = hashlib.sha256(admission._json(plan).encode()).hexdigest()
    result = {"verified": dict(Counter(v[0] for v in plan.values())), "plan": digest, "closed": 0}
    if not expected:
        return result
    if expected != digest or not plan:
        raise ValueError("empty or changed plan")
    with _snapshot() as sources, admission._authority_connection() as conn:
        conn.execute("PRAGMA busy_timeout=250")
        conn.execute("BEGIN IMMEDIATE")
        if _plan(conn, sources) != plan:
            raise ValueError("source proof changed")
        now = datetime.now(UTC).isoformat()
        for row_id, (kind, uid, kid, receipt) in plan.items():
            n = conn.execute(f"""UPDATE inbox_items SET status='afsluttet_af_kilde',
                afgjort_at=?,afgjort_grund=? WHERE id=? AND kildetype=? AND bruger_id=?
                AND kilde_id=? AND {_OPEN}""", (now, admission._json(receipt), row_id, kind, uid, kid))
            if n.rowcount != 1:
                raise RuntimeError("inbox occurrence changed")
        result["closed"] = len(plan)
    return result
