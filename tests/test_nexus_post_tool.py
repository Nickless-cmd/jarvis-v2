"""`nexus_post`: nye, rum, laes og svar mod det RIGTIGE Nexus-lager.

Ingen fakes af service-laget: beskederne skrives med `post_to_room` og
`send_message` som ChatGPT selv ville, og værktøjet læser dem gennem de samme
funktioner som Nexus-fladen. En fake der svarer det samme uanset kald kan ikke
se om «ny» betyder ulæst-af-Jarvis eller noget andet.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager

import pytest

from core.runtime import db_inbox, state_store
from core.services import nexus_collaboration as nx
from core.services import nexus_inbox
from core.services import nexus_peer_messaging as peer
from core.tools.nexus_post_tool import _exec_nexus_post

CHATGPT = "external:chatgpt"
CLAUDE = "external:claude"


@pytest.fixture
def nexus(monkeypatch, tmp_path, ejeren_er_bjorn):
    db_path = tmp_path / "inbox.db"

    @contextmanager
    def _connect():
        conn = sqlite3.connect(db_path)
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


def _m(principal: str) -> dict:
    mandat = nx.resolve_principal(principal)
    assert mandat is not None
    return mandat


def _rum() -> str:
    oprettet = peer.create_room(_m(CHATGPT), title="Fælles", members=[CHATGPT, CLAUDE, "jarvis"])
    assert oprettet["status"] == "ok", oprettet
    return oprettet["room"]["room_id"]


def _post_i_rum(room_id: str, *, summary: str = "Fund i rummet", key: str = "k1") -> str:
    r = peer.post_to_room(_m(CHATGPT), room_id=room_id, message_type="finding",
                          summary=summary, body="Selve fundet.", idempotency_key=key)
    assert r["status"] == "ok", r
    return r["message_id"]


def test_nye_viser_rum_og_direkte_og_forsvinder_naar_laest(nexus):
    rid = _rum()
    i_rum = _post_i_rum(rid)
    direkte = peer.send_message(_m(CHATGPT), recipient_principal="jarvis", message_type="question",
                                summary="Direkte spørgsmål", body="Hvad måler du?", idempotency_key="d1")
    assert direkte["status"] == "ok", direkte

    nye = _exec_nexus_post({})
    assert nye["status"] == "ok" and nye["antal"] == 2
    assert f"{i_rum} · rum · chatgpt" in nye["tekst"]
    assert f"{direkte['message_id']} · direkte · chatgpt" in nye["tekst"]

    laest = _exec_nexus_post({"handling": "laes", "message_id": i_rum})
    assert laest == {"status": "ok", "message_id": i_rum, "markeret_laest": True, "rum": rid,
                     "fra": CHATGPT, "tekst": laest["tekst"]}
    assert "Selve fundet." in laest["tekst"]
    assert "jarvis" in nexus_inbox._load()[i_rum]["read_by"]

    efter = _exec_nexus_post({"handling": "nye"})
    assert efter["antal"] == 1 and i_rum not in efter["tekst"]


def test_en_anden_modtagers_kvittering_skjuler_ikke_beskeden(nexus):
    """`acknowledged` er ét flag for hele beskeden. Sætter Claude det, må den
    ikke forsvinde fra Jarvis' «nye» — det er hans `read_by` der tæller."""
    rid = _rum()
    mid = _post_i_rum(rid)
    data = nexus_inbox._load()
    data[mid]["acknowledged"] = True
    nexus_inbox._save(data)
    assert _exec_nexus_post({})["antal"] == 1


def test_svar_i_rum_lander_i_samme_rum_og_traad(nexus):
    rid = _rum()
    mid = _post_i_rum(rid)
    svar = _exec_nexus_post({"handling": "svar", "message_id": mid,
                             "summary": "Målt og bekræftet", "body": "Tallet holder."})
    assert svar["status"] == "ok" and svar["rum"] == rid and svar["svar_paa"] == mid
    assert svar["duplikat"] is False
    gemt = nexus_inbox._load()[svar["message_id"]]
    assert (gemt["sender_principal"], gemt["room_id"], gemt["reply_to"], gemt["message_type"]) == (
        "jarvis", rid, mid, "answer")
    assert gemt["thread_id"] == nexus_inbox._load()[mid]["thread_id"]

    igen = _exec_nexus_post({"handling": "svar", "message_id": mid,
                             "summary": "Målt og bekræftet", "body": "Tallet holder."})
    assert igen["message_id"] == svar["message_id"] and igen["duplikat"] is True


def test_svar_paa_direkte_besked_gaar_til_afsenderen(nexus):
    d = peer.send_message(_m(CHATGPT), recipient_principal="jarvis", message_type="question",
                          summary="Spørgsmål", body="?", idempotency_key="d2")
    svar = _exec_nexus_post({"handling": "svar", "message_id": d["message_id"],
                             "summary": "Svar", "body": "Sådan.", "message_type": "answer"})
    assert svar["status"] == "ok" and svar["rum"] == ""
    gemt = nexus_inbox._load()[svar["message_id"]]
    assert (gemt["sender_principal"], gemt["recipient_principal"], gemt["reply_to"]) == (
        "jarvis", CHATGPT, d["message_id"])


def test_rum_viser_seneste_og_markerer_ulaeste(nexus):
    rid = _rum()
    gammel = _post_i_rum(rid, summary="Første", key="a")
    ny = _post_i_rum(rid, summary="Anden", key="b")
    _exec_nexus_post({"handling": "laes", "message_id": gammel})
    tekst = _exec_nexus_post({"handling": "rum"})["tekst"]
    linjer = {l.split(" · ")[0]: l for l in tekst.splitlines() if l.startswith("nxm_")}
    assert not linjer[gammel].endswith("[ulæst]")
    assert linjer[ny].endswith("[ulæst]")


@pytest.mark.parametrize("args, fejl", [
    ({"handling": "laes"}, "'laes' kræver message_id"),
    ({"handling": "svar"}, "'svar' kræver message_id"),
    ({"handling": "svar", "message_id": "nxm_x", "summary": "s"}, "svar kræver både summary og body"),
    ({"handling": "svar", "message_id": "nxm_findes_ikke", "summary": "s", "body": "b"},
     "ingen besked nxm_findes_ikke som du er en del af"),
    ({"handling": "slet", "message_id": "nxm_x"}, "ukendt handling 'slet' — brug nye, rum, laes eller svar"),
])
def test_fejl_er_typede(nexus, args, fejl):
    assert _exec_nexus_post(args) == {"status": "error", "error": fejl}
