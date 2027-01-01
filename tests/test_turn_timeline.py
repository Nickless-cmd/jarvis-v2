"""TTFT-måling (jarvis-ttft-20261230): serverens tidslinje fra modtagelse til første synlige svar.

Vigtigst: målingen må aldrig ændre hvad der sendes. Transporttesten kører mod en RIGTIG lokal HTTP-server og sammenligner den udsendte body
og headers med det plain ``httpx.stream`` sender; en attrap kan ikke se om hjælperen ændrer bytes.
"""
from __future__ import annotations

import asyncio
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx
import pytest

from core.runtime import state_store
from core.services import turn_timeline as tt
from core.services.run_autonomy_context import run_identity_scope, set_round_key

OWNER, OTHER = "bjorn", "line"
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


def _begin(trace=TRACE, owner=OWNER, run_id="visible-r1"):
    tl = tt.begin_request(trace, owner=owner, workspace="w", session_id="chat-1")
    assert tl is not None
    tt.bind_run(run_id, attached=False)
    return tl


# ── spor-id og slukket tilstand ──────────────────────────────────────────────

def test_et_gyldigt_trace_id_bindes_og_et_ugyldigt_faar_et_serverid():
    ok = tt.begin_request(TRACE, owner=OWNER, workspace="w", session_id="s")
    assert (ok.trace_id, ok.client_linked) == (TRACE, True)
    for bad in ("", None, "tt_kort", "tt_" + "A" * 80, "x" * 30, "tt_" + "A b" * 8, "../../etc/passwd"):
        tl = tt.begin_request(bad, owner=OWNER, workspace="w", session_id="s")
        assert tl.client_linked is False and tl.trace_id.startswith("srv_") and tl.trace_id != bad


def test_uden_ejer_eller_med_flaget_slukket_sker_der_intet(monkeypatch):
    assert tt.begin_request(TRACE, owner="", workspace="w", session_id="s") is None
    monkeypatch.setattr(tt, "enabled", lambda: False)
    assert tt.begin_request(TRACE, owner=OWNER, workspace="w", session_id="s") is None
    tt.bind_run("visible-x", attached=False)  # no-ops uden en tidslinje
    tt.mark("s0a")
    tt.note_first("s4x")
    tt.on_build(1.0, 2.0)
    assert tt._LIVE == {} and tt.current_attempt() is None


def test_flaget_laeses_fra_runtime_state_og_en_fejl_betyder_slukket(monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(tt, "_flag_cache", {"at": 0.0, "value": False})
    monkeypatch.setattr("core.runtime.db_core.get_runtime_state_value", lambda key, default=None: key == tt.FLAG)
    assert tt.enabled() is True
    monkeypatch.setattr(tt, "_flag_cache", {"at": 0.0, "value": True})

    def broken(key, default=None):
        raise OSError("db nede")

    monkeypatch.setattr("core.runtime.db_core.get_runtime_state_value", broken)
    assert tt.enabled() is False


def test_et_attached_run_ejes_ikke_af_denne_post():
    tl = tt.begin_request(TRACE, owner=OWNER, workspace="w", session_id="s")
    tt.bind_run("visible-eksisterende", attached=True)
    assert "visible-eksisterende" not in tt._LIVE and tl.run_id == ""


# ── transporten mod en rigtig server ─────────────────────────────────────────

class _Server:
    def __init__(self):
        self.bodies: list[bytes] = []
        self.headers: list[dict] = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                n = int(self.headers.get("content-length") or 0)
                outer.bodies.append(self.rfile.read(n))
                outer.headers.append({k.lower(): v for k, v in self.headers.items() if k.lower() not in ("host", "user-agent")})
                self.send_response(200)
                self.send_header("content-type", "text/event-stream")
                self.end_headers()
                self.wfile.write(b'data: {"x":1}\n\n')

            def log_message(self, *a):
                pass

        self.httpd = HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}/chat/completions"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()


@pytest.fixture
def server():
    s = _Server()
    yield s
    s.close()


PAYLOAD = {"model": "m", "messages": [{"role": "user", "content": "hej æøå"}] * 3, "tools": [{"type": "function"}] * 2, "stream": True}


def _post(url):
    with tt.httpx_stream("POST", url, json=PAYLOAD, headers={"authorization": "Bearer x"}, timeout=httpx.Timeout(5)) as r:
        return r.status_code, r.read()


def test_den_maalte_anmodning_er_byte_for_byte_den_samme_som_httpx_stream(server):
    with run_identity_scope("visible-r1"):
        _begin()
        _post(server.url)
    # samme kald uden en tidslinje (ingen run-identitet): præcis httpx.stream
    tt._LIVE.clear()
    tt._INNER.clear()
    _post(server.url)
    assert len(server.bodies) == 2
    assert server.bodies[0] == server.bodies[1]
    assert server.headers[0] == server.headers[1]


def test_transportstemplerne_kommer_i_orden_og_stoerrelserne_er_rigtige(server):
    with run_identity_scope("visible-r1"):
        tl = _begin()
        status, body = _post(server.url)
        assert status == 200 and b"data:" in body
        att = tl.attempts[0]
        m = att.marks
        assert m["s2"] <= m["s3_first"] <= m["s3"] <= m["s4h"]
        assert att.body_bytes == len(server.bodies[0])
        assert (att.history_count, att.tool_count, att.kind) == (3, 2, "httpx")
        assert att.connect_ms is not None and att.connect_ms >= 0


@pytest.fixture
def eventlog():
    """Den rigtige run_event_log, ryddet bagefter: wrapper-id'et er logens, det indre id er et alias (som detached_run binder det)."""
    import core.services.run_event_log as rel

    created: list[str] = []

    def make(wrapper, session, inner=None):
        rel.create(wrapper, session)
        created.append(wrapper)
        if inner:
            rel.alias(inner, wrapper)
            created.append(inner)
    make.rel = rel
    yield make
    for rid in created:
        rel._RUNS.pop(rid, None)
        rel._ALIASER.pop(rid, None)
        rel._ALIASER_OMVENDT.pop(rid, None)


def test_P0_arbejdstraaden_kører_under_et_ANDET_id_end_det_ruten_bandt_og_maalingen_finder_den_alligevel(server, eventlog):
    """Codex' P0 (59f519165): start_visible_run opretter et nyt, indre run-id; kun wrapper-id'et var bundet, så ALLE forsøg gik tabt."""
    eventlog("visible-wrapper", "chat-1", inner="visible-indre")
    tl = tt.begin_request(TRACE, owner=OWNER, workspace="w", session_id="chat-1")
    tt.bind_run("visible-wrapper", attached=False)
    with run_identity_scope("visible-indre"):
        tt.on_model_attempt_begin()
        t = time.monotonic()
        tt.on_build(t, t + 0.01)
        _post(server.url)
        tt.urllib_begin(history_count=2, tool_count=1, body_bytes=10)
    assert tl.s1 is not None and [a.kind for a in tl.attempts] == ["httpx", "urllib"]
    assert tl.attempts[0].marks["build_start"] == t
    assert tt._INNER == {"visible-indre": tl}  # opslaget er husket efter det verificerede alias


def test_et_indre_id_uden_et_verificeret_alias_hoerer_ikke_til_nogen_tidslinje(server, eventlog):
    eventlog("visible-wrapper", "chat-1")  # ingen alias
    tt.begin_request(TRACE, owner=OWNER, workspace="w", session_id="chat-1")
    tt.bind_run("visible-wrapper", attached=False)
    with run_identity_scope("visible-fremmed"):
        tt.on_model_attempt_begin()
        _post(server.url)
    assert tt._LIVE["visible-wrapper"].attempts == [] and tt._INNER == {}


def test_et_alias_fra_en_ANDEN_session_binder_aldrig_(server, eventlog):
    eventlog("visible-wrapper", "chat-ANDEN", inner="visible-indre")  # logens run tilhører en anden samtale end tidslinjen
    tl = tt.begin_request(TRACE, owner=OWNER, workspace="w", session_id="chat-1")
    tt.bind_run("visible-wrapper", attached=False)
    with run_identity_scope("visible-indre"):
        _post(server.url)
    assert tl.attempts == [] and tt._INNER == {}


def test_to_samtidige_tidslinjer_med_hver_sit_indre_id_blandes_aldrig(server, eventlog):
    eventlog("visible-a", "chat-a", inner="indre-a")
    eventlog("visible-b", "chat-b", inner="indre-b")
    tl_a = tt.begin_request("tt_" + "A" * 22, owner=OWNER, workspace="w", session_id="chat-a")
    tt.bind_run("visible-a", attached=False)
    tl_b = tt.begin_request("tt_" + "B" * 22, owner="line", workspace="w", session_id="chat-b")
    tt.bind_run("visible-b", attached=False)
    with run_identity_scope("indre-b"):
        _post(server.url)
    with run_identity_scope("indre-a"):
        _post(server.url)
        _post(server.url)
    assert (len(tl_a.attempts), len(tl_b.attempts)) == (2, 1)


def test_indre_id_ryddes_naar_tidslinjen_gemmes_og_naar_den_skubbes_ud(server, eventlog, monkeypatch):
    eventlog("visible-wrapper", "chat-1", inner="visible-indre")
    tt.begin_request(TRACE, owner=OWNER, workspace="w", session_id="chat-1")
    tt.bind_run("visible-wrapper", attached=False)
    with run_identity_scope("visible-indre"):
        _post(server.url)
    assert "visible-indre" in tt._INNER
    tt.finish("visible-wrapper")
    assert tt._INNER == {} and tt._LIVE == {}

    monkeypatch.setattr(tt, "MAX_LIVE", 1)
    eventlog("visible-x", "chat-1", inner="indre-x")
    tt.begin_request("tt_" + "X" * 22, owner=OWNER, workspace="w", session_id="chat-1")
    tt.bind_run("visible-x", attached=False)
    with run_identity_scope("indre-x"):
        _post(server.url)
    assert "indre-x" in tt._INNER
    tt.begin_request("tt_" + "Y" * 22, owner=OWNER, workspace="w", session_id="chat-1")
    tt.bind_run("visible-y", attached=False)  # skubber den ældste ud
    assert "visible-x" not in tt._LIVE and "indre-x" not in tt._INNER


def test_hvert_fysisk_forsoeg_faar_sit_nummer_og_sin_runde(server):
    with run_identity_scope("visible-r1"):
        tl = _begin()
        tok = set_round_key("run-r1:0")
        _post(server.url)
        set_round_key("run-r1:1")
        _post(server.url)
        _post(server.url)
        assert [(a.index, a.round_key) for a in tl.attempts] == [(0, "run-r1:0"), (1, "run-r1:1"), (2, "run-r1:1")]
        assert tt.current_attempt() is None  # forsøget er ikke «hængt» på konteksten efter kaldet
        del tok


def test_en_fejl_fra_serveren_foer_svar_efterlader_et_forsoeg_med_det_der_naaede_at_blive_maalt():
    with run_identity_scope("visible-r1"):
        tl = _begin()
        with pytest.raises(httpx.ConnectError):
            with tt.httpx_stream("POST", "http://127.0.0.1:1/x", json=PAYLOAD, headers={}, timeout=httpx.Timeout(2)):
                pass
        att = tl.attempts[0]
        assert "s2" in att.marks and "s4h" not in att.marks and "s3" not in att.marks


# ── første tanke/værktøj/tekst, build og S1 ──────────────────────────────────

def test_foerste_tanke_vaerktoej_og_tekst_stemples_en_gang_pr_forsoeg(server):
    with run_identity_scope("visible-r1"):
        tl = _begin()
        with tt.httpx_stream("POST", server.url, json=PAYLOAD, headers={}, timeout=httpx.Timeout(5)) as r:
            r.read()
            tt.note_first("s4t")
            first_t = tl.attempts[0].marks["s4t"]
            time.sleep(0.005)
            tt.note_first("s4t")
            tt.note_first("s4x")
        att = tl.attempts[0]
        assert att.marks["s4t"] == first_t and "s4x" in att.marks and "s4f" not in att.marks


def test_build_og_s1_baeres_over_paa_det_naeste_fysiske_forsoeg(server):
    with run_identity_scope("visible-r1"):
        tl = _begin()
        tt.on_model_attempt_begin()
        t = time.monotonic()
        tt.on_build(t, t + 0.01)
        tt.on_build(t + 0.02, t + 0.05)
        _post(server.url)
        _post(server.url)
        first, second = tl.attempts
        assert first.marks["build_start"] == t and first.marks["build_end"] == t + 0.05
        assert "build_start" not in second.marks and "s1" in second.marks


def test_udlaesningen_er_relativ_til_s0_og_indeholder_ingen_tekst(server):
    with run_identity_scope("visible-r1"):
        tl = _begin()
        _post(server.url)
        doc = tl.to_doc()
    row = doc["attempts"][0]
    assert row["attempt"] == 0 and row["s4h"] >= row["s2"] >= 0 and row["s4x"] is None and row["post_tool_ms"] is None
    flat = json.dumps(doc)
    assert "hej" not in flat and "Bearer" not in flat and "authorization" not in flat.lower()
    assert "post_tool_ms" in doc["coverage"]["missing"]


# ── skrivepunktet og jarvis_tt ───────────────────────────────────────────────

def _frame(kind, body):
    return f"event: {kind}\ndata: {json.dumps(body)}\n\n"


async def _source(frames):
    for f in frames:
        yield f


async def _drain(gen):
    return [f async for f in gen]


def _data(frame):
    return json.loads([ln for ln in frame.split("\n") if ln.startswith("data:")][0][5:])


def test_message_start_og_den_foerste_svartekst_faar_jarvis_tt_og_intet_andet_aendres():
    with run_identity_scope("visible-r1"):
        tl = _begin(run_id="visible-r1")
        att = tl.new_attempt("httpx", "")
        att.marks["s4x"] = time.monotonic()
    ms = _frame("message_start", {"type": "message_start", "message": {"id": "m"}})
    ping = "event: ping\ndata: {}\n\n"
    empty = _frame("content_block_delta", {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": ""}})
    d1 = _frame("content_block_delta", {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": "Hej"}})
    d2 = _frame("content_block_delta", {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": " verden"}})
    out = asyncio.run(_drain(tt.wrap_stream(_source([ms, ping, empty, d1, d2]), "visible-r1")))
    assert out[1] == ping and out[2] == empty and out[4] == d2  # uberørte
    assert _data(out[0])["jarvis_tt"] == {"trace_id": TRACE, "run_id": "visible-r1", "client_linked": True}
    assert _data(out[3])["jarvis_tt"] == {"trace_id": TRACE, "attempt": 0, "block": 1, "seq": 1}
    stripped = _data(out[3])
    stripped.pop("jarvis_tt")
    assert stripped == _data(d1)  # intet andet i rammen er ændret


def test_seq_taeller_ALLE_tekstrammer_i_blokken_ogsaa_dem_foer_forsoeget_havde_svartekst():
    """seq er serverens egen taeller pr. blok på forbindelsen; klienten parrer på (attempt, block, seq), så den skal passe til rammens placering."""
    with run_identity_scope("visible-r1"):
        tl = _begin()
        att = tl.new_attempt("httpx", "")
    d = lambda t: _frame("content_block_delta", {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": t}})  # noqa: E731

    async def run():
        gen = tt.wrap_stream(_source([d("lokal"), d("modellen")]), "visible-r1")
        first = await gen.__anext__()  # en tekstramme FØR udbyderens første tekst: tælles, men bærer intet
        att.marks["s4x"] = time.monotonic()
        second = await gen.__anext__()
        await gen.aclose()
        return first, second

    first, second = asyncio.run(run())
    assert "jarvis_tt" not in _data(first)
    assert _data(second)["jarvis_tt"] == {"trace_id": TRACE, "attempt": 0, "block": 1, "seq": 2}


@pytest.mark.parametrize("blank", [" ", "\n", " \n\t "])
def test_blank_tekst_er_ikke_foerste_synlige_tekst_og_bruger_ikke_markoeren_op(blank):
    """Codex: text_delta(' ') fik markøren og text_delta('Text') fik den ikke: klienten kan ikke måle en blank ramme."""
    with run_identity_scope("visible-r1"):
        tl = _begin()
        att = tl.new_attempt("httpx", "")
        att.marks["s4x"] = time.monotonic()
    d = lambda t: _frame("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": t}})  # noqa: E731
    out = asyncio.run(_drain(tt.wrap_stream(_source([d(blank), d("Text")]), "visible-r1")))
    assert "jarvis_tt" not in _data(out[0])
    assert _data(out[1])["jarvis_tt"] == {"trace_id": TRACE, "attempt": 0, "block": 0, "seq": 1}


def _wait(predicate, seconds=3.0):
    end = time.time() + seconds
    while time.time() < end:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def test_klienten_kan_melde_sin_del_mens_stroemmen_stadig_er_aaben_og_den_bevares_til_slut():
    """Codex: merge_client_report før finish gav not_found, samme kvittering efter finish gav ok."""
    with run_identity_scope("visible-r1"):
        tl = _begin()
        att = tl.new_attempt("httpx", "")
        att.marks["s4x"] = time.monotonic()
    d = lambda t: _frame("content_block_delta", {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": t}})  # noqa: E731

    async def run():
        gen = tt.wrap_stream(_source([d("Hej"), d(" verden")]), "visible-r1")
        await gen.__anext__()
        await asyncio.sleep(0)  # strømmen er ÅBEN: ingen finish endnu
        await gen.__anext__()   # genoptaget: den målte ramme er skrevet, og posten gemmes i baggrunden
        assert "visible-r1" in tt._LIVE
        assert await asyncio.get_running_loop().run_in_executor(None, _wait, lambda: bool(tt.read_ttft(OWNER, "w")["reports"]))
        body = {"run_id": "visible-r1", "trace_id": TRACE, "client": {"type": "pwa", "build": "x", "mode": "chat"},
                "marks_ms": {"c1": 10.0, "c2": 700.0, "c3": 720.0, "processed": 702.0, "commit": 710.0},
                "matched": {"attempt": 0, "block": 1, "seq": 1}, "flags": {}}
        assert tt.merge_client_report(OWNER, "w", body) == "ok"  # mens strømmen er åben
        await gen.aclose()

    asyncio.run(run())
    assert "visible-r1" not in tt._LIVE
    doc = tt.read_ttft(OWNER, "w")["reports"][0]
    assert doc["marks_ms"]["c3"] == 720.0 and doc["attempts"][0]["s5"] is not None  # serverens slutskrivning slettede ikke klientens del


def _concurrently(first, second, *, hold=0.3):
    """Kør ``first`` med en krog der starter ``second`` i en anden tråd MIDT i first's læs-og-skriv, og vent kort så ``second`` når at forsøge."""
    started = threading.Event()
    result: dict = {}

    def run_second():
        started.set()
        result["second"] = second()

    thread = threading.Thread(target=run_second)

    def hook():
        thread.start()
        started.wait(2)
        time.sleep(hold)  # second har nu haft rig lejlighed til at læse og committe, hvis lagringen ikke er atomisk

    tt._after_read_hook = hook
    try:
        first()
    finally:
        tt._after_read_hook = None
    thread.join(10)
    return result


def test_P1_en_klientrapport_midt_i_serverens_gemning_overskrives_aldrig(monkeypatch):
    """Codex' P1: finish pauses efter SELECT, merge returnerede ok og committede, og finish overskrev klientdelen med NULL."""
    tl = _finished()
    tl.attempts[0].marks["s5_end"] = tl.attempts[0].marks["s5"] + 0.001
    result = _concurrently(lambda: tt._save(tl), lambda: tt.merge_client_report(OWNER, "w", {**_client_body(), "run_id": "visible-r1"}))
    assert result["second"] == "ok"
    doc = tt.read_ttft(OWNER, "w")["reports"][0]
    assert doc["marks_ms"] is not None and doc["marks_ms"]["c3"] == 930.0  # klientdelen overlevede serverens samtidige skrivning
    assert doc["attempts"][0]["s5_end"] is not None


def test_og_omvendt_serverens_gemning_midt_i_en_klientrapport_taber_ikke_serverdelen():
    tl = _finished()
    result = _concurrently(lambda: tt.merge_client_report(OWNER, "w", {**_client_body(), "run_id": "visible-r1"}), lambda: tt._save(tl))
    assert result.get("second") is None  # _save returnerer intet
    doc = tt.read_ttft(OWNER, "w")["reports"][0]
    assert doc["marks_ms"]["c3"] == 930.0 and doc["attempts"][0]["s5"] is not None


def test_et_forsinket_tidligt_oejebliksbillede_overskriver_aldrig_et_nyere_slutbillede(monkeypatch):
    tl = _finished()
    early = tl.to_doc()  # det tidlige billede (bygges før slutskrivningen)
    tl.attempts[0].marks["s5_end"] = tl.attempts[0].marks["s5"] + 0.002
    tt._save(tl)  # slutbilledet, højere rev
    assert tt.read_ttft(OWNER, "w")["reports"][0]["attempts"][0]["s5_end"] is not None
    monkeypatch.setattr(tl, "to_doc", lambda: early)
    tt._save(tl)  # _save_soon-snapshottet når først frem NU
    doc = tt.read_ttft(OWNER, "w")["reports"][0]
    assert doc["attempts"][0]["s5_end"] is not None and doc["rev"] > early["rev"]


def _rejected(body):
    _finished()
    assert tt.merge_client_report(OWNER, "w", body) == "ok"
    return tt.read_ttft(OWNER, "w")["reports"][0]


@pytest.mark.parametrize("matched", [{"attempt": 1, "block": 1, "seq": 3}, {"attempt": 0, "block": 2, "seq": 3}, {"attempt": 0, "block": 1, "seq": 9}])
def test_en_parring_der_ikke_passer_til_det_serveren_stemplede_afvises_og_goer_resten_umaalt(matched):
    doc = _rejected({**_client_body(), "run_id": "visible-r1", "matched": matched})
    assert doc["matched"] is None and doc["derived"]["match_rejected"] is True
    assert doc["marks_ms"] == {"c1": 40.0, "c2": None, "c3": None, "processed": None, "commit": None}
    assert doc["derived"]["transport_rest_ms"] is None


def test_en_parring_der_passer_er_bekraeftet_og_en_rapport_for_en_anden_session_afvises():
    doc = _rejected({**_client_body(), "run_id": "visible-r1"})  # attempt 0, block 1, seq 3 = det _finished stemplede
    assert doc["matched"] == {"attempt": 0, "block": 1, "seq": 3} and "match_rejected" not in doc["derived"]
    assert tt.merge_client_report(OWNER, "w", {**_client_body(), "run_id": "visible-r1", "session_id": "chat-ANDEN"}) == "not_found"
    assert tt.merge_client_report(OWNER, "w", {**_client_body(), "run_id": "visible-r1", "session_id": "chat-1"}) == "ok"


def test_et_husket_alias_genbevises_ved_hvert_opslag_og_taelles_ikke_naar_det_bliver_tvetydigt(server, eventlog):
    """Codex: efter rel.alias(andet_id, wrapper) gav rel.log_run_id korrekt None, men _for_run gav stadig den gamle tidslinje fra _INNER."""
    eventlog("visible-wrapper", "chat-1", inner="visible-indre")
    tl = tt.begin_request(TRACE, owner=OWNER, workspace="w", session_id="chat-1")
    tt.bind_run("visible-wrapper", attached=False)
    with run_identity_scope("visible-indre"):
        assert tt._for_run() is tl and tt._INNER == {"visible-indre": tl}
        eventlog.rel.alias("visible-andet", "visible-wrapper")  # nu peger to eksterne id'er mod samme log: tvetydigt
        eventlog.rel._ALIASER_OMVENDT["visible-wrapper"] = "visible-andet"
        assert tt._for_run() is None
        assert tt._INNER == {}  # og den gamle binding er fjernet, ikke bare ignoreret


def test_en_samtidig_finish_under_aliasverifikationen_efterlader_ingen_binding(server, eventlog, monkeypatch):
    eventlog("visible-wrapper", "chat-1", inner="visible-indre")
    tt.begin_request(TRACE, owner=OWNER, workspace="w", session_id="chat-1")
    tt.bind_run("visible-wrapper", attached=False)
    real = eventlog.rel.log_run_id

    def racing(run_id, *, session_id=""):
        out = real(run_id, session_id=session_id)
        tt.finish("visible-wrapper")  # runnet slutter netop mens aliaset bevises
        return out

    monkeypatch.setattr(eventlog.rel, "log_run_id", racing)
    with run_identity_scope("visible-indre"):
        assert tt._for_run() is None
    assert tt._INNER == {} and tt._LIVE == {}


def test_et_genbrugt_spor_id_i_et_nyt_run_arver_aldrig_det_forrige_runs_klientdel():
    """Codex: nyt run_id under samme ejer og trace_id arvede det gamle runs marks_ms."""
    _finished(TRACE, OWNER, "visible-gammel")
    assert tt.merge_client_report(OWNER, "w", {**_client_body(), "run_id": "visible-gammel"}) == "ok"
    assert tt.read_ttft(OWNER, "w")["reports"][0]["marks_ms"]["c3"] == 930.0

    _finished(TRACE, OWNER, "visible-ny")  # samme ejer, SAMME trace_id, nyt run
    (doc,) = tt.read_ttft(OWNER, "w")["reports"]
    assert doc["run_id"] == "visible-ny"
    assert doc["marks_ms"] is None and doc["client"] is None and doc["matched"] is None and doc["flags"] is None
    # og det gamle runs kvittering rammer ikke længere noget
    assert tt.merge_client_report(OWNER, "w", {**_client_body(), "run_id": "visible-gammel"}) == "not_found"
    assert tt.merge_client_report(OWNER, "w", {**_client_body(), "run_id": "visible-ny"}) == "ok"


def test_uden_en_svartekst_fra_udbyderen_faar_ingen_ramme_jarvis_tt():
    with run_identity_scope("visible-r1"):
        _begin()  # ingen fysisk forsøg med s4x
    d = _frame("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "lokal tekst"}})
    out = asyncio.run(_drain(tt.wrap_stream(_source([d]), "visible-r1")))
    assert out == [d]


def test_s5_og_s5_end_stemples_paa_forsoeget_og_posten_gemmes_ved_slut():
    with run_identity_scope("visible-r1"):
        tl = _begin()
        att = tl.new_attempt("httpx", "")
        att.marks["s4x"] = time.monotonic()
    d = _frame("content_block_delta", {"type": "content_block_delta", "index": 2, "delta": {"type": "text_delta", "text": "x"}})

    async def run():
        gen = tt.wrap_stream(_source([d, d]), "visible-r1")
        first = await gen.__anext__()
        assert "s5" in att.marks and "s5_end" not in att.marks  # rammen er ved at blive skrevet
        await asyncio.sleep(0.01)
        second = await gen.__anext__()  # transporten har taget den første: skrivningen er færdig
        assert "s5_end" in att.marks and att.marks["s5_end"] - att.marks["s5"] >= 0.01
        await gen.aclose()
        return first, second

    first, second = asyncio.run(run())
    assert _data(first)["jarvis_tt"]["seq"] == 1 and "jarvis_tt" not in _data(second)  # kun den FØRSTE tekst bærer markøren
    doc = tt.read_ttft(OWNER, "w")["reports"][0]
    row = doc["attempts"][0]
    assert (row["block"], row["seq"]) == (2, 1) and row["s5"] is not None and row["s5_end"] >= row["s5"]
    assert "visible-r1" not in tt._LIVE


def test_uden_en_tidslinje_er_wrap_stream_det_samme_objekt_og_ikke_et_ekstra_led():
    src = _source(["x"])
    assert tt.wrap_stream(src, "visible-ingen") is src  # ingen ændret oprydning for en afbrudt forbindelse


def _closing_source(log, frames):
    async def gen():
        try:
            for f in frames:
                yield f
        finally:
            log.append("kilde lukket")  # fx rel.subscriber_closed i den rigtige strøm
    return gen()


def test_kilden_lukkes_ved_normal_slutning_og_ved_afbrudt_forbindelse():
    """Lukningen måles MENS loopet kører: ``asyncio.run`` lukker ellers alle efterladte generatorer ved nedlukningen og skjuler en manglende aclose."""
    with run_identity_scope("visible-r1"):
        _begin()
    log: list[str] = []

    async def normal():
        await _drain(tt.wrap_stream(_closing_source(log, ["a", "b"]), "visible-r1"))
        assert log == ["kilde lukket"]

    asyncio.run(normal())

    with run_identity_scope("visible-r2"):
        _begin(run_id="visible-r2")
    log.clear()

    async def disconnect():
        gen = tt.wrap_stream(_closing_source(log, ["a", "b", "c"]), "visible-r2")
        await gen.__anext__()
        await gen.aclose()  # klienten forsvandt midt i strømmen
        assert log == ["kilde lukket"]  # lukket NU, ikke først når loopet lukkes

    asyncio.run(disconnect())
    assert "visible-r2" not in tt._LIVE  # og tidslinjen er frigivet og gemt


def test_en_start_der_ikke_lykkes_efterlader_ikke_en_tidligere_forespoergsels_tidslinje(monkeypatch):
    first = tt.begin_request(TRACE, owner=OWNER, workspace="w", session_id="s")
    assert tt.current_request() is first
    assert tt.begin_request(TRACE, owner="", workspace="w", session_id="s") is None
    assert tt.current_request() is None  # ellers ville bind_run knytte den GAMLE tidslinje til et nyt run
    monkeypatch.setattr(tt, "enabled", lambda: False)
    tt.begin_request(TRACE, owner=OWNER, workspace="w", session_id="s")
    assert tt.current_request() is None


def test_s1_er_foerste_gang_arbejdstraaden_begynder_og_overskrives_aldrig():
    with run_identity_scope("visible-r1"):
        tl = _begin()
        tt.on_model_attempt_begin()
        first = tl.s1
        time.sleep(0.01)
        tt.on_model_attempt_begin()
        assert tl.s1 == first and first is not None


def test_et_nyt_logisk_forsoeg_nulstiller_et_haengende_forsoeg():
    with run_identity_scope("visible-r1"):
        _begin()
        tt.urllib_begin(history_count=1, tool_count=0, body_bytes=10)
        assert tt.current_attempt() is not None
        tt.on_model_attempt_begin()
        assert tt.current_attempt() is None  # ellers kunne et første-stempel lande på en forbi­gået runde


def test_bytes_rammer_og_ikke_json_rammer_passerer_uden_at_vaelte_noget():
    with run_identity_scope("visible-r1"):
        tl = _begin()
        tl.new_attempt("httpx", "").marks["s4x"] = time.monotonic()
    weird = ["data: ikke json\n\n", b"event: x\ndata: {}\n\n", "text_delta uden data\n\n"]
    out = asyncio.run(_drain(tt.wrap_stream(_source(weird), "visible-r1")))
    assert out == weird


# ── lager, ejerafgrænsning og klientens del ──────────────────────────────────

def _finished(trace=TRACE, owner=OWNER, run_id="visible-r1", s5=True):
    with run_identity_scope(run_id):
        tl = tt.begin_request(trace, owner=owner, workspace="w", session_id="chat-1")
        tt.bind_run(run_id, attached=False)
        att = tl.new_attempt("httpx", "")
        att.marks["s4x"] = tl.t0 + 0.5
        if s5:
            att.marks["s5"] = tl.t0 + 0.6
            att.block, att.seq = 1, 3
    tt.finish(run_id)
    return tl


def test_posten_gemmes_ejerafgraenset_og_nyeste_foerst():
    _finished(TRACE, OWNER, "visible-a")
    time.sleep(0.01)
    _finished("tt_" + "B" * 22, OWNER, "visible-b")
    _finished("tt_" + "C" * 22, OTHER, "visible-c")
    mine = tt.read_ttft(OWNER, "w")
    assert [r["trace_id"] for r in mine["reports"]] == ["tt_" + "B" * 22, TRACE]
    assert mine["enabled"] is True and mine["version"] == 1
    assert [r["trace_id"] for r in tt.read_ttft(OTHER, "w")["reports"]] == ["tt_" + "C" * 22]
    assert tt.read_ttft("", "w")["reports"] == [] and tt.read_ttft("ukendt", "w")["reports"] == []


def test_gamle_poster_udloeber_og_loftet_taeller_som_tabt(monkeypatch):
    monkeypatch.setattr(tt, "MAX_PER_OWNER", 3)
    for i in range(5):
        _finished("tt_" + str(i) * 22, OWNER, f"visible-{i}")
        time.sleep(0.002)
    out = tt.read_ttft(OWNER, "w")
    assert len(out["reports"]) == 3 and out["lost"] == 2
    monkeypatch.setattr(tt, "TTL_S", -1)
    assert tt.read_ttft(OWNER, "w")["reports"] == []


def _client_body(**over):
    body = {"session_id": "chat-1", "run_id": "visible-r1", "trace_id": TRACE,
            "client": {"type": "desk", "build": "testbuild", "mode": "code"},
            "marks_ms": {"c1": 40.0, "c2": 900.0, "c3": 930.0, "processed": 905.0, "commit": 915.0},
            "matched": {"attempt": 0, "block": 1, "seq": 3},
            "flags": {"hidden": False, "reconnect": False, "replay": False, "out_of_view": False, "late": False}}
    body.update(over)
    return body


def test_klientens_del_flettes_ind_og_resten_regnes_kun_som_samlet_rest():
    _finished()
    assert tt.merge_client_report(OWNER, "w", _client_body()) == "ok"
    doc = tt.read_ttft(OWNER, "w")["reports"][0]
    assert doc["client"] == {"type": "desk", "mode": "code", "build": "testbuild"}
    assert doc["marks_ms"]["c2"] == 900.0 and doc["matched"] == {"attempt": 0, "block": 1, "seq": 3}
    assert set(doc["flags"]) == {"hidden", "reconnect", "replay", "out_of_view", "late"}
    # (C2 - C1) - (S5 - S0) = (900 - 40) - 600 = 260; aldrig en enkeltvejsforsinkelse
    assert doc["derived"]["transport_rest_ms"] == 260.0
    assert "one_way" not in json.dumps(doc)


def test_en_sen_server_skrivning_sletter_aldrig_klientens_del():
    tl = _finished()
    tt.merge_client_report(OWNER, "w", _client_body())
    tt._LIVE["visible-r1"] = tl
    tt.finish("visible-r1")
    assert tt.read_ttft(OWNER, "w")["reports"][0]["marks_ms"]["c3"] == 930.0


def test_uden_en_parret_ramme_er_alle_klientmaalinger_efter_c1_umaalte():
    _finished(s5=False)
    assert tt.merge_client_report(OWNER, "w", _client_body(matched=None)) == "ok"
    doc = tt.read_ttft(OWNER, "w")["reports"][0]
    assert doc["matched"] is None
    assert doc["marks_ms"] == {"c1": 40.0, "c2": None, "c3": None, "processed": None, "commit": None}
    assert doc["derived"]["transport_rest_ms"] is None


@pytest.mark.parametrize("raw,expected", [(-1, None), (True, None), ("12", None), (700_000, None), (None, None), (0, 0.0), (12.34, 12.3)])
def test_uacceptable_klientmaalinger_bliver_umaalte(raw, expected):
    _finished()
    tt.merge_client_report(OWNER, "w", _client_body(marks_ms={"c1": raw, "c2": 900.0, "c3": 930.0, "processed": 905.0, "commit": 915.0}))
    assert tt.read_ttft(OWNER, "w")["reports"][0]["marks_ms"]["c1"] == expected


@pytest.mark.parametrize("owner,body,result", [
    (OTHER, {}, "not_found"),                                              # en andens trace_id findes ikke for dig
    (OWNER, {"run_id": "visible-andet"}, "not_found"),                     # forkert run
    (OWNER, {"trace_id": "tt_" + "Z" * 22}, "not_found"),                  # ukendt spor
    (OWNER, {"trace_id": "ugyldigt"}, "invalid"),
    (OWNER, {"client": {"type": "ios", "build": "x", "mode": "code"}}, "invalid"),
    (OWNER, {"client": {"type": "desk", "build": "x", "mode": "andet"}}, "invalid"),
    ("", {}, "invalid"),
])
def test_afviste_klientrapporter_aendrer_intet(owner, body, result):
    _finished()
    before = json.dumps(tt.read_ttft(OWNER, "w")["reports"])
    assert tt.merge_client_report(owner, "w", _client_body(**body)) == result
    assert json.dumps(tt.read_ttft(OWNER, "w")["reports"]) == before


def test_klientens_flag_er_kun_sande_hvis_de_er_ægte_booleans():
    _finished()
    tt.merge_client_report(OWNER, "w", _client_body(flags={"hidden": 1, "reconnect": "true", "replay": True, "late": None}))
    flags = tt.read_ttft(OWNER, "w")["reports"][0]["flags"]
    assert flags == {"hidden": False, "reconnect": False, "replay": True, "out_of_view": False, "late": False}


def test_et_lager_der_ikke_kan_skrives_taeller_som_tabt_og_kaster_aldrig(monkeypatch):
    monkeypatch.setattr(tt, "_connect", lambda: (_ for _ in ()).throw(OSError("disk fuld")))
    with run_identity_scope("visible-r1"):
        tt.begin_request(TRACE, owner=OWNER, workspace="w", session_id="s")
        tt.bind_run("visible-r1", attached=False)
    tt.finish("visible-r1")  # må ikke kaste
    assert tt._lost == 1
    assert tt.read_ttft(OWNER, "w")["status"] == "unavailable"
    assert tt.merge_client_report(OWNER, "w", _client_body()) == "invalid"


# ── Codex' tre serverfund: workspace, tidlig kvittering, flertydig kilde ───────────────────────

def _finished_in(workspace, run, trace=TRACE):
    with run_identity_scope(run):
        tl = tt.begin_request(trace, owner=OWNER, workspace=workspace, session_id="chat-1")
        tt.bind_run(run, attached=False)
        att = tl.new_attempt("httpx", "")
        att.marks["s4x"] = tl.t0 + 0.5
        att.marks["s5"] = tl.t0 + 0.6
        att.block, att.seq = 1, 3
    tt.finish(run)


def test_en_post_i_et_workspace_er_usynlig_og_uflettelig_fra_et_andet():
    """Samme ejer i to workspaces: læsning, tidsvisning og kvittering må aldrig blande dem."""
    _finished_in("a", "visible-r1")
    assert [r["trace_id"] for r in tt.read_ttft(OWNER, "a")["reports"]] == [TRACE]
    assert tt.read_ttft(OWNER, "b")["reports"] == []
    assert len(tt.turn_reports(OWNER, "a")) == 1 and tt.turn_reports(OWNER, "b") == []
    assert tt.merge_client_report(OWNER, "b", _client_body()) == "not_found"
    assert tt.read_ttft(OWNER, "a")["reports"][0]["marks_ms"] is None  # ingen klientdel blev flettet ind


def test_samme_spor_id_i_to_workspaces_giver_to_poster():
    _finished_in("a", "visible-a")
    _finished_in("b", "visible-b")
    assert [len(tt.read_ttft(OWNER, ws)["reports"]) for ws in ("a", "b")] == [1, 1]


def test_en_kvittering_foer_den_tidlige_gemning_er_naaet_frem_giver_ok_og_ikke_404(monkeypatch):
    """Codex: en optaget executor (75 ms kø) tabte kvitteringen. Den levende tidslinje gemmes nu synkront."""
    monkeypatch.setattr(tt, "_save_soon", lambda tl: None)  # gemningen i baggrunden når aldrig frem
    with run_identity_scope("visible-r1"):
        tl = _begin()
        att = tl.new_attempt("httpx", "")
        att.marks["s4x"] = time.monotonic()
    d = _frame("content_block_delta", {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": "Hej"}})

    async def run():
        gen = tt.wrap_stream(_source([d, d]), "visible-r1")
        await gen.__anext__()
        await gen.__anext__()
        assert tt.read_ttft(OWNER, "w")["reports"] == []  # intet er gemt endnu
        assert tt.merge_client_report(OWNER, "w", _client_body(matched={"attempt": 0, "block": 1, "seq": 1})) == "ok"
        await gen.aclose()

    asyncio.run(run())
    assert tt.read_ttft(OWNER, "w")["reports"][0]["marks_ms"]["c3"] == 930.0


@pytest.mark.parametrize("owner, workspace", [(OTHER, "w"), (OWNER, "andet")])
def test_en_tidlig_kvittering_fra_en_fremmed_ejer_eller_et_andet_workspace_gemmer_og_fletter_intet(monkeypatch, owner, workspace):
    monkeypatch.setattr(tt, "_save_soon", lambda tl: None)
    with run_identity_scope("visible-r1"):
        tl = _begin()
        tl.new_attempt("httpx", "")
    assert tt.merge_client_report(owner, workspace, _client_body()) == "not_found"
    assert tt.read_ttft(OWNER, "w")["reports"] == []  # den fremmedes kvittering udløste heller ingen gemning


def test_to_ventende_forsoeg_med_tekst_goer_rammens_kilde_flertydig_og_ingen_markoer_sendes():
    with run_identity_scope("visible-r1"):
        tl = _begin()
        for _ in range(2):
            att = tl.new_attempt("httpx", "")
            att.marks["s4x"] = time.monotonic()
    d = _frame("content_block_delta", {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": "Hej"}})
    frames = asyncio.run(_drain(tt.wrap_stream(_source([d]), "visible-r1")))
    assert frames == [d]  # ingen jarvis_tt blev tilføjet
    doc = tt.read_ttft(OWNER, "w")["reports"][0]
    assert "match_ambiguous" in doc["coverage"]["missing"]
    assert all(a["s5"] is None for a in doc["attempts"])
    assert tt.turn_reports(OWNER, "w") == []  # en flertydig måling står ikke i tidsstatistikken (Codex: 125 ms fra det tilbageholdte forsøg)


def test_tidsvisningen_bruger_det_bekraeftede_forsoeg_og_ikke_det_foerste_med_tekst():
    with run_identity_scope("visible-r1"):
        tl = _begin()
        held = tl.new_attempt("httpx", "")
        held.marks["s4x"] = tl.t0 + 0.125  # tilbageholdt: aldrig skrevet til klienten
        shown = tl.new_attempt("httpx", "")
        shown.marks["s4x"] = tl.t0 + 0.9
        shown.marks["s5"] = tl.t0 + 0.95
        shown.block, shown.seq = 1, 1
    tt.finish("visible-r1")
    (report,) = tt.turn_reports(OWNER, "w")
    assert report["total_ms"] == 950 and report["outcome"] == "text"


def test_detached_followup_uses_verified_run_and_session_without_ambient_identity(eventlog, monkeypatch):
    """The generator in a fresh worker has explicit ids even if its ContextVar is empty."""
    import io
    from concurrent.futures import ThreadPoolExecutor
    from urllib.request import Request

    from core.services import visible_followup_adapters as adapters
    from core.services.run_autonomy_context import current_run_id

    eventlog("visible-wrap", "chat-1", inner="visible-inner")
    tl = _begin(run_id="visible-wrap")
    adapter = adapters.OpenAICompatFollowupAdapter(provider_id="openrouter")
    payload = json.dumps(PAYLOAD).encode()
    monkeypatch.setattr(adapter, "_build_request", lambda **kw: Request("https://example.invalid", data=payload))
    replies = []

    def respond(req, **kw):
        replies.append(req.data)
        return io.BytesIO(b'data: {"choices":[{"delta":{"content":"yes"}}]}\n\n'
                          b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\n'
                          b'data: [DONE]\n\n')

    monkeypatch.setattr(adapters.urllib_request, "urlopen", respond)

    def followup(index, session, rid):
        assert not current_run_id()
        events = list(adapter.stream_followup(
            model="m", base_messages=PAYLOAD["messages"], exchanges=[], round_index=index,
            run_id=rid, session_id=session,
        ))
        assert any(getattr(e, "delta", "") == "yes" for e in events)
        assert not current_run_id()

    with ThreadPoolExecutor(1) as pool:
        for index in range(19):
            pool.submit(followup, index, "chat-1", "visible-inner").result()
        pool.submit(followup, 19, "other", "visible-inner").result()
        pool.submit(followup, 20, "chat-1", "unrelated").result()
    assert replies == [payload] * 21
    assert len(tl.attempts) == 19
    assert [a.round_key for a in tl.attempts] == [f"followup-{n}" for n in range(1, 20)]
    for attempt in tl.attempts:
        assert attempt.marks["s2"] <= attempt.marks["s4h"] <= attempt.marks["s4x"]
        assert "s3" not in attempt.marks
        assert attempt.marks["stream_end"] >= attempt.marks["s4x"]


def test_followup_refuses_conflicting_identity_and_late_alias(eventlog):
    eventlog("visible-wrap", "chat-1", inner="inner")
    tl = _begin(run_id="visible-wrap")
    args = dict(history_count=4, tool_count=2, body_bytes=100,
                run_id="inner", session_id="chat-1", round_index=0)
    with run_identity_scope("another"):
        tt.urllib_begin(**args)
        assert not tl.attempts and tt.current_attempt() is None
    with run_identity_scope(""):
        tt.urllib_begin(**args)
        assert len(tl.attempts) == 1
        tt.finish("visible-wrap")
        tt.urllib_begin(**args)
        tt.note_first("s4x")
        assert tt.current_attempt() is None and "s4x" not in tl.attempts[0].marks


def test_post_tool_gap_is_bound_to_matching_batch_and_consumed_once(monkeypatch):
    from core.services import run_event_log
    now = [100.0]
    monkeypatch.setattr(tt, "_clock", lambda: now[0])
    tl = _begin()
    monkeypatch.setattr(run_event_log, "log_run_id", lambda rid, session_id: tl.run_id)

    def send(index, run="inner", sid="chat-1"):
        tt.urllib_begin(history_count=5, tool_count=2, body_bytes=100,
                        run_id=run, session_id=sid, round_index=index)
        return tt.current_attempt()

    batch = tt.after_tools("inner", "chat-1", 0, [{"tool_name": "run_code", "result": "PRIVATE"}])
    now[0] += .050
    batch.mark("publish")
    now[0] += .421
    batch.mark("build")
    assert send(0, sid="different") is None
    assert send(1).post_tool_ms is None
    assert send(0, run="other").post_tool_ms is None
    now[0] += .089
    assert send(0).post_tool_ms == 560
    assert send(0).post_tool_ms is None
    doc = tl.to_doc()
    row = doc["attempts"][-2]
    assert row["post_tool_ms"] == 560
    assert row["post_tool_stages_ms"] == {"publish": 50, "build": 421, "to_s2": 89}
    assert "post_tool_ms" not in doc["coverage"]["missing"]
    assert row["s3"] is None
    assert "PRIVATE" not in str(doc)

    for index, result in enumerate(([], [{"tool_name": "bash"}],
                                    [{"tool_name": "run_code", "approval_id": "approval"}]), start=2):
        tt.after_tools("inner", "chat-1", index, result)
        assert send(index).post_tool_ms is None
    batch = tt.after_tools("inner", "chat-1", 5, [{"tool_name": "run_code"}])
    batch.mark("approval")
    assert send(5).post_tool_ms is None
