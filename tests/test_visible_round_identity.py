"""Autoritativ rundeidentitet: fødsel, translator-stempling, replay, afbrydelse og persistens."""
from __future__ import annotations

import json
import re

import pytest

from core.services.visible_round_identity import begin_round, round_key
from core.services.visible_run_wire import round_start
from core.services.visible_runs_sse_v2 import translate_to_v2
from core.services.visible_turn_accumulator import TurnAccumulator

RUN = "visible-r"


def _ev(name: str, **p) -> str:
    return f"event: {name}\ndata: {json.dumps({'run_id': RUN, **p}, ensure_ascii=False)}\n\n"


def _tool(tid: str) -> list[str]:
    return [
        _ev("working_step", type="working_step", action="bash", tool_id=tid, er_vaerktoej=True, status="running", detail="k"),
        _ev("capability", capability_id=tid, capability_name="bash", status="executed", result_text="ok", type="capability"),
    ]


async def _frames(items: list[str]) -> list[tuple[str, dict]]:
    async def gen():
        for i in items:
            yield i
    ud = []
    async for f in translate_to_v2(gen(), run_id=RUN, ping_interval_s=999):
        m = re.match(r"event:\s*(\S+)\ndata:\s*([^\n]+)\n\n", f)
        if m:
            ud.append((m.group(1), json.loads(m.group(2))))
    return ud


def _starts(frames):
    return [(d["content_block"]["type"], d["content_block"].get("round_key")) for n, d in frames if n == "content_block_start"]


def _rs(n: int) -> str:
    return round_start(RUN, round_key(RUN, n), n)


def test_begin_round_er_idempotent_og_stempler_akkumulatoren():
    turn = TurnAccumulator()
    f1 = begin_round(RUN, turn, 0)
    assert "event: round_start" in f1 and round_key(RUN, 0) in f1
    assert begin_round(RUN, turn, 0) == ""  # replay/genforbindelse: ingen ny frame
    turn.add_thinking("t")
    f2 = begin_round(RUN, turn, 1)
    assert f2 and turn.round_key == round_key(RUN, 1)
    assert begin_round(RUN, turn, 0) == ""  # en kendt runde flytter ikke den aktuelle
    assert turn.round_key == round_key(RUN, 1)


@pytest.mark.asyncio
async def test_translatoren_stempler_alle_blokke_med_rundens_id():
    frames = await _frames([
        _ev("run", status="started"), _rs(0),
        _ev("reasoning_delta", delta="t1"), _ev("delta", delta="Jeg læser. ", phase=None),
        *_tool("c0"), _ev("round_complete", round_id="c0", tool_use_ids=["c0"]),
        _rs(1), _ev("reasoning_delta", delta="t2"), *_tool("c1"), *_tool("c2"),
        _ev("round_complete", round_id="c1", tool_use_ids=["c1", "c2"]),
        _rs(2), _ev("reasoning_delta", delta="t3"), _ev("delivery_committed"),
        _ev("delta", delta="ok", phase="final_answer", delivery="terminal"), _ev("done", status="completed"),
    ])
    r0, r1, r2 = (round_key(RUN, n) for n in range(3))
    assert _starts(frames) == [
        ("thinking", r0), ("text", r0), ("tool_use", r0), ("tool_result", r0),
        ("thinking", r1), ("tool_use", r1), ("tool_result", r1), ("tool_use", r1), ("tool_result", r1),  # parallelle kald: samme runde
        ("thinking", r2), ("text", r2),                          # runde uden værktøjskald: egen identitet
    ]
    rc = [d["payload"] for n, d in frames if n == "system_event" and d["kind"] == "round_complete"]
    assert [p["round_key"] for p in rc] == [r0, r1]              # mekanisk afslutning, stemplet med rundens identitet
    assert [p["round_id"] for p in rc] == ["c0", "c1"]           # round_id uændret (bagudkompatibelt)


@pytest.mark.asyncio
async def test_replay_og_genforbindelse_genstarter_ikke_runden():
    frames = await _frames([
        _ev("run", status="started"), _rs(0), _ev("reasoning_delta", delta="a"),
        _rs(0), _rs(0),                                         # replay af samme fødsel
        _ev("reasoning_delta", delta="b"), _ev("delta", delta="x", phase="final_answer", delivery="terminal"),
    ])
    sys_starts = [d["payload"] for n, d in frames if n == "system_event" and d["kind"] == "round_start"]
    assert len(sys_starts) == 1
    assert [t for t, _ in _starts(frames)].count("thinking") == 1   # blokken blev ikke lukket og genåbnet af replay


@pytest.mark.asyncio
async def test_sidste_runde_kan_slutte_uden_efterfoelgende_round_start_ogsaa_ved_afbrydelse():
    # Afbrudt midt i runde 1: ingen round_complete og ingen round_start efter. Blokkene bærer stadig deres runde.
    frames = await _frames([_ev("run", status="started"), _rs(0), *_tool("c0"), _ev("round_complete", round_id="c0", tool_use_ids=["c0"]),
                            _rs(1), _ev("reasoning_delta", delta="tænker"), _ev("done", status="cancelled")])
    assert _starts(frames) == [("tool_use", round_key(RUN, 0)), ("tool_result", round_key(RUN, 0)), ("thinking", round_key(RUN, 1))]
    assert any(n == "message_stop" for n, _ in frames)


@pytest.mark.asyncio
async def test_ældre_server_uden_round_start_giver_ingen_stempling():
    frames = await _frames([_ev("run", status="started"), _ev("reasoning_delta", delta="t"), *_tool("c0"),
                            _ev("round_complete", round_id="c0", tool_use_ids=["c0"]), _ev("done", status="completed")])
    assert all(k is None for _, k in _starts(frames))
    rc = [d["payload"] for n, d in frames if n == "system_event" and d["kind"] == "round_complete"]
    assert "round_key" not in rc[0]


def test_persistens_bevarer_runde_og_kronologi_i_blokkene():
    turn = TurnAccumulator()
    begin_round(RUN, turn, 0)
    turn.add_thinking("t1"); turn.note_text(); turn.add_text("Jeg læser. "); turn.close_segment()
    call = {"id": "c0", "function": {"name": "bash", "arguments": {}}}
    turn.note_tool(call)

    class R:  # minimal ToolResult-form
        tool_call_id = "c0"; status = "completed"; content = "ok"
    turn.add_tools([call], [R()])
    begin_round(RUN, turn, 1)
    turn.add_thinking("t2")
    c1 = {"id": "c1", "function": {"name": "bash", "arguments": {}}}
    c2 = {"id": "c2", "function": {"name": "bash", "arguments": {}}}
    turn.note_tool(c1); turn.note_tool(c2)

    class R1(R):
        tool_call_id = "c1"
    class R2(R):
        tool_call_id = "c2"
    turn.add_tools([c1, c2], [R1(), R2()])
    begin_round(RUN, turn, 2)
    turn.note_text(); turn.add_text("Færdigt.")
    blocks = turn.build_blocks("Færdigt.")
    fra = [(b["type"], b.get("round_key")) for b in blocks if b["type"] in ("thinking", "text", "tool_use", "tool_result")]
    r0, r1, r2 = (round_key(RUN, n) for n in range(3))
    assert fra == [("thinking", r0), ("text", r0), ("tool_use", r0), ("tool_result", r0),
                   ("thinking", r1), ("tool_use", r1), ("tool_result", r1), ("tool_use", r1), ("tool_result", r1),
                   ("text", r2)]


def test_uden_runder_er_blokformen_uændret():
    turn = TurnAccumulator()
    turn.add_thinking("t"); turn.note_text(); turn.add_text("svar")
    assert all("round_key" not in b for b in turn.build_blocks("svar"))


@pytest.mark.asyncio
async def test_working_step_baerer_rundens_identitet_og_et_forsinket_step_flytter_sig_ikke():
    ws = lambda tid, status="running", detail="k": _ev("working_step", type="working_step", action="bash", tool_id=tid, er_vaerktoej=True, status=status, detail=detail)
    frames = await _frames([
        _ev("run", status="started"), _rs(0), ws("c0"),
        _ev("working_step", type="working_step", action="thinking", detail="Tænker"),           # uden kald: den aktuelle runde
        _ev("round_complete", round_id="c0", tool_use_ids=["c0"]),
        _rs(1), ws("c1"),
        ws("c0", status="done", detail="forsinket fra runde 0"),                                 # forsinket step for runde 0, efter runde 1 er født
        _ev("done", status="completed"),
    ])
    steps = [d["payload"] for n, d in frames if n == "system_event" and d["kind"] == "working_step"]
    r0, r1 = round_key(RUN, 0), round_key(RUN, 1)
    assert [(p.get("tool_id"), p.get("round_key")) for p in steps] == [("c0", r0), (None, r0), ("c1", r1), ("c0", r0)]


@pytest.mark.asyncio
async def test_reused_call_id_is_announced_once_per_round_and_keeps_both_results():
    early, late = (round_key(RUN, n) for n in range(2))
    start, result = _tool("repeat")
    frames = await _frames([
        _ev("run", status="started"), _rs(0), start, start, result,
        _ev("round_complete", tool_use_ids=["repeat"]), _rs(1), start,
        _ev("tool_output_delta", tool_use_id="repeat", seq=1, chunk="second"),
        _ev("working_step", tool_id="repeat", round_key=early, status="done", detail="late"),
        result, _ev("done", status="completed"),
    ])
    assert _starts(frames) == [
        ("tool_use", early), ("tool_result", early),
        ("tool_use", late), ("tool_result", late),
    ]
    events = [d for n, d in frames if n == "system_event"]
    assert [d["payload"].get("round_key") for d in events if d["kind"] == "tool_result"] == [early, late]
    assert [d["payload"].get("round_key") for d in events if d["kind"] == "tool_output_delta"] == [late]
    assert [d["payload"].get("round_key") for d in events if d["kind"] == "working_step"] == [
        early, early, late, early]


@pytest.mark.asyncio
async def test_delayed_result_and_denial_keep_their_own_announced_round():
    start, _ = _tool("first")
    early, late = (round_key(RUN, n) for n in range(2))
    frames = await _frames([
        _ev("run", status="started"), _rs(0), start, _rs(1), _tool("second")[0],
        _ev("capability", type="tool_result", capability_id="first", tool="bash",
            round_key=early, status="ok", result_text="late"),
        _ev("capability", type="tool_denied", capability_id="second", tool="bash"),
        _ev("done", status="completed"),
    ])
    assert _starts(frames) == [("tool_use", early), ("tool_use", late), ("tool_result", early)]
    results = [d["payload"] for n, d in frames if n == "system_event" and d["kind"] == "tool_result"]
    assert [(r["status"], r.get("round_key")) for r in results] == [("ok", early), ("denied", late)]


@pytest.mark.asyncio
async def test_result_without_announcement_can_reuse_a_finished_id_in_a_new_round():
    start, result = _tool("repeat")
    frames = await _frames([
        _ev("run", status="started"), _rs(0), start, result,
        _ev("round_complete", tool_use_ids=["repeat"]), _rs(1), result,
        _ev("done", status="completed"),
    ])
    assert _starts(frames) == [
        (kind, round_key(RUN, n)) for n in (0, 1) for kind in ("tool_use", "tool_result")
    ]


@pytest.mark.asyncio
async def test_unannounced_denial_cannot_overwrite_a_completed_earlier_round():
    frames = await _frames([
        _ev("run", status="started"), _rs(0), *_tool("same"), _rs(1),
        _ev("capability", type="tool_denied", capability_id="same", tool="bash"),
        _ev("done", status="completed"),
    ])
    results = [d["payload"] for n, d in frames if n == "system_event" and d["kind"] == "tool_result"]
    assert [(r["status"], r.get("round_key")) for r in results] == [("executed", round_key(RUN, 0))]
