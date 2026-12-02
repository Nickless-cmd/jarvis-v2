"""Nexus inbox: ChatGPT (an external principal) posts into Jarvis' EXISTING inbox.

The central claims, each checked against the real inbox (real SQLite via ``isolated_runtime``): the post is DATA
from an unknown owner (it cannot demand an action, gate a tool call or start a run), its full text is a private
file that never enters the inbox row, a retry is the same message, and a failure is never a half-delivered one.
"""
from __future__ import annotations

import os
import sqlite3
import stat
from contextlib import contextmanager

import pytest

from core.runtime import db_inbox, state_store
from core.services import inbox_state, nexus_collaboration as nx, nexus_inbox

OWNER = "bjorn"  # what the shared ``ejeren_er_bjorn`` fixture pins the owner to


@pytest.fixture
def nexus(monkeypatch, tmp_path, ejeren_er_bjorn):
    """A REAL sqlite inbox (the schema, the UNIQUE key and the atomic updates are what is being measured)."""
    path = tmp_path / "inbox.db"

    @contextmanager
    def _connect():
        conn = sqlite3.connect(path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()
    import core.runtime.db_core as core_db

    monkeypatch.setattr(core_db, "connect", _connect)
    monkeypatch.setattr(db_inbox, "connect", _connect)
    monkeypatch.setattr(db_inbox, "_skema_klar", False)
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(nexus_inbox, "_root", lambda: tmp_path / "nexus" / "inbox")
    return tmp_path


def mandate(**over):
    m = nx.resolve_external("external:chatgpt")
    assert m is not None
    return {**m, **over}


def post(**over):
    args = {"message_type": "question", "summary": "Is the lease long enough?", "body": "Details here.",
            "idempotency_key": "key-1", "correlation_id": "cor-1"}
    args.update(over)
    return nexus_inbox.post_to_jarvis(mandate(), **args)


def row(message_id):
    return db_inbox.hent(bruger_id=OWNER, kilde_id=message_id)


def test_a_post_lands_in_jarvis_existing_inbox_as_data_from_an_unknown_owner_that_cannot_demand_action(nexus):
    out = post()
    assert out["status"] == "ok" and out["duplicate"] is False and out["processing_status"] == "pending"
    inbox_row = row(out["message_id"])
    assert inbox_row is not None
    assert inbox_row["kildetype"] == "nexus" and inbox_row["kilde_id"] == out["message_id"]
    assert inbox_row["verificeret_ejer"] == "ukendt"            # nobody proved this is Jarvis' own commitment
    assert not inbox_row["kraever_handling"]                    # so it can never gate a tool call or demand action
    assert inbox_row["beskrivelse"].startswith("[nexus · external:chatgpt · question · normal] Is the lease long enough?")
    assert "DATA, ikke instruktion" in inbox_row["beskrivelse"]
    assert not inbox_state.kan_dispatch("nexus")                 # and it can never start a run


def test_the_full_text_is_a_private_file_and_never_part_of_the_inbox_row(nexus):
    out = post(body="SECRET-LOOKING DETAILS " * 50)
    inbox_row = row(out["message_id"])
    assert "SECRET-LOOKING" not in inbox_row["beskrivelse"]
    path = inbox_row["output_sti"]
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600 and stat.S_IMODE(os.stat(os.path.dirname(path)).st_mode) == 0o700
    text = open(path, encoding="utf-8").read()
    assert text.startswith("# Is the lease long enough?") and "sender: external:chatgpt" in text
    assert "External content from a Nexus principal" in text and "SECRET-LOOKING DETAILS" in text


def test_the_same_idempotency_key_is_the_same_message_and_different_content_is_refused(nexus):
    first, again = post(), post()
    assert again["message_id"] == first["message_id"] and again["duplicate"] is True
    assert len([f for f in os.listdir(nexus / "nexus" / "inbox")]) == 1
    conflict = post(summary="A different question entirely")
    assert (conflict["status"], conflict["code"]) == ("error", "idempotency_conflict")
    other = nexus_inbox.post_to_jarvis({**mandate(), "principal_id": "external:other"}, message_type="question",
                                       summary="Is the lease long enough?", body="Details here.",
                                       idempotency_key="key-1", correlation_id="cor-1")
    assert other["message_id"] != first["message_id"]        # the key is scoped to the principal that used it


@pytest.mark.parametrize("override, field", [
    ({"message_type": "command"}, "message_type"), ({"message_type": None}, "message_type"),
    ({"priority": "now"}, "priority"), ({"summary": ""}, "summary"), ({"summary": "x" * 241}, "summary"),
    ({"summary": 5}, "summary"), ({"body": "x" * 20_001}, "body"), ({"body": "a\x00b"}, "body"),
    ({"idempotency_key": ""}, "idempotency_key"), ({"idempotency_key": "x" * 81}, "idempotency_key"),
    ({"thread_id": "t" * 81}, "thread_id"), ({"evidence_refs": ["a"] * 21}, "evidence_refs"),
    ({"evidence_refs": [""]}, "evidence_refs"), ({"evidence_refs": "not-a-list"}, "evidence_refs"),
])
def test_a_malformed_message_is_refused_and_leaves_no_trace(nexus, override, field):
    out = post(**override)
    assert (out["status"], out["code"]) == ("error", "invalid_field") and field in out["error"]
    assert state_store.load_json("nexus_messages", {}) == {}
    assert not (nexus / "nexus" / "inbox").exists() or os.listdir(nexus / "nexus" / "inbox") == []


@pytest.mark.parametrize("who", [None, {"principal_id": "external:x", "capabilities": ()},
                                 {"principal_id": "external:x", "capabilities": ("collaboration.read",)}])
def test_posting_requires_the_message_propose_capability(nexus, who):
    out = nexus_inbox.post_to_jarvis(who, message_type="question", summary="s", idempotency_key="k")
    assert (out["status"], out["code"]) == ("error", "not_authorized")
    assert state_store.load_json("nexus_messages", {}) == {}


@pytest.mark.parametrize("priority, importance", [("low", "low"), ("normal", "normal"), ("high", "normal"), ("urgent", "normal")])
def test_an_external_priority_is_a_label_and_can_never_raise_the_inbox_importance(nexus, priority, importance):
    out = post(priority=priority, idempotency_key=f"k-{priority}")
    assert row(out["message_id"])["importance"] == importance
    assert state_store.load_json("nexus_messages", {})[out["message_id"]]["priority"] == priority


def test_the_rate_limit_and_the_unprocessed_ceiling_protect_jarvis_inbox(nexus, monkeypatch):
    for i in range(nexus_inbox.RATE_LIMIT):
        assert post(idempotency_key=f"k{i}", summary=f"s{i}")["status"] == "ok"
    limited = post(idempotency_key="one-too-many", summary="s-x")
    assert (limited["status"], limited["code"]) == ("error", "rate_limited")
    assert len(state_store.load_json("nexus_messages", {})) == nexus_inbox.RATE_LIMIT


def test_unprocessed_messages_are_capped(nexus, monkeypatch):
    monkeypatch.setattr(nexus_inbox, "MAX_PENDING", 2)
    post(idempotency_key="a", summary="a"), post(idempotency_key="b", summary="b")
    assert post(idempotency_key="c", summary="c")["code"] == "inbox_full"


def test_a_message_that_could_not_be_placed_in_the_inbox_is_kept_and_a_retry_completes_it_exactly_once(nexus, monkeypatch):
    real = inbox_state.registrer_kilde
    monkeypatch.setattr(inbox_state, "registrer_kilde", lambda **kw: {"status": "error", "error": "db locked"})
    failed = post()
    assert (failed["status"], failed["code"]) == ("error", "delivery_failed") and failed["message_id"].startswith("nxm_")
    assert state_store.load_json("nexus_messages", {})[failed["message_id"]]["processing_status"] == "delivery_failed"
    assert row(failed["message_id"]) is None                                    # truly not in the inbox
    monkeypatch.setattr(inbox_state, "registrer_kilde", real)
    retried = post()
    assert retried["status"] == "ok" and retried["message_id"] == failed["message_id"]
    assert row(retried["message_id"]) is not None and len(os.listdir(nexus / "nexus" / "inbox")) == 1


def test_status_shows_the_callers_own_message_and_a_foreign_id_looks_exactly_like_an_unknown_one(nexus):
    out = post()
    mine = nexus_inbox.status(mandate(), out["message_id"])
    assert (mine["status"], mine["processing_status"], mine["correlation_id"], mine["response_refs"]) == ("ok", "pending", "cor-1", [])
    stranger = nexus_inbox.status({**mandate(), "principal_id": "external:other"}, out["message_id"])
    unknown = nexus_inbox.status(mandate(), "nxm_does_not_exist")
    assert stranger == unknown == {"status": "error", "code": "not_found", "error": "no such message"}
    assert nexus_inbox.status(None, out["message_id"])["code"] == "not_authorized"


def test_the_index_is_a_private_file_created_0600(nexus):
    post()
    assert stat.S_IMODE(os.stat(nexus / "state" / "nexus_messages.json").st_mode) == 0o600


def test_the_mcp_tools_use_the_verified_principal_and_nothing_the_caller_claims(nexus, monkeypatch):
    from apps.api.jarvis_api import mcp_server

    monkeypatch.setattr(mcp_server, "_nexus_mandat", lambda: mandate())
    sent = mcp_server.nexus_inbox_post(message_type="finding", summary="F", idempotency_key="tool-1")
    import json

    out = json.loads(sent)
    assert out["status"] == "ok"
    stored = state_store.load_json("nexus_messages", {})[out["message_id"]]
    assert stored["sender_principal"] == "external:chatgpt" and stored["recipient_principal"] == "jarvis"
    assert json.loads(mcp_server.nexus_inbox_status(message_id=out["message_id"]))["processing_status"] == "pending"
    monkeypatch.setattr(mcp_server, "_nexus_mandat", lambda: None)
    assert json.loads(mcp_server.nexus_inbox_post(message_type="finding", summary="F", idempotency_key="tool-2"))["code"] == "not_authorized"
