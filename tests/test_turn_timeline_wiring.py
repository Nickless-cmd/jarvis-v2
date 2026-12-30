"""TTFT-måling: forbindelserne til resten af systemet (rute, overblik, request-feltet, urllib-forsøget).

Modulets egne egenskaber testes i ``test_turn_timeline.py``; her er det at målingen sidder de rigtige steder og IKKE ændrer noget udefra.
"""
from __future__ import annotations

import json
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.runtime import state_store
from core.services import turn_timeline as tt
from core.services.run_autonomy_context import run_identity_scope

OWNER = "bjorn"
TRACE = "tt_" + "A" * 22


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(tt, "enabled", lambda: True)
    monkeypatch.setattr(tt, "_lost", 0)
    tt._LIVE.clear()
    tt._INNER.clear()
    tt._ATT.set(None)
    tt._REQ.set(None)
    yield
    tt._LIVE.clear()
    tt._INNER.clear()
    tt._ATT.set(None)
    tt._REQ.set(None)


def _stored(run_id="visible-r1", trace=TRACE, owner=OWNER, text=True):
    with run_identity_scope(run_id):
        tl = tt.begin_request(trace, owner=owner, workspace="w", session_id="chat-1")
        tt.bind_run(run_id, attached=False)
        tl.mark("s0a")
        tt.on_model_attempt_begin()
        t = time.monotonic()
        tt.on_build(t, t + 0.02)
        tt.urllib_begin(history_count=12, tool_count=4, body_bytes=5000)
        tt.note_attempt("s3_first")
        tt.note_attempt("s4h")
        if text:
            tt.note_first("s4x")
            tl.attempts[0].marks["s5"] = tl.attempts[0].marks["s4x"] + 0.01
            tl.attempts[0].block, tl.attempts[0].seq = 1, 2
    tt.finish(run_id)


# ── request-feltet ───────────────────────────────────────────────────────────

def test_trace_id_er_et_additivt_felt_der_aldrig_aendrer_deduplikeringen():
    from apps.api.jarvis_api.chat_admission import submission_key
    from apps.api.jarvis_api.routes.chat import ChatStreamRequest

    plain = ChatStreamRequest(message="hej", session_id="chat-1")
    traced = ChatStreamRequest(message="hej", session_id="chat-1", trace_id=TRACE)
    assert plain.trace_id == "" and traced.trace_id == TRACE
    assert submission_key(plain) == submission_key(traced)  # samme besked = samme nøgle, uanset spor-id


def test_s0_startes_fra_ruten_med_ejer_og_session_og_aldrig_med_en_fejl(monkeypatch):
    from apps.api.jarvis_api.routes import chat_stream_v2 as route

    monkeypatch.setattr("core.identity.workspace_context.current_user_id", lambda: OWNER)
    monkeypatch.setattr("core.identity.workspace_context.current_workspace_name", lambda: "w")

    class Req:
        trace_id = TRACE

    route._start_tidslinje(Req(), "chat-1")
    tl = tt.current_request()
    assert (tl.trace_id, tl.owner, tl.session_id, tl.client_linked) == (TRACE, OWNER, "chat-1", True)

    monkeypatch.setattr(tt, "begin_request", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("måling nede")))
    route._start_tidslinje(Req(), "chat-1")  # må ikke kaste: en måling kan aldrig afvise en besked


# ── urllib-forsøget (følgerunder) ────────────────────────────────────────────

def test_et_urllib_forsoeg_maaler_stoerrelser_og_stempler_og_staar_s3_som_umaalt():
    _stored()
    doc = tt.read_ttft(OWNER, "w")["reports"][0]
    row = doc["attempts"][0]
    assert (row["kind"], row["history_count"], row["tool_count"], row["body_bytes"]) == ("urllib", 12, 4, 5000)
    assert row["s2"] is not None and row["s3_first"] is not None and row["s4h"] is not None
    assert row["s3"] is None and "attempt0.s3" in doc["coverage"]["missing"]  # urlopen har intet hook: umålt, aldrig gættet


def test_uden_en_tidslinje_er_urllib_krogene_no_ops():
    tt.urllib_begin(history_count=1, tool_count=1, body_bytes=1)
    tt.note_attempt("s4h")
    tt.note_first("s4x")
    assert tt.current_attempt() is None or tt.current_attempt().marks == {}


# ── læsning og overblik ──────────────────────────────────────────────────────

def test_en_laesning_opretter_aldrig_maalefilen(tmp_path):
    out = tt.read_ttft(OWNER, "w")
    assert out == {"version": 1, "enabled": True, "lost": 0, "reports": []}
    assert tt.turn_reports(OWNER, "w") == []
    assert tt.merge_client_report(OWNER, "w", {"trace_id": TRACE, "client": {"type": "desk", "mode": "chat"}}) == "not_found"
    assert not (tmp_path / "state" / tt.DB_NAME).exists()


def test_turn_reports_giver_disjunkte_spans_og_navngiver_det_der_mangler():
    _stored()
    (report,) = tt.turn_reports(OWNER, "w")
    assert report["outcome"] == "text" and report["total_ms"] > 0
    assert set(report["spans_ms"]) >= {"build", "serialized_to_headers", "headers_to_text", "text_to_written"}
    assert sum(report["spans_ms"].values()) + report["residual_ms"] == report["total_ms"] or report["residual_ms"] >= 0
    assert "post_tool_ms" in report["missing"]


def test_en_tur_uden_svartekst_giver_ingen_falsk_tid():
    _stored(text=False)
    assert tt.turn_reports(OWNER, "w") == []  # uden første tekst findes der ingen TTFT at rapportere
    assert tt.read_ttft(OWNER, "w")["reports"][0]["attempts"][0]["s4x"] is None


def test_overblikket_faar_ttft_og_en_tidsvisning_der_ikke_laengere_staar_paa_n_nul(monkeypatch):
    from datetime import UTC, datetime

    from core.services.continuity_store import ContinuityStore
    from core.services.continuity_surface import build_continuity_surface

    store = ContinuityStore(state_store._STATE_DIR / "continuity.db", clock=lambda: datetime.now(UTC))
    store.publish  # noqa: B018 - lageret findes nu
    monkeypatch.setattr("core.identity.workspace_context.current_user_id", lambda: OWNER)
    monkeypatch.setattr("core.identity.workspace_context.current_workspace_name", lambda: "w")
    _stored()
    out = build_continuity_surface()
    assert out["ttft"]["enabled"] is True and out["ttft"]["reports"][0]["trace_id"] == TRACE
    assert out["time"]["n"] == 1 and out["time"]["measured"] is True  # var n=0: continuity_surface sendte ingen turn_reports

    monkeypatch.setattr("core.identity.workspace_context.current_user_id", lambda: "line")
    assert build_continuity_surface()["ttft"]["reports"] == []  # kun ejerens egne tidslinjer


# ── klientruten ──────────────────────────────────────────────────────────────

@pytest.fixture
def client(monkeypatch):
    from apps.api.jarvis_api.routes.chat_turn_timeline import router

    app = FastAPI()
    app.include_router(router)
    state = {"user": OWNER, "allowed": True}
    monkeypatch.setattr("core.identity.workspace_context.current_user_id", lambda: state["user"])
    monkeypatch.setattr("core.identity.workspace_context.current_workspace_name", lambda: "w")

    def access(session_id):
        if not state["allowed"]:
            from fastapi import HTTPException
            raise HTTPException(status_code=403, detail="Ikke din samtale")

    monkeypatch.setattr("apps.api.jarvis_api.routes.chat_session_view.kraev_adgang", access)
    c = TestClient(app)
    c.state = state
    return c


def _body(**over):
    body = {"session_id": "chat-1", "run_id": "visible-r1", "trace_id": TRACE,
            "client": {"type": "desk", "build": "testbuild", "mode": "code"},
            "marks_ms": {"c1": 40.0, "c2": 900.0, "c3": 930.0, "processed": 905.0, "commit": 915.0},
            "matched": {"attempt": 0, "block": 1, "seq": 2},
            "flags": {"hidden": False, "reconnect": False, "replay": False, "out_of_view": False, "late": False}}
    body.update(over)
    return body


def test_ruten_flettes_ind_og_svarer_204_uden_body(client):
    _stored()
    r = client.post("/chat/turn-timeline/client", json=_body())
    assert (r.status_code, r.content) == (204, b"")
    doc = tt.read_ttft(OWNER, "w")["reports"][0]
    assert doc["marks_ms"]["c3"] == 930.0 and doc["client"]["type"] == "desk" and doc["derived"]["transport_rest_ms"] is not None


def test_ruten_afviser_uden_login_uden_adgang_og_for_en_andens_spor(client):
    _stored()
    client.state["user"] = ""
    assert client.post("/chat/turn-timeline/client", json=_body()).status_code == 401
    client.state.update(user=OWNER, allowed=False)
    assert client.post("/chat/turn-timeline/client", json=_body()).status_code == 403
    client.state.update(user="line", allowed=True)
    assert client.post("/chat/turn-timeline/client", json=_body()).status_code == 404  # ingen lækage om at sporet findes
    assert tt.read_ttft(OWNER, "w")["reports"][0]["marks_ms"] is None  # og intet blev ændret


def test_ruten_afviser_en_ukendt_klienttype_og_ikke_ægte_booleans_og_en_forkert_form(client):
    _stored()
    assert client.post("/chat/turn-timeline/client", json=_body(client={"type": "ios", "mode": "chat"})).status_code == 422
    assert client.post("/chat/turn-timeline/client", json=_body(flags={"hidden": 1})).status_code == 422
    assert client.post("/chat/turn-timeline/client", json=_body(matched={"attempt": "0", "block": 1, "seq": 1})).status_code == 422
    assert client.post("/chat/turn-timeline/client", json=_body(trace_id="")).status_code == 422
    assert client.post("/chat/turn-timeline/client", json=_body(trace_id="ugyldigt")).status_code == 400
    assert client.post("/chat/turn-timeline/client", json=_body(run_id="visible-andet")).status_code == 404


def test_ruten_naar_maalingen_er_slukket_eller_posten_er_udloebet_er_404_og_aldrig_en_fejl(client):
    assert client.post("/chat/turn-timeline/client", json=_body()).status_code == 404  # ingen post (intet er målt)
    _stored()
    assert client.post("/chat/turn-timeline/client", json=_body(matched=None)).status_code == 204  # ingen parret ramme: stadig gyldigt
    assert tt.read_ttft(OWNER, "w")["reports"][0]["marks_ms"]["c3"] is None
