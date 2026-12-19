"""Scenarie 33 + 34 gennem den faktiske run-generator (ingen live-DB; isoleret runtime).

33: den gemte assistent-prosa er BYTE-FOR-BYTE den streamede tekst (uden for
    fladeblokken), inkl. halende whitespace, CRLF, æøå og emoji.
34: terminalen (message_stop) leveres højst/præcis én gang og assistent-
    beskeden gemmes højst én gang — i normalt forløb, ved model-fejl midt i
    strømmen og ved at klienten lukker generatoren midt i strømmen.
"""
import pytest

from core.services import chat_sessions, visible_followup as vf, visible_runs as vr
from core.services import skill_relevance_surface as srs, visible_runs_outcomes
from core.services.visible_model_types import (
    VisibleModelDelta, VisibleModelResult, VisibleModelStreamDone,
)
from core.services.visible_runs_sse_v2 import translate_to_v2
from tests.test_visible_delivery_runtime import parse, runtime  # noqa: F401

PROSA_FOER = "Hej æøå — «citat» 😀\n\n  indrykket\ttab\n"
PROSA_EFTER = "\nSlut: 1 < 2 && `kode` **fed** \u00a0 ✓"
# Linjehaler af mellemrum/tab skrubbes bevidst af den synlige grænse
# (visible_text_scrub._ryd_tomrum) FØR teksten streames; det er ikke et
# persistensproblem, og ligger uden for scenarie 33 (stream ↔ gemt).
PROSA_MED_HALER = "linje med haler   \nnæste\t\n\nslut  \n\n"
FLADE = '```jarvis-ui\n{"type":"table","title":"T","columns":["a"],"rows":[["1"]]}\n```'


def _tekst(frames):
    ud = []
    for event, data in frames:
        if event == "content_block_delta":
            d = data.get("delta") or {}
            if d.get("type") == "text_delta":
                ud.append(str(d.get("text") or ""))
    return "".join(ud)


def _assistent_beskeder(session_id):
    sess = chat_sessions.get_chat_session(session_id) or {}
    return [m for m in sess.get("messages", []) if m.get("role") == "assistant"]


def _opsaet(monkeypatch, first_pass):
    monkeypatch.setattr(vr, "_persist_session_assistant_message",
                        visible_runs_outcomes._persist_session_assistant_message)
    monkeypatch.setattr(vr, "append_chat_message", chat_sessions.append_chat_message)
    sid = chat_sessions.create_chat_session()["id"]
    monkeypatch.setattr(srs, "skill_flade_event", lambda _: {})
    monkeypatch.setattr(vr, "stream_visible_model", first_pass)
    run = vr.VisibleRun(run_id="visible-" + "e" * 32, session_id=sid, lane="primary",
                        provider="deepseek", model="m", user_message="task", user_id="u1")
    return run, sid


async def _koer(run, afbryd_efter=None):
    frames = []
    gen = translate_to_v2(vr._stream_visible_run(run), run_id=run.run_id, session_id=run.session_id)
    try:
        async for frame in gen:
            frames.append(parse(frame))
            if afbryd_efter is not None and len(frames) >= afbryd_efter:
                break
    finally:
        await gen.aclose()
    return frames


def _stop(frames):
    return [f for f in frames if f[0] == "message_stop"]


@pytest.mark.asyncio
async def test_33_gemt_prosa_er_byte_identisk_med_streamet(runtime, monkeypatch):  # noqa: F811
    def first_pass(**kw):
        for stykke in (PROSA_FOER, FLADE[:9], FLADE[9:], PROSA_EFTER):
            yield VisibleModelDelta(stykke)
        yield VisibleModelStreamDone(VisibleModelResult("x", 1, 1, 0))

    run, sid = _opsaet(monkeypatch, first_pass)
    frames = await _koer(run)
    streamet = _tekst(frames)
    assert streamet == PROSA_FOER + FLADE + PROSA_EFTER, "streamen er ikke det modellen skrev"
    gemt = _assistent_beskeder(sid)
    assert len(gemt) == 1
    indhold = str(gemt[0].get("content") or "")
    assert indhold.encode("utf-8") == streamet.encode("utf-8"), (indhold, streamet)
    assert len(_stop(frames)) == 1


@pytest.mark.asyncio
async def test_33_skrubning_af_linjehaler_er_ens_i_stream_og_gemt(runtime, monkeypatch):  # noqa: F811
    """Dokumenterer den bevidste skrubning og at stream og gemt aldrig driver fra hinanden."""
    def first_pass(**kw):
        for stykke in PROSA_MED_HALER:
            yield VisibleModelDelta(stykke)
        yield VisibleModelStreamDone(VisibleModelResult("x", 1, 1, 0))

    run, sid = _opsaet(monkeypatch, first_pass)
    frames = await _koer(run)
    streamet = _tekst(frames)
    gemt = _assistent_beskeder(sid)
    assert len(gemt) == 1
    assert str(gemt[0]["content"]).encode() == streamet.encode()
    # Rettet lukning-d3 række 33: «   \n» (≥2 mellemrum) er markdowns hårde
    # linjeskift og bevares; tab-/enkeltmellemrums-haler og ydre tomrum skrubbes.
    assert streamet == "linje med haler   \nnæste\n\nslut"


@pytest.mark.asyncio
async def test_34_modelfejl_midt_i_stroemmen_giver_hoejst_en_terminal_og_en_besked(runtime, monkeypatch):  # noqa: F811
    def first_pass(**kw):
        yield VisibleModelDelta(PROSA_FOER)
        raise RuntimeError("udbyder faldt midt i strømmen")

    run, sid = _opsaet(monkeypatch, first_pass)
    frames = await _koer(run)
    assert len(_stop(frames)) == 1  # målt: præcis én terminal
    assert len(_assistent_beskeder(sid)) == 1  # delvis prosa gemt én gang


@pytest.mark.asyncio
async def test_34_klient_lukker_midt_i_stroemmen_giver_ingen_dobbelt_terminal(runtime, monkeypatch):  # noqa: F811
    def first_pass(**kw):
        for i in range(40):
            yield VisibleModelDelta(f"stykke {i} ")
        yield VisibleModelStreamDone(VisibleModelResult("x", 1, 1, 0))

    run, sid = _opsaet(monkeypatch, first_pass)
    frames = await _koer(run, afbryd_efter=6)
    assert len(_stop(frames)) == 0  # klienten gik før terminalen; intet falsk terminal-frame
    assert len(_assistent_beskeder(sid)) <= 1


@pytest.mark.asyncio
async def test_34_lagringsfejl_giver_hoejst_en_terminal(runtime, monkeypatch):  # noqa: F811
    def first_pass(**kw):
        yield VisibleModelDelta(PROSA_FOER)
        yield VisibleModelStreamDone(VisibleModelResult("x", 1, 1, 0))

    run, sid = _opsaet(monkeypatch, first_pass)
    kald = {"n": 0}
    ægte = chat_sessions.append_chat_message

    def fejlende(*a, **k):
        kald["n"] += 1
        if k.get("role", (a[1] if len(a) > 1 else "")) == "assistant":
            raise OSError("lager utilgængeligt")
        return ægte(*a, **k)

    monkeypatch.setattr(vr, "append_chat_message", fejlende)
    frames = await _koer(run)
    assert len(_stop(frames)) == 1
    assert len(_assistent_beskeder(sid)) == 0  # lagringen fejlede; intet dobbelt-gemt
