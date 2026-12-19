"""Gennemgående: flere flader, tidligere blokke, flere runder, skill-flade.

Den rigtige runtime og v2-oversætteren; kun provideren er erstattet. Framene
gemmes i en fixture som desk-reduceren afspiller i
``streamReducer.fladeReparation.test.ts`` — så de to sider måles mod de samme
bytes. Regenerér med ``FLADE_FIXTURE=skriv``.
"""
import json
import os
import threading
from pathlib import Path

import pytest

from core.services import visible_followup as vf, visible_runs as vr
from core.services.flade_stream_gate import _DEGRADERET
from core.services.visible_followup_events import FollowupDelta, FollowupDone, FollowupToolCalls
from core.services.visible_model_types import (
    VisibleModelDelta, VisibleModelResult, VisibleModelStreamDone, VisibleModelToolCalls,
)
from core.services.visible_runs_sse_v2 import translate_to_v2
from tests.test_visible_delivery_runtime import parse, runtime  # noqa: F401  (fixture)

FIXTURE = (Path(__file__).resolve().parent.parent
           / "apps/jarvis-desk/src/lib/__fixtures__/fladeReparation.json")
SKILL = {"type": "skill_surface", "primary": True,
         "matches": [{"name": "xlsx", "score": 1.0, "primary": True}]}


def _udefekt(titel: str) -> str:
    return '```jarvis-ui\n{"title":"%s","columns":["a"],"rows":[["1"]]}\n```' % titel


def _kald(i: str) -> list[dict]:
    return [{"id": i, "type": "function",
             "function": {"name": "read_file", "arguments": '{"path":"x"}'}}]


@pytest.fixture
def uden_baggrundsarbejde(monkeypatch):
    """Runtime'ens fire-and-forget-tråde (hukommelse, vurderinger, etiketter) startes ikke.

    De er ikke emnet, og de levede videre ind i teardown. Executor-tråde (asyncio
    ``to_thread``) rører vi ikke; til sidst bevises det at ingen anden tråd er tilbage.
    """
    foer = set(threading.enumerate())
    start = threading.Thread.start

    def kun_uden_for_core(traad):
        maal = getattr(traad, "_target", None)
        if str(getattr(maal, "__module__", "")).startswith("core."):
            return None
        return start(traad)

    monkeypatch.setattr(threading.Thread, "start", kun_uden_for_core)
    yield
    tilbage = [t for t in set(threading.enumerate()) - foer
               if not t.name.startswith(("asyncio_", "ThreadPoolExecutor", "AnyIO"))]
    assert not tilbage, tilbage


def _historik(session_id: str) -> dict:
    """Den gemte assistentbesked, hentet som klienten henter den ved genindlæsning."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from apps.api.jarvis_api.routes.chat import router

    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as client:
        svar = client.get(f"/chat/sessions/{session_id}")
    assert svar.status_code == 200, svar.text
    beskeder = svar.json()["session"]["messages"]
    return next(m for m in reversed(beskeder) if m["role"] == "assistant")


async def _koer(monkeypatch):
    from core.services import chat_sessions, visible_runs_outcomes
    from core.services import skill_relevance_surface as srs

    monkeypatch.setattr(vr, "_persist_session_assistant_message",
                        visible_runs_outcomes._persist_session_assistant_message)
    monkeypatch.setattr(vr, "append_chat_message", chat_sessions.append_chat_message)
    session_id = chat_sessions.create_chat_session()["id"]

    monkeypatch.setattr(srs, "skill_flade_event", lambda _: dict(SKILL))
    runde = []

    def first_pass(**kw):
        # Fasemarkøren fjernes efter gaten: gatens tegnoffsets passer derfor ikke på turen.
        yield VisibleModelDelta("[[jarvis:commentary]]\n")
        yield VisibleModelDelta(f"Et 😀.\n{_udefekt('A')}\nmidt\n{_udefekt('B')}\nslut1.")
        yield VisibleModelToolCalls(_kald("a"))
        yield VisibleModelStreamDone(VisibleModelResult("x", 1, 1, 0))

    def followup(**kw):
        runde.append(1)
        if len(runde) == 1:
            tekst = f"To.\n{_udefekt('C')}\nslut2."
            yield FollowupDelta(tekst)
            yield FollowupToolCalls(tool_calls=_kald("b"))
        else:
            tekst = f"Tre.\n{_udefekt('D')}\nslut3." if len(runde) == 2 else "Slutsvar."
            yield FollowupDelta(tekst)
        yield FollowupDone(tekst)

    monkeypatch.setattr(vr, "stream_visible_model", first_pass)
    monkeypatch.setattr(vf, "stream_visible_followup", followup)
    run = vr.VisibleRun(run_id="visible-" + "e" * 32, session_id=session_id, lane="primary",
                        provider="deepseek", model="m", user_message="task")
    frames = [parse(f) async for f in translate_to_v2(
        vr._stream_visible_run(run), run_id=run.run_id, session_id=run.session_id)]
    return frames, _historik(session_id)


def _udsnit(frames: list, besked: dict) -> dict:
    """Det klienten bygger blokke af, live og ved genindlæsning, uden tilfældige id'er."""
    ids: dict[str, str] = {}
    blokke: dict[str, str] = {}

    def flade(sid: str) -> str:
        return ids.setdefault(sid, f"surface-{len(ids) + 1}")

    def blok_id(bid: str) -> str:
        return blokke.setdefault(bid, f"blk_{len(blokke) + 1}")

    behold = []
    for event, data in frames:
        if event == "system_event":
            if data.get("kind") not in {"skill_surface", "scan_correction"}:
                continue
            if data["kind"] == "scan_correction":
                data["payload"]["surface_id"] = flade(data["payload"]["surface_id"])
                data["payload"]["block_id"] = blok_id(data["payload"]["block_id"])
        elif event not in {"message_start", "content_block_start",
                           "content_block_delta", "content_block_stop"}:
            continue
        if event == "message_start":
            data["message"]["session_id"] = "s-fler"
        blok = data.get("content_block") or {}
        if blok.get("type") == "tool_result":  # værktøjets udfald er ikke emnet og varierer
            blok.update(status="done", content="", is_error=False)
        if blok.get("blok_id"):
            blok["blok_id"] = blok_id(blok["blok_id"])
        behold.append(data)
    gemt = []
    for b in besked["content_json"]:
        if b["type"] == "tool_result":
            b = {**b, "status": "done", "content": "", "is_error": False}
        if b.get("flade_bindinger"):
            b = {**b, "flade_bindinger": [
                {**f, "surface_id": flade(f["surface_id"]),
                 **({"blok_id": blok_id(f["blok_id"])} if f.get("blok_id") else {})}
                for f in b["flade_bindinger"]]}
        if b.get("blok_id"):  # samme normalisering som framenes: identiteten er den samme
            b = {**b, "blok_id": blok_id(b["blok_id"])}
        gemt.append(b)
    # ``gemt`` + ``indhold`` er beskeden præcis som historik-API'et leverer den.
    return {"frames": behold, "indhold": besked["content"], "gemt": gemt}


@pytest.mark.asyncio
@pytest.mark.parametrize("pilot", [True, False])
async def test_flere_flader_og_runder_rettes_baade_live_og_gemt(
        isolated_runtime, runtime, uden_baggrundsarbejde, monkeypatch, pilot):
    from core.services import flade_render_ack_state as ack

    monkeypatch.setattr(ack, "enabled", lambda: pilot)
    frames, besked = await _koer(monkeypatch)
    ud = _udsnit(frames, besked)

    rettelser = [f["payload"] for f in ud["frames"] if f.get("kind") == "scan_correction"]
    assert [r["surface_id"] for r in rettelser] == [f"surface-{n}" for n in range(1, 5)]
    # To flader i samme blok, og én i hver af de to senere runder.
    assert rettelser[0]["block_index"] == rettelser[1]["block_index"]
    assert len({r["block_index"] for r in rettelser}) == 3
    # Blokidentiteten: rettelsen peger på en blok som strømmen selv har født med det id,
    # og den gemte tur grupperer de samme flader i de samme blokke.
    foedt = [f["content_block"]["blok_id"] for f in ud["frames"]
             if f.get("type") == "content_block_start" and f["content_block"]["type"] == "text"]
    live: dict[str, list[str]] = {}
    for r in rettelser:
        assert r["block_id"] in foedt
        live.setdefault(r["block_id"], []).append(r["surface_id"])
    bundet = [[f["surface_id"] for f in b["flade_bindinger"]]
              for b in ud["gemt"] if b.get("flade_bindinger")]
    assert bundet == list(live.values())
    assert not any("nr" in f for b in ud["gemt"] for f in b.get("flade_bindinger", []))
    assert ud["gemt"][0]["type"] == "skill_surface"
    tekster = [b["text"] for b in ud["gemt"] if b["type"] == "text"]
    assert len(tekster) == 3 and _DEGRADERET not in "".join(tekster)
    assert [t.count('"type":"table"') for t in tekster] == [2, 1, 1]

    # Framenes pakning (hjerteslag, run-id) må variere; indholdet må ikke.
    faktisk = json.loads(json.dumps(ud, ensure_ascii=False))
    if os.environ.get("FLADE_FIXTURE") == "skriv":
        FIXTURE.write_text(json.dumps(faktisk, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    assert faktisk == json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_kasseret_rundeforsoeg_tager_sine_fejlposter_med():
    from core.services.flade_stream_gate import FladeReleaseGate
    from core.services.visible_turn_accumulator import TurnAccumulator

    turn = TurnAccumulator(content_protocol=True)
    gate = FladeReleaseGate(run_id="r", fail_closed=True, fejlsink=turn.flade_fejl_arbejde)
    turn.add_text(gate.feed(_udefekt("A") + "\n"))
    turn.mark_round_partial()
    turn.add_text(gate.feed(_udefekt("kasseret") + "\n"))
    turn.discard_round_partial()
    assert [f.blok for f in turn.flade_fejl_arbejde] == [_udefekt("A")]


def test_bar_blok_der_foerst_frigives_ved_flush_faar_identitet_uden_pilot():
    from core.services.flade_stream_gate import FladeReleaseGate

    poster: list = []
    gate = FladeReleaseGate(run_id="r", fail_closed=True, fejlsink=poster)
    foer = gate.feed_structured('jarvis-ui\n{"title":"Tal","columns":["a"],"rows":[["1"]]}')
    sidst = gate.flush_structured()
    assert foer.text == "" and sidst.text == _DEGRADERET
    assert [(d.surface_id, d.start, d.end) for d in sidst.degradations] == [
        (poster[0].surface_id, 0, len(_DEGRADERET))]
    assert poster[0].surface_id and not sidst.surfaces


def test_reparation_foelger_bindingen_ikke_markoerens_loebenummer():
    """En markør uden identitet (skrevet som prosa) foran fladen må ikke få reparationen."""
    from core.services.flade_runde_repair import _indsaet
    from core.services.flade_stream_gate import FladeReleaseGate
    from core.services.visible_turn_accumulator import TurnAccumulator

    turn = TurnAccumulator(content_protocol=True)
    gate = FladeReleaseGate(run_id="r", fail_closed=True, fejlsink=turn.flade_fejl_arbejde)
    for tekst in (f"Citat: {_DEGRADERET}\n", _udefekt("A") + "\n", _udefekt("B") + "\n"):
        ud = gate.feed_structured(tekst)
        turn.add_text(ud.text, ud.degradations)
    blok, = turn.arbejds_tekstblokke()
    a, b = (f.surface_id for f in turn.flade_fejl_arbejde)
    assert [(x["surface_id"], x["nr"]) for x in blok["flade_bindinger"]] == [(a, 1), (b, 2)]

    tekst, bindinger = _indsaet(blok["text"], blok["flade_bindinger"], {b: "ny B"})
    assert tekst == f"Citat: {_DEGRADERET}\n{_DEGRADERET}\nny B\n"
    tekst, bindinger = _indsaet(tekst, bindinger, {a: "ny A"})
    assert tekst == f"Citat: {_DEGRADERET}\nny A\nny B\n"
    assert [x["surface_id"] for x in bindinger] == [a, b] and not any("nr" in x for x in bindinger)


def test_terminal_levering_binder_markoeren_til_sin_flade():
    from core.services.flade_stream_gate import FladeReleaseGate
    from core.services.visible_turn_accumulator import TurnAccumulator

    turn = TurnAccumulator(content_protocol=True)
    gate = FladeReleaseGate(run_id="r", fail_closed=True, fejlsink=turn.flade_fejl_levering)
    for tekst in ("Svar.\n", _udefekt("A") + "\n"):
        ud = gate.feed_structured(tekst)
        turn.add_delivery_text(ud.text, ud.degradations)
    assert turn.flade_bindinger_levering == [
        {"surface_id": turn.flade_fejl_levering[0].surface_id, "revision": 1, "nr": 0}]
    assert turn.build_blocks("")[-1]["flade_bindinger"] == turn.flade_bindinger_levering
