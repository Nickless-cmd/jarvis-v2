"""Lukning B2: målrettede acceptmålinger for scenarie 13, 27 og 38.

(09 er målt separat; se docs/audits/data/2026-12-18-intelligent-ui-lukning-b2.)
Ingen produktionskode ændres; ingen live-DB.
"""
from __future__ import annotations

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.services import jarvis_ui_binding as jub


# ---------------------------------------------------------------- scenarie 13
def _ref(tool: str, sti: str = "x") -> str:
    return json.dumps({"type": "text", "text": "{ref:%s.%s}" % (tool, sti)})


@pytest.fixture()
def uden_restriktion(monkeypatch):
    """Ref-vejen når kun id-opslag når den klassificerede-felt-port er åben."""
    from core.services import agentic_checkpoints
    monkeypatch.setattr(agentic_checkpoints, "_unclassified_checkpoint_restricted", lambda: False)


def test_13_samme_run_forkert_og_ukendt_tool_id_afvises_inline(uden_restriktion):
    resultater = {"tool_a": {"x": "A-vaerdi"}, "tool_b": {"x": "B-vaerdi"}}
    bundet, fejl = jub._bind_refs(_ref("tool_a"), tool_results=resultater, run_id="r1")
    assert fejl == [] and json.loads(bundet)["text"] == "A-vaerdi"
    bundet, fejl = jub._bind_refs(_ref("tool_b"), tool_results=resultater, run_id="r1")
    assert fejl == [] and json.loads(bundet)["text"] == "B-vaerdi"
    # ukendt id, mens to andre findes i samme run
    bundet, fejl = jub._bind_refs(_ref("tool_c"), tool_results=resultater, run_id="r1")
    assert fejl and "findes ikke i samme tur" in fejl[0]
    assert "A-vaerdi" not in bundet and "B-vaerdi" not in bundet
    # forkert id: tool_a's sti findes ikke paa tool_b -> ingen krydslaesning
    kun_a = {"tool_a": {"kun_a": "hemmelig-A"}, "tool_b": {"x": "B"}}
    bundet, fejl = jub._bind_refs(_ref("tool_b", "kun_a"), tool_results=kun_a, run_id="r1")
    assert fejl and "stien findes ikke" in fejl[0]
    assert "hemmelig-A" not in bundet


def test_13_store_vejen_samme_run_forkert_id_og_andet_runs_id(uden_restriktion):
    from core.services import tool_result_binding_store as store
    store._resultater.clear()
    store.registrer("run-A", "tool_1", {"x": "A1"})
    store.registrer("run-A", "tool_2", {"x": "A2"})
    store.registrer("run-B", "tool_9", {"x": "B9-hemmelig"})
    # korrekt: begge i samme run
    for tool, forventet in (("tool_1", "A1"), ("tool_2", "A2")):
        bundet, fejl = jub._bind_refs(_ref(tool), tool_results=None, run_id="run-A")
        assert fejl == [] and json.loads(bundet)["text"] == forventet
    # ukendt id i samme run
    bundet, fejl = jub._bind_refs(_ref("tool_3"), tool_results=None, run_id="run-A")
    assert fejl and "findes ikke i samme tur" in fejl[0]
    # andet runs tool_id (findes i run-B) afvises fra run-A
    bundet, fejl = jub._bind_refs(_ref("tool_9"), tool_results=None, run_id="run-A")
    assert fejl and "findes ikke i samme tur" in fejl[0]
    assert "B9-hemmelig" not in bundet
    # genbrugt id i et andet run laeser ikke det foerstes vaerdi
    store.registrer("run-B", "tool_1", {"x": "B1"})
    bundet, fejl = jub._bind_refs(_ref("tool_1"), tool_results=None, run_id="run-B")
    assert fejl == [] and json.loads(bundet)["text"] == "B1"
    # tom run_id laeser intet
    bundet, fejl = jub._bind_refs(_ref("tool_1"), tool_results=None, run_id="")
    assert fejl
    store._resultater.clear()


def test_13_med_restriktion_taendt_afvises_alle_ref_inkl_korrekt_id(monkeypatch):
    from core.services import agentic_checkpoints
    monkeypatch.setattr(agentic_checkpoints, "_unclassified_checkpoint_restricted", lambda: True)
    bundet, fejl = jub._bind_refs(_ref("tool_a"), tool_results={"tool_a": {"x": "A"}}, run_id="r1")
    assert fejl and "ikke klassificeret" in fejl[0]
    assert "A" != json.loads(bundet)["text"]


# ---------------------------------------------------------------- scenarie 27
def _durable_setup(monkeypatch, navn):
    from core.identity import user_db, users, workspace_context
    from core.runtime.jarvisx_auth import issue_token
    from core.services.canonical_token_authority import active_generation
    from core.services.chat_sessions import create_chat_session
    from core.services.flade_ack_connections import AckConnections
    from core.services.flade_render_ack_state import RunScope

    monkeypatch.setenv("JARVISX_AUTH_SECRET", "synthetic-only-test-signing-secret")
    user = user_db.create_user(email=f"{navn}@example.test", name="render", password="synthetic-password")
    uid, workspace = user["user_id"], user["workspace"]
    users.add_user(discord_id=uid, name="render", workspace=workspace)
    ctx = workspace_context.set_context(workspace_name=workspace, user_id=uid, role="member")
    try:
        sid = create_chat_session(title="render")["id"]
    finally:
        workspace_context.reset_context(ctx)
    signed = issue_token(user_id=uid, role="member", canonical_generation=active_generation(uid))
    scope = RunScope(uid, workspace, sid, "run")
    broker = AckConnections()
    return scope, broker, broker.open(scope), "Bearer " + signed["token"]


def _observation(connection, surface, revision):
    from core.runtime import db_core
    with db_core.connect() as conn:
        row = conn.execute(
            "SELECT observation FROM flade_late_tickets WHERE connection_id=? AND surface_id=? AND revision=?",
            (connection, surface, revision)).fetchone()
    return row[0] if row else None


def test_27_sen_ack_paa_rev1_efter_rev2_kan_ikke_aendre_nyere_revision(isolated_runtime, monkeypatch):
    from core.services.flade_ack_authority import record_scoped
    from core.services.flade_late_tickets import capture_generation, initialize, issue
    from core.services.flade_render_ack_state import Ticket

    scope, broker, connection, auth = _durable_setup(monkeypatch, "late27")
    initialize()
    ticket1 = broker.offer(connection, "surf", 1)
    assert issue(scope, connection, ticket1, "a" * 64, expected_generation=capture_generation(scope))

    # Fremryk fladen til revision 2 i run-state (in-memory sandhed for aktuel revision)
    state = broker._connections[connection][1]
    assert state.revise("surf") == 2
    ticket2 = state.offer("surf", connection, deadline_seconds=2)
    assert ticket2.revision == 2

    # Rev 2 kan ikke faa en durable billet (issue afviser revision != 1) -> ack paa rev 2 afvises
    assert issue(scope, connection, ticket2, "b" * 64, expected_generation=capture_generation(scope)) is False
    assert record_scoped(auth, scope, connection, ticket2, "rendered", broker) == "rejected"

    # Sen ack paa rev 1 efter rev 2: afvist, og rev 2's status roeres ikke
    assert record_scoped(auth, scope, connection, ticket1, "rendered", broker) == "rejected"
    assert record_scoped(auth, scope, connection, ticket1, "render_failed", broker) == "rejected"
    assert state.status(scope, connection, ticket2) == "server_accepted"
    # Rev 1-raekken i durable store er ikke blevet markeret af den afviste ack
    assert _observation(connection, "surf", 1) == "unknown"
    assert _observation(connection, "surf", 2) is None
    # En forfalsket rev-2-billet med rev 1's nonce kan heller ikke bruges
    forfalsket = Ticket("surf", 2, ticket1.nonce)
    assert record_scoped(auth, scope, connection, forfalsket, "rendered", broker) == "rejected"
    assert _observation(connection, "surf", 1) == "unknown"


def test_27_durable_opslag_med_forkert_revision_giver_ingen_evidens(isolated_runtime, monkeypatch):
    import sqlite3
    import time
    from core.runtime import db_core
    from core.services.flade_late_tickets import capture_generation, initialize, issue, finish, lookup_evidence_locked
    from core.services.flade_render_ack_state import Ticket

    scope, broker, connection, _ = _durable_setup(monkeypatch, "late27b")
    initialize()
    ticket1 = broker.offer(connection, "surf", 1)
    assert issue(scope, connection, ticket1, "a" * 64, expected_generation=capture_generation(scope))
    assert finish(scope, connection, terminal=True)
    with sqlite3.connect(str(db_core.DB_PATH)) as conn:
        assert lookup_evidence_locked(conn, scope, connection, ticket1, now=time.time()) is not None
        for rev in (2, 3):
            assert lookup_evidence_locked(conn, scope, connection, Ticket("surf", rev, ticket1.nonce),
                                          now=time.time()) is None


# ---------------------------------------------------------------- scenarie 38
@pytest.fixture()
def ws_klient(tmp_path, monkeypatch):
    import apps.api.jarvis_api.routes.flade_revision_rute as rute
    import core.identity.workspace_context as wc
    from core.runtime import state_store
    monkeypatch.setattr(state_store, "_path", lambda name: tmp_path / f"{name}.json")
    app = FastAPI()
    app.include_router(rute.router)
    ctx = {"owner": "bjorn", "ws": "bjorn"}
    monkeypatch.setattr(rute, "_owner_id", lambda: ctx["owner"])
    monkeypatch.setattr(wc, "current_workspace_name", lambda: ctx["ws"])
    return TestClient(app), ctx


_ID = {"typ": "control", "binds": "", "session_id": "s1", "besked_id": "m1"}


def test_38_get_hent_og_liste_med_fremmed_workspace_afvises_uden_laek(ws_klient):
    klient, ctx = ws_klient
    gemt = klient.post("/flade/revision", json={
        "typ": "control", "state": {"antal": 7, "hemmelig": "BJORN-SENTINEL"},
        "session_id": "s1", "besked_id": "m1", "workspace": "bjorn"})
    assert gemt.status_code == 200
    # egen kontekst kan hente/liste
    assert klient.get("/flade/revision", params={**_ID, "workspace": "bjorn"}).status_code == 200
    assert klient.get("/flade/revisioner", params={**_ID, "workspace": "bjorn"}).status_code == 200

    # Kontekst skifter til en anden bruger/workspace og peger paa bjorns workspace
    ctx["owner"], ctx["ws"] = "mikkel", "mikkel"
    for rute_ in ("/flade/revision", "/flade/revisioner"):
        svar = klient.get(rute_, params={**_ID, "workspace": "bjorn"})
        assert svar.status_code == 403, (rute_, svar.status_code, svar.text)
        assert "BJORN-SENTINEL" not in svar.text
    # specifik revision i fremmed workspace
    svar = klient.get("/flade/revision", params={**_ID, "workspace": "bjorn", "revision": 1})
    assert svar.status_code == 403 and "BJORN-SENTINEL" not in svar.text
    # eget workspace giver ingen af bjorns data (samme flade-identitet)
    eget = klient.get("/flade/revision", params={**_ID, "workspace": "mikkel"})
    assert eget.status_code == 200 and eget.json() is None
    liste = klient.get("/flade/revisioner", params={**_ID, "workspace": "mikkel"})
    assert liste.status_code == 200 and liste.json()["revisioner"] == []
    assert "BJORN-SENTINEL" not in eget.text + liste.text
    # skrivning i fremmed workspace afvises ogsaa
    skriv = klient.post("/flade/revision", json={
        "typ": "control", "state": {"antal": 1}, "session_id": "s1", "besked_id": "m1",
        "workspace": "bjorn"})
    assert skriv.status_code == 403


# ---------------------------------------------------------------- scenarie 09 (delmaaling)
def test_09_ikke_ref_vejen_projektion_skjuler_indlejret_hemmelighed(monkeypatch):
    """Stream (resultat/argumenter/trace) med pilot-flag TIL. Historik/export ikke dækket her."""
    from core.services import tool_client_projection as p
    from core.services import agentic_checkpoints
    monkeypatch.setattr(agentic_checkpoints, "_unclassified_checkpoint_restricted", lambda: True)
    rå = json.dumps({"nested": {"internal": "NESTED-SENTINEL"}})
    assert "NESTED-SENTINEL" not in p.project_tool_result(rå, "ok")
    assert "NESTED-SENTINEL" not in json.dumps(p.project_tool_arguments({"a": {"secret": "NESTED-SENTINEL"}}))  # pragma: allowlist secret
    assert "NESTED-SENTINEL" not in json.dumps(p.project_visible_trace({"x": {"y": "NESTED-SENTINEL"}}))
