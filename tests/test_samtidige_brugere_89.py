"""Scenarie 89: to rigtigt samtidige, autentificerede brugere — nul krydsning (18/12-2026).

Rigtig HTTP (TestClient + bearer-tokens + produktionsmiddleware), rigtige
tråde med Barrier pr. runde. Lag: samtalestrøm/live-abonnement (adgang),
flade-revision (lagring), flade-feedback, handlingskvittering, ack-evidens og
registreret kort over SSE-projektionen.
"""
from __future__ import annotations

import asyncio
import json
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

RUNDER = 12


@pytest.fixture
def to_brugere(isolated_runtime, tmp_path, monkeypatch):
    from apps.api.jarvis_api.middleware.jarvisx_user_routing import jarvisx_user_routing_middleware
    from apps.api.jarvis_api.routes.chat_feedback import router as feedback_router
    from apps.api.jarvis_api.routes.chat_run_streams import router as run_router
    from apps.api.jarvis_api.routes.flade_revision_rute import router as rev_router
    from core.identity import user_db, users
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime import state_store
    from core.runtime.db import set_runtime_state_value
    from core.runtime.jarvisx_auth import issue_token
    from core.services.chat_sessions import append_chat_message, create_chat_session

    monkeypatch.setattr(state_store, "_path", lambda name: tmp_path / f"{name}.json")
    set_runtime_state_value("flade_revision_scope_pilot", False)
    brugere = {}
    for navn in ("alfa", "beta"):
        u = user_db.create_user(email=f"{navn}@example.test", name=navn, password="password123")
        uid, ws = u["user_id"], u["workspace"]
        users.add_user(discord_id=uid, name=navn, workspace=ws)
        ctx = set_context(workspace_name=ws, user_id=uid, role="member")
        try:
            sid = str(create_chat_session(title=navn)["id"])
            msg = append_chat_message(session_id=sid, role="assistant", content="Svar",
                                      user_id=uid, workspace_name=ws)
        finally:
            reset_context(ctx)
        tok = issue_token(user_id=uid, role="member")["token"]
        brugere[navn] = {"uid": uid, "ws": ws, "sid": sid, "mid": str(msg["id"]),
                         "auth": {"Authorization": f"Bearer {tok}"}}
    app = FastAPI()
    app.middleware("http")(jarvisx_user_routing_middleware)
    for r in (rev_router, feedback_router, run_router):
        app.include_router(r)
    return app, brugere


def _revision_krop(b, vaerdi):
    return {"typ": "control", "state": {"x": vaerdi, "ejer": b["uid"][:8]},
            "session_id": b["sid"], "besked_id": b["mid"], "workspace": b["ws"]}


def _bruger_runde(client, b, andre, runde, log):
    """Ét brugers handlinger i én runde. Registrerer observationer i ``log``."""
    me = b["auth"]
    # revision: skriv + læs egen
    k = _revision_krop(b, 1000 + runde)
    w = client.post("/flade/revision", json=k, headers=me)
    log.append(("rev_write", b["uid"], w.status_code, w.text))
    q = {"typ": "control", "binds": "x,ejer", "session_id": b["sid"],
         "besked_id": b["mid"], "workspace": b["ws"]}
    r = client.get("/flade/revision", params=q, headers=me)
    log.append(("rev_read_own", b["uid"], r.status_code, r.text))
    # revision: forsøg at læse/skrive den andens flade
    qx = {**q, "session_id": andre["sid"], "besked_id": andre["mid"], "workspace": andre["ws"]}
    rx = client.get("/flade/revision", params=qx, headers=me)
    log.append(("rev_read_other", b["uid"], rx.status_code, rx.text))
    wx = client.post("/flade/revision", json={**_revision_krop(andre, 7777)}, headers=me)
    log.append(("rev_write_other", b["uid"], wx.status_code, wx.text))
    # flade-feedback: egen, samme flade-id hos begge; og forsøg på den andens besked
    stemme = "up" if b is not andre and b["uid"] < andre["uid"] else "down"
    f = client.post(f"/messages/{b['mid']}/surface-feedback",
                    json={"surface_id": "flade-delt-navn", "vote": stemme}, headers=me)
    log.append(("fb_own", b["uid"], f.status_code, stemme))
    fx = client.post(f"/messages/{andre['mid']}/surface-feedback",
                     json={"surface_id": "flade-delt-navn", "vote": "up"}, headers=me)
    log.append(("fb_other", b["uid"], fx.status_code, fx.text))
    # live-abonnement og følg-stream på den andens samtale
    lx = client.get(f"/sessions/{andre['sid']}/live", headers=me)
    log.append(("live_other", b["uid"], lx.status_code, lx.text[:80]))
    sx = client.get(f"/sessions/{andre['sid']}/surface-feedback", headers=me)
    log.append(("fbread_other", b["uid"], sx.status_code, sx.text))


def test_to_samtidige_brugere_krydser_aldrig(to_brugere):
    app, bs = to_brugere
    a, b = bs["alfa"], bs["beta"]
    barrier = threading.Barrier(2)
    log: list[tuple] = []
    lock = threading.Lock()

    def arbejder(meg, andre):
        lokal: list[tuple] = []
        with TestClient(app) as client:
            for runde in range(RUNDER):
                barrier.wait(timeout=30)          # begge brugere kører samtidigt i hver runde
                _bruger_runde(client, meg, andre, runde, lokal)
        with lock:
            log.extend(lokal)

    with ThreadPoolExecutor(max_workers=2) as pool:
        for f in [pool.submit(arbejder, a, b), pool.submit(arbejder, b, a)]:
            f.result(timeout=120)

    assert len(log) == 2 * RUNDER * 8
    for brugerid, andre in ((a["uid"], b), (b["uid"], a)):
        mine = [e for e in log if e[1] == brugerid]
        # egne operationer lykkes og returnerer egen tilstand
        assert all(e[2] == 200 for e in mine if e[0] in {"rev_write", "rev_read_own", "fb_own"}), \
            [e for e in mine if e[0] in {"rev_write", "rev_read_own", "fb_own"} and e[2] != 200][:3]
        for e in mine:
            if e[0] == "rev_read_own":
                assert json.loads(e[3])["state"]["ejer"] == brugerid[:8]
        # nul krydsning: den andens revision, feedback, live og feedback-læsning afvises
        for typ in ("rev_read_other", "rev_write_other", "fb_other", "live_other", "fbread_other"):
            for e in (x for x in mine if x[0] == typ):
                assert e[2] in (401, 403, 404), (typ, e)
                # intet af den andens tilstand i svaret (fejltekster må ekkoe kalderens EGET input)
                assert '"state"' not in e[3] and "7777" not in e[3] and "Svar" not in e[3]
    # lagret tilstand: hver brugers flade har præcis egne RUNDER revisioner; den andens ejer findes ikke deri
    from core.services import flade_revision as fr
    for bruger, andre in ((a, b), (b, a)):
        fid = fr.flade_identitet("control", {"x": 0, "ejer": ""}, session_id=bruger["sid"],
                                 besked_id=bruger["mid"], instans="0")
        revs = fr.liste_revisioner(fid, owner=bruger["uid"], workspace=bruger["ws"], limit=100)
        assert len(revs) == RUNDER, len(revs)
        assert {r.state["ejer"] for r in revs} == {bruger["uid"][:8]}
        assert 7777 not in {r.state["x"] for r in revs}
        assert fr.liste_revisioner(fid, owner=andre["uid"], workspace=andre["ws"]) == []
    from core.services import message_feedback as mf
    assert mf.flade_stemmer_for_session(session_id=a["sid"], user_id=a["uid"]) == {a["mid"]: {"flade-delt-navn": "up" if a["uid"] < b["uid"] else "down"}}
    assert mf.flade_stemmer_for_session(session_id=b["sid"], user_id=b["uid"]) == {b["mid"]: {"flade-delt-navn": "up" if b["uid"] < a["uid"] else "down"}}
    # intet blev skrevet på den andens samtale/bruger
    assert mf.flade_stemmer_for_session(session_id=a["sid"], user_id=b["uid"]) == {}
    assert mf.flade_stemmer_for_session(session_id=b["sid"], user_id=a["uid"]) == {}


def test_handlingskvitteringer_og_ack_evidens_krydser_ikke_under_samtidighed(to_brugere, monkeypatch):
    from core.services import flade_action_receipt as rec
    app, bs = to_brugere
    monkeypatch.setenv("JARVISX_AUTH_SECRET", "synthetic-samtidig-test-key-" * 3)
    a, b = bs["alfa"], bs["beta"]
    rec.migrate()
    barrier = threading.Barrier(2)
    ud: dict[str, list] = {"alfa": [], "beta": []}

    def koer(navn, meg):
        for i in range(40):
            barrier.wait(timeout=30)
            # SAMME action_id og samtale-id hos begge — kun principal/workspace adskiller dem
            res = rec.claim(meg["uid"], meg["ws"], "samtale-delt", f"action-{i}", {"v": navn, "i": i})
            ud[navn].append(res[0])

    with ThreadPoolExecutor(max_workers=2) as pool:
        for f in [pool.submit(koer, "alfa", a), pool.submit(koer, "beta", b)]:
            f.result(timeout=120)
    assert ud["alfa"] == ["claimed"] * 40 and ud["beta"] == ["claimed"] * 40
    # Replay giver hver bruger sit eget resultat; en anden brugers workspace giver konflikt
    assert rec.claim(a["uid"], a["ws"], "samtale-delt", "action-0", {"v": "alfa", "i": 0})[0] != "claimed"
    assert rec.claim(a["uid"], b["ws"], "samtale-delt", "action-0", {"v": "alfa", "i": 0})[0] == "conflict"

    # ack-evidens (live render-kvittering): to klienter, uafhængig evidens
    from dataclasses import replace
    from core.services import flade_render_ack_state as ack
    sa = ack.RunScope(principal=a["uid"], workspace=a["ws"], session=a["sid"], run="visible-" + "a" * 32)
    sb = replace(sa, principal=b["uid"], workspace=b["ws"], session=b["sid"])
    run_a = ack.RenderAckRun(sa, enabled=True)
    run_b = ack.RenderAckRun(sb, enabled=True)
    fa, fb = run_a.create_surface(), run_b.create_surface()
    ta, tb = run_a.offer(fa, "conn-1", deadline_seconds=2), run_b.offer(fb, "conn-1", deadline_seconds=2)
    # B kan hverken kvittere eller læse status på A's flade/billet — selv med samme forbindelses-id
    assert run_a.record(sb, "conn-1", ta, "rendered") == "rejected"
    assert run_b.record(sa, "conn-1", tb, "rendered") == "rejected"
    assert run_a.record(sa, "conn-1", ta, "rendered") == "accepted"
    assert run_b.record(sb, "conn-1", tb, "render_failed") == "accepted"
    assert run_a.status(sa, "conn-1", ta) == "rendered"
    assert run_b.status(sb, "conn-1", tb) == "render_failed"


def test_registreret_kort_for_en_bruger_leveres_aldrig_i_den_andens_stroem(isolated_runtime, monkeypatch):
    """Kort forseglet til A's samtale afvises i B's projektion; to tråde kører samtidigt."""
    from types import SimpleNamespace
    from core.identity import user_db, workspace_context
    from core.services import attachment_authorization, chat_sessions, keyring_store, tool_client_projection
    from core.services import registered_tool_cards as rtc
    from core.services.flade_surface_provenance import stream_capability
    from core.services.projected_sse_output import project_sse_stream
    from core.services.routine_change_card import present_routine_change
    from core.services.tool_execution_trace import bind_execution
    from core.tools.tool_scoping import set_tool_scope

    run = "visible-" + "8" * 32
    tl = threading.local()
    monkeypatch.setattr(attachment_authorization, "current_verified_principal", lambda: getattr(tl, "uid", ""))
    monkeypatch.setattr(keyring_store, "read_existing_headless_user_key", lambda *a, **k: b"k" * 32)
    monkeypatch.setattr(tool_client_projection, "_enabled", lambda: True)
    brugere, frame = {}, {}
    for navn in ("alfa", "beta"):
        u = user_db.create_user(email=f"{navn}89@example.test", name=navn, password="password123")
        tl.uid = u["user_id"]
        ctx = workspace_context.set_context(workspace_name=u["workspace"], user_id=u["user_id"], role="owner")
        set_tool_scope("chat")
        cap = stream_capability.set(object())
        try:
            sid = chat_sessions.create_chat_session()["id"]
            workspace_context.set_session_id(sid)
            brugere[navn] = (u, sid)
            if navn == "alfa":
                view = SimpleNamespace(routine_id="r-1", name="AlfaRutine", status="active", version=1,
                                       instruction=b"x", trigger_config={})
                with bind_execution("c89", None, run_id=run, session_id=sid, tool_name="routine_change"):
                    present_routine_change(view, actor=None)
                sealed = rtc.seal_delivery(rtc.lookup_native(session_id=sid, run_id=run, call_id="c89"),
                                           index=1, run_id=run)
                assert sealed
                frame["x"] = ("event: system_event\ndata: " + json.dumps(
                    {"type": "system_event", "kind": "registered_tool_card", "payload": sealed}) + "\n\n")
        finally:
            stream_capability.reset(cap)
            workspace_context.reset_context(ctx)

    barrier = threading.Barrier(2)

    def projekter(navn):
        u, sid = brugere[navn]
        tl.uid = u["user_id"]
        ctx = workspace_context.set_context(workspace_name=u["workspace"], user_id=u["user_id"], role="owner")
        cap = stream_capability.set(object())
        try:
            workspace_context.set_session_id(sid)
            barrier.wait(timeout=30)

            async def koer():
                async def src():
                    yield frame["x"]
                return "".join([f async for f in project_sse_stream(src(), trusted_run_id=run, trusted_session_id=sid)])
            return asyncio.run(koer())
        finally:
            stream_capability.reset(cap)
            workspace_context.reset_context(ctx)

    with ThreadPoolExecutor(max_workers=2) as pool:
        fa, fb = pool.submit(projekter, "alfa"), pool.submit(projekter, "beta")
        egen, fremmed = fa.result(timeout=60), fb.result(timeout=60)
    assert "AlfaRutine" in egen and '"kind":"registered_tool_card"' in egen.replace(" ", "")
    assert "AlfaRutine" not in fremmed
    assert "registered_tool_card" not in fremmed.replace("projection_omitted", "")
