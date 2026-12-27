"""The offline inventory is not a transition or a substitute for receipts."""
import fcntl
import json
import sqlite3

import pytest

from scripts.inbox_nexus_inventory import inventory, summarize


def records():
    return {
        "nxm_a": dict(message_id="nxm_a", thread_id="one", sender_principal="peer",
                      recipient_principal="jarvis", processing_status="processed",
                      processed_evidence="evidence", read_status="read", response_refs=["nxm_b"]),
        "nxm_b": dict(message_id="nxm_b", thread_id="one", reply_to="nxm_a",
                      sender_principal="jarvis", recipient_principal="peer"),
    }


def test_live_locks_are_never_created_or_waited_on(tmp_path):
    with pytest.raises(FileNotFoundError):
        inventory(tmp_path)
    assert not list(tmp_path.iterdir())
    for name in ("nexus_messages", "nexus_response_gate"):
        (tmp_path / f"{name}.lock").touch()
        (tmp_path / f"{name}.json").write_text(json.dumps(records() if name == "nexus_messages" else {}))
    db = sqlite3.connect(tmp_path / "jarvis.db")
    db.execute("CREATE TABLE inbox_items(id INTEGER, kilde_id TEXT, status TEXT, kildetype TEXT)")
    db.executemany("INSERT INTO inbox_items VALUES (?, ?, ?, ?)", [
        (1, "nxm_a", "aaben", "nexus"), (2, "nxm_b", "done", "nexus"), (3, "nxm_a", "aaben", "digest")])
    db.commit()
    db.close()
    original = {f.name: f.read_bytes() for f in tmp_path.iterdir()}
    with (tmp_path / "nexus_response_gate.lock").open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with pytest.raises(BlockingIOError):
            inventory(tmp_path)
    result = inventory(tmp_path)
    assert result["blockers"] == {"owner_home_and_terminal_receipt_required": 1}
    assert not result["transition_authorized"] and "nxm_a" not in str(result)
    assert original == {f.name: f.read_bytes() for f in tmp_path.iterdir()}


@pytest.mark.parametrize("field,value", [
    ("reply_to", "nxm_other"), ("thread_id", "two"), ("recipient_principal", "other"),
    ("message_id", "wrong"), ("sender_principal", "other")])
def test_unrelated_response_is_never_proof(field, value):
    data = records()
    data["nxm_b"][field] = value
    assert summarize(["nxm_a"], data, {})["blockers"] == {"reply_link_unverified": 1}


def test_incomplete_gate_and_duplicate_ids_remain_unresolved():
    data = records()
    gate = dict(message_id="nxm_a", principal="peer", thread_id="one",
                communicatively_closed=True, obligation_open=True)
    assert summarize(["nxm_a"], data, {"nxm_a": gate})["blockers"] == {"gate_incomplete": 1}
    result = summarize(["nxm_a", "nxm_a", "nxm_missing"], data, {})
    assert result["open_nexus"] == result["review"] == 3
    assert result["blockers"] == {"duplicate_source": 2, "message_mismatch": 1}
    assert not result["transition_authorized"]
    with pytest.raises(ValueError):
        summarize([], {}, [])
