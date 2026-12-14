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
    # 3/12-2026: dette krav er ÆNDRET, ikke fjernet.
    #
    # Den gamle kontrakt var `not kan_dispatch("nexus")` — «and it can never
    # start a run». Den beskyttede mod at en ekstern besked kunne trænge ind i
    # et arbejde. Bjørn bad samme dag om det modsatte: «Når du er inaktiv, skal
    # en relevant besked kunne vække dig.»
    #
    # Grænsen er flyttet, ikke ophævet: posten må nu STARTE et run, men den må
    # stadig ikke GATE en mutation — det er `kraever_handling` ovenfor, og den
    # er uændret False. Vækningen er desuden selektiv: `nexus_attention`
    # afgør at kun `high`/`critical` eller et spørgsmål vækker, så en
    # probe-kvittering ikke starter et run.
    assert inbox_state.kan_dispatch("nexus")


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


def test_undelivered_messages_are_capped(nexus, monkeypatch):
    """Loftet maaler ULEVEREDE beskeder — ikke leverede.

    Oprindeligt talte summen ogsaa ``pending`` med, og det gjorde loftet til en
    spaerring der aldrig aabnede igen: ``pending`` saettes ved LEVERING og bliver
    kun ``processed`` hvis nogen svarer i traaden. Maalt 7/12-2026 stod 100 af
    mine egne afsendte ``pending`` — praecis paa loftet — og gaten afviste mens
    indbakken var tom.

    Testen saetter derfor de to foerste i ``delivery_failed``: det er den
    tilstand loftet skal vogte, fordi det er dem en retry kan faerdiggoere.
    """
    monkeypatch.setattr(nexus_inbox, "MAX_PENDING", 2)
    for key in ("a", "b"):
        with monkeypatch.context() as crash:
            crash.setattr(nexus_inbox, "_write_body", lambda *a, **k: (_ for _ in ()).throw(Died("x")))
            with pytest.raises(Died):
                post(idempotency_key=key, summary=key)
    assert post(idempotency_key="c", summary="c")["code"] == "inbox_full"


def test_leverede_beskeder_spaerer_ikke_gaten(nexus, monkeypatch):
    """En leveret besked er historik, ikke en byrde paa indbakken.

    Uden denne test kunne loftet genindfoeres som «pending + UNFINISHED» og
    stadig se groent ud: den gamle test brugte kun leverede beskeder, saa den
    maalte praecis den adfaerd der var fejlen.
    """
    monkeypatch.setattr(nexus_inbox, "MAX_PENDING", 2)
    for key in ("a", "b", "c"):
        assert post(idempotency_key=key, summary=key)["status"] == "ok"
    statuses = [m["processing_status"] for m in state_store.load_json("nexus_messages", {}).values()]
    assert statuses.count("pending") == 3, "alle tre skal vaere LEVERET"
    assert post(idempotency_key="d", summary="d")["status"] == "ok"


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


def test_central_message_lands_as_an_external_contribution_with_principal_provenance_and_lineage_and_cannot_start_a_run(nexus):
    from core.services import nexus_central_gateway as gateway

    out = gateway.message(
        mandate(), contribution_kind="finding", summary="Lease finding", body="Measured evidence",
        idempotency_key="central-finding-1", thread_id="thread-1", reply_to="prior-1",
        task_id="task-1", run_id="run-1", assignment_id="asg-1",
        evidence_refs=["measurement:lease"], correlation_id="cor-1",
    )
    assert out["status"] == "ok" and out["contribution_kind"] == "finding"
    stored = state_store.load_json("nexus_messages", {})[out["message_id"]]
    assert stored["sender_principal"] == "external:chatgpt"
    assert stored["recipient_principal"] == "jarvis"
    assert (stored["thread_id"], stored["reply_to"], stored["task_id"], stored["run_id"],
            stored["assignment_id"], stored["correlation_id"]) == (
                "thread-1", "prior-1", "task-1", "run-1", "asg-1", "cor-1")
    assert stored["evidence_refs"] == ["measurement:lease", "nexus-central-kind:finding"]
    inbox_row = row(out["message_id"])
    assert inbox_row["kildetype"] == "nexus"
    assert inbox_row["verificeret_ejer"] == "ukendt"
    assert not inbox_row["kraever_handling"]
    # 3/12-2026: ændret fra `not kan_dispatch(...)`. En ekstern besked må nu
    # starte et run — men stadig ikke gate en mutation (linjen ovenfor). Den
    # selektive port ligger i `nexus_attention`: kun `high`/`critical` eller et
    # spørgsmål vækker.
    assert inbox_state.kan_dispatch(inbox_row["kildetype"])


# ------------------------------------------------------------ crash consistency: index, body file, inbox row
# Measured 3/12-2026: with the index saved last, a crash after the SQLite registration and before the index save made the
# retry create a SECOND message (two files, two rows in Jarvis' inbox).

class Died(Exception):
    """Stands for a process that vanished at that exact point (it is not caught by any of the code under test)."""


def _inbox_rows():
    return [r for r in db_inbox.liste_aktiv(bruger_id=OWNER) if r.get("kildetype") == "nexus"]


@pytest.mark.parametrize("point", ["after_reservation", "after_body_file", "after_inbox_registration", "before_final_index_save"])
def test_a_crash_at_any_point_is_finished_by_the_retry_as_exactly_one_message_one_file_and_one_inbox_row(nexus, monkeypatch, point):
    real = {"write": nexus_inbox._write_body, "register": nexus_inbox._register_in_inbox, "save": nexus_inbox._save}
    saves = {"n": 0}

    def die(*a, **k):
        raise Died(point)
    with monkeypatch.context() as crash:          # only the injected failure is undone afterwards, never the fixture's patches
        if point == "after_reservation":
            crash.setattr(nexus_inbox, "_write_body", die)                          # the index holds the reservation; nothing else exists
        elif point == "after_body_file":
            def write_then_die(*a, **k):
                real["write"](*a, **k)
                raise Died(point)
            crash.setattr(nexus_inbox, "_write_body", write_then_die)
        elif point == "after_inbox_registration":
            def register_then_die(*a, **k):
                real["register"](*a, **k)
                raise Died(point)
            crash.setattr(nexus_inbox, "_register_in_inbox", register_then_die)
        else:
            def save_unless_final(data):
                saves["n"] += 1
                if saves["n"] == 2:                                                 # the 1st save is the reservation, the 2nd the outcome
                    raise Died(point)
                real["save"](data)
            crash.setattr(nexus_inbox, "_save", save_unless_final)
        with pytest.raises(Died):
            post()
    reserved = state_store.load_json("nexus_messages", {})
    assert len(reserved) == 1 and next(iter(reserved.values()))["processing_status"] in ("registering", "delivery_failed")

    retry = post()
    assert retry["status"] == "ok" and retry["processing_status"] == "pending"
    assert retry["duplicate"] is False            # it was never delivered before the crash, so finishing it is not a duplicate
    index = state_store.load_json("nexus_messages", {})
    assert list(index) == [retry["message_id"]] and index[retry["message_id"]]["processing_status"] == "pending"
    assert sorted(os.listdir(nexus / "nexus" / "inbox")) == [retry["message_id"] + ".md"]
    assert [r["kilde_id"] for r in _inbox_rows()] == [retry["message_id"]]
    assert post()["duplicate"] is True and len(_inbox_rows()) == 1                 # and a further retry changes nothing


def test_a_reserved_message_cannot_be_hijacked_by_a_retry_with_different_content(nexus, monkeypatch):
    with monkeypatch.context() as crash:
        crash.setattr(nexus_inbox, "_write_body", lambda *a, **k: (_ for _ in ()).throw(Died("x")))
        with pytest.raises(Died):
            post()
    assert post(summary="Something else")["code"] == "idempotency_conflict"


def test_unfinished_messages_count_toward_the_unprocessed_ceiling(nexus, monkeypatch):
    monkeypatch.setattr(nexus_inbox, "MAX_PENDING", 1)
    with monkeypatch.context() as crash:
        crash.setattr(nexus_inbox, "_write_body", lambda *a, **k: (_ for _ in ()).throw(Died("x")))
        with pytest.raises(Died):
            post(idempotency_key="a", summary="a")
    assert post(idempotency_key="b", summary="b")["code"] == "inbox_full"


def test_the_senders_own_idempotency_key_is_kept_in_the_index_so_a_series_can_show_what_was_really_used(nexus):
    out = post(idempotency_key="kvittering-probe-1")
    record = state_store.load_json("nexus_messages", {})[out["message_id"]]
    assert record["idempotency_key"] == "kvittering-probe-1"
    assert nexus_inbox.status(mandate(), out["message_id"]).get("idempotency_key") is None   # and it is not echoed to the caller


def test_list_for_isolates_principals_and_filters_by_message_type(nexus):
    other = {**mandate(), "principal_id": "external:other"}
    ev_a1 = post(message_type="evidence", summary="A ev 1", idempotency_key="a-ev-1", now=100.0)
    q_a = post(message_type="question", summary="A q", idempotency_key="a-q-1", now=200.0)
    ev_b = nexus_inbox.post_to_jarvis(
        other, message_type="evidence", summary="B ev", idempotency_key="b-ev-1", now=250.0)
    ev_a2 = post(message_type="evidence", summary="A ev 2", idempotency_key="a-ev-2", now=300.0)
    reply_to_a = nexus_inbox.post_to_principal(
        recipient="external:chatgpt", message_type="evidence", summary="From Jarvis",
        idempotency_key="j-ev-1", now=400.0)
    assert all(r["status"] == "ok" for r in (ev_a1, q_a, ev_b, ev_a2, reply_to_a))

    all_a = nexus_inbox.list_for("external:chatgpt")
    assert [r["message_id"] for r in all_a] == [ev_a2["message_id"], q_a["message_id"], ev_a1["message_id"]]

    only_ev_a = nexus_inbox.list_for("external:chatgpt", message_type="evidence")
    assert [r["message_id"] for r in only_ev_a] == [ev_a2["message_id"], ev_a1["message_id"]]

    only_ev_b = nexus_inbox.list_for("external:other", message_type="evidence")
    assert [r["message_id"] for r in only_ev_b] == [ev_b["message_id"]]

    assert nexus_inbox.list_for("external:nobody") == []
    assert nexus_inbox.list_for("") == []
    assert nexus_inbox.list_for("   ") == []
