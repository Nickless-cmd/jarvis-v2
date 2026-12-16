"""Gennemgående: flere flader, tidligere blokke, flere runder, skill-flade.

Den rigtige runtime og v2-oversætteren; kun provideren er erstattet. Framene
gemmes i en fixture som desk-reduceren afspiller i
``streamReducer.fladeReparation.test.ts`` — så de to sider måles mod de samme
bytes. Regenerér med ``FLADE_FIXTURE=skriv``.
"""
import json
import os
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


async def _koer(monkeypatch):
    from core.services import skill_relevance_surface as srs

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
    run = vr.VisibleRun(run_id="visible-" + "e" * 32, session_id="s-fler", lane="primary",
                        provider="deepseek", model="m", user_message="task")
    return [parse(f) async for f in translate_to_v2(
        vr._stream_visible_run(run), run_id=run.run_id, session_id=run.session_id)]


def _udsnit(frames: list, gemt: list[dict]) -> dict:
    """Det klienten bygger blokke af, uden tilfældige id'er."""
    ids: dict[str, str] = {}
    behold = []
    for event, data in frames:
        if event == "system_event":
            if data.get("kind") not in {"skill_surface", "scan_correction"}:
                continue
            if data["kind"] == "scan_correction":
                sid = data["payload"]["surface_id"]
                data["payload"]["surface_id"] = ids.setdefault(sid, f"surface-{len(ids) + 1}")
        elif event not in {"message_start", "content_block_start",
                           "content_block_delta", "content_block_stop"}:
            continue
        blok = data.get("content_block") or {}
        if blok.get("type") == "tool_result":  # værktøjets udfald er ikke emnet og varierer
            blok.update(status="done", content="", is_error=False)
        behold.append(data)
    return {"frames": behold,
            "gemt": [{"type": b["type"], **({"text": b["text"]} if "text" in b else {})}
                     for b in gemt if b["type"] in {"text", "skill_surface"}]}


@pytest.mark.asyncio
@pytest.mark.parametrize("pilot", [True, False])
async def test_flere_flader_og_runder_rettes_baade_live_og_gemt(runtime, monkeypatch, pilot):
    from core.services import flade_render_ack_state as ack

    monkeypatch.setattr(ack, "enabled", lambda: pilot)
    frames = await _koer(monkeypatch)
    ud = _udsnit(frames, runtime[-1][1]["blocks"])

    rettelser = [f["payload"] for f in ud["frames"] if f.get("kind") == "scan_correction"]
    assert [r["surface_id"] for r in rettelser] == [f"surface-{n}" for n in range(1, 5)]
    # To flader i samme blok, og én i hver af de to senere runder.
    assert rettelser[0]["block_index"] == rettelser[1]["block_index"]
    assert len({r["block_index"] for r in rettelser}) == 3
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
