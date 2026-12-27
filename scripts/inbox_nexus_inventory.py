"""Read-only comparison of open Inbox rows, Nexus messages and response gates.

No message bodies, identities or keys are emitted. Never changes status or
authorizes closure. Classification is a diagnostic of missing proofs only.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import ExitStack, closing
import fcntl
import json
from pathlib import Path
import sqlite3


def _blocker(mid, messages, gates):
    if not isinstance(mid, str) or not mid.startswith("nxm_") or len(mid) <= 4:
        return "missing_message_id"
    msg = messages.get(mid)
    if not isinstance(msg, dict) or msg.get("message_id") != mid:
        return "message_mismatch"
    sender = msg.get("sender_principal")
    if not sender or msg.get("recipient_principal") != "jarvis":
        return "recipient_or_sender_unverified"
    if msg.get("recipient_principals") not in (None, [], ["jarvis"]):
        return "multiple_recipients"
    if mid in gates:
        gate = gates[mid]
        if (not isinstance(gate, dict) or gate.get("message_id") != mid
                or gate.get("principal") != sender or gate.get("thread_id") != msg.get("thread_id")):
            return "gate_mismatch"
        if gate.get("obligation_open") is not False or gate.get("communicatively_closed") is not True:
            return "gate_incomplete"
    elif msg.get("message_type") in {"finding", "proposal", "task_request"}:
        return "gate_missing"
    if msg.get("processing_status") != "processed" or not msg.get("processed_evidence"):
        return "treatment_unverified"
    if msg.get("read_status") != "read":
        return "read_unverified"
    refs = msg.get("response_refs")
    if not isinstance(refs, list) or not refs:
        return "reply_or_followup_unverified"
    for ref in refs:
        reply = messages.get(ref) if isinstance(ref, str) else None
        if (not isinstance(reply, dict) or reply.get("message_id") != ref
                or reply.get("reply_to") != mid or not msg.get("thread_id")
                or reply.get("thread_id") != msg["thread_id"]
                or reply.get("sender_principal") != "jarvis"
                or reply.get("recipient_principal") != sender):
            return "reply_link_unverified"
    # Historical rows have no verified user/home mapping. A matching message
    # link and a processed bit never establish ownership or final treatment.
    return "owner_home_and_terminal_receipt_required"


def summarize(ids, messages, gates):
    """Count every row, including duplicate IDs. No row is marked eligible."""
    if not isinstance(messages, dict) or not isinstance(gates, dict):
        raise ValueError("invalid source snapshot")
    counts = Counter(ids)
    reasons = Counter("duplicate_source" if counts[mid] > 1 else _blocker(mid, messages, gates)
                      for mid in ids)
    return {"open_nexus": len(ids), "review": sum(reasons.values()),
            "blockers": dict(reasons), "transition_authorized": False}


def inventory(state: Path):
    """Use existing writer locks, read-only and nonblocking. Refuse partial data."""
    with ExitStack() as stack:
        stores = ("nexus_messages", "nexus_response_gate")
        for name in stores:
            lock = stack.enter_context((state / f"{name}.lock").open("rb"))
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        db = stack.enter_context(closing(sqlite3.connect(
            (state / "jarvis.db").resolve().as_uri() + "?mode=ro", uri=True, timeout=0)))
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        ids = [row[0] for row in db.execute(
            "SELECT kilde_id FROM inbox_items WHERE status='aaben' AND kildetype='nexus' ORDER BY id")]
        raw = [(state / f"{name}.json").read_bytes() for name in stores]
    return summarize(ids, *map(json.loads, raw))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = inventory(args.state)
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(json.dumps({"unavailable": type(exc).__name__, "transition_authorized": False}))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
