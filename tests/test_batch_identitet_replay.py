"""Acceptrække 15, 16: batch-identitet pr. kald og ingen dubletkort ved replay.

Ingen live-DB: kun rene objekter (`_RoundExecPlan`, `to_followup_results`,
`TurnAccumulator`).
"""
from __future__ import annotations

import json

from core.services.visible_followup_results import to_followup_results
from core.services.visible_tool_exec import _RoundExecPlan
from core.services.visible_turn_accumulator import TurnAccumulator


def _kald(cid: str, navn: str = "demo") -> dict:
    return {"id": cid, "function": {"name": navn, "arguments": "{}"}}


def _ok(cid: str, tekst: str) -> dict:
    return {"call_id": cid, "tool_name": "demo", "status": "ok",
            "result_text": tekst, "result": {"status": "ok"}}


def test_batch_delvis_fejl_mapper_praecis_det_fejlende_kald():
    kald = [_kald("c1"), _kald("c2"), _kald("c3")]
    plan = _RoundExecPlan(run_id="r", round_key="r:round:0")
    for i, tc in enumerate(kald):
        plan.registrer(tc, i)
        plan.fremryk(tc["id"], "dispatchet")
    plan.saet_disposition("c1", "ok", "", result=_ok("c1", "RES-1"))
    plan.saet_disposition("c3", "ok", "", result=_ok("c3", "RES-3"))
    # c2 blev dispatchet men gav intet resultat → partial/unknown, ikke «ok»
    plan.saet_disposition("c2", "partial", "exception", result={
        "call_id": "c2", "tool_name": "demo", "status": "error",
        "result_text": "FEJL-2", "result": {"status": "error"},
    })
    data, resultater = plan.luk(lambda tc: {})
    assert [r["call_id"] for r in resultater] == ["c1", "c2", "c3"]
    assert data["disposition"]["c2"]["status"] == "partial"
    assert data["disposition"]["c1"]["status"] == data["disposition"]["c3"]["status"] == "ok"

    foelg = to_followup_results(kald, resultater, {})
    assert [(f.tool_call_id, f.status) for f in foelg] == [
        ("c1", "ok"), ("c2", "error"), ("c3", "ok")]
    acc = TurnAccumulator()
    acc.add_tools(kald, foelg)
    by_id = {r["tool_use_id"]: r for r in acc.tool_results}
    assert set(by_id) == {"c1", "c2", "c3"}
    assert by_id["c2"]["is_error"] is True and by_id["c2"]["status"] == "error"
    assert by_id["c1"]["is_error"] is False and by_id["c3"]["is_error"] is False
    assert "RES-1" in by_id["c1"]["content"] and "RES-3" in by_id["c3"]["content"]


def test_dublet_id_i_batch_forskyder_ikke_naeste_kalds_resultat():
    """Planen leverer ét resultat pr. UNIKT id; mapping sker på id, ikke position."""
    kald = [_kald("a"), _kald("a"), _kald("b")]
    plan = _RoundExecPlan(run_id="r", round_key="r:round:0")
    for i, tc in enumerate(kald):
        plan.registrer(tc, i)
    plan.saet_disposition("a", "ok", "", result=_ok("a", "RES-A"))
    plan.saet_disposition("b", "ok", "", result=_ok("b", "RES-B"))
    _, resultater = plan.luk(lambda tc: {})
    assert len(resultater) == 2
    foelg = to_followup_results(kald, resultater, {})
    indhold = {(f.tool_call_id, f.content) for f in foelg}
    assert ("b", "RES-B") in indhold  # før: b fik «ikke udført» (position 2 ≥ 2 resultater)
    assert ("a", "RES-A") in indhold
    acc = TurnAccumulator()
    acc.add_tools(kald, foelg)
    assert [c["id"] for c in acc.tool_calls] == ["a", "b"]
    assert [r["tool_use_id"] for r in acc.tool_results] == ["a", "b"]


def _kort(acc: TurnAccumulator) -> list[str]:
    return [str(b.get("id")) for b in acc.build_blocks("") if b.get("type") == "tool_use"]


def test_replay_af_samme_tool_result_giver_praecis_eet_kort():
    kald = [_kald("t1")]
    res = to_followup_results(kald, [_ok("t1", "ét")], {})
    acc = TurnAccumulator()
    acc.add_tools(kald, res)
    acc.add_tools(kald, res)  # retry / reconnect-replay
    assert len(acc.tool_calls) == 1 and len(acc.tool_results) == 1
    assert _kort(acc) == ["t1"]
    assert json.dumps(acc.build_blocks("")).count('"tool_result"') == 1


def test_replay_med_content_protocol_giver_eet_kort():
    kald = [_kald("t1")]
    res = to_followup_results(kald, [_ok("t1", "ét")], {})
    acc = TurnAccumulator(content_protocol=True)
    acc.add_tools(kald, res)
    acc.add_tools(kald, res)
    assert _kort(acc) == ["t1"]


def test_ptc_ydre_og_indre_replay_giver_et_kort_pr_kald():
    ydre = _kald("run1", "run_code")
    indre = [_kald("run1-1"), _kald("run1-2")]
    alle = [ydre, *indre]
    res = to_followup_results(
        alle, [_ok("run1", "ydre"), _ok("run1-1", "i1"), _ok("run1-2", "i2")], {})
    acc = TurnAccumulator()
    acc.add_tools(alle, res)
    acc.add_tools([ydre], res[:1])      # ydre resultat replayet
    acc.add_tools(indre, res[1:])       # indre subkald replayet
    assert _kort(acc) == ["run1", "run1-1", "run1-2"]
    assert sorted(r["tool_use_id"] for r in acc.tool_results) == ["run1", "run1-1", "run1-2"]


def test_samme_id_i_ny_runde_er_ikke_en_dublet():
    kald = [_kald("call_0")]
    res = to_followup_results(kald, [_ok("call_0", "x")], {})
    acc = TurnAccumulator()
    acc.round_key = "r:round:0"
    acc.add_tools(kald, res)
    acc.round_key = "r:round:1"
    acc.add_tools(kald, res)
    assert len(acc.tool_calls) == 2 and len(acc.tool_results) == 2


def test_budgetafvist_katalogopslag_foreslaar_ikke_samme_kald_igen():
    from core.services.visible_followup_results import med_react_nudge

    kald = [_kald("c1", "load_more_tools")]
    plan = _RoundExecPlan(run_id="r", round_key="r:round:0")
    plan.registrer(kald[0], 0)
    plan.saet_disposition("c1", "deferred", "budget_exhausted")
    data, rows = plan.luk(lambda tc: {"names": ["missing"]})
    row, = rows
    assert data["disposition"]["c1"]["status"] == row["status"] == "deferred"
    assert row["result"]["defer_reason"] == "budget_exhausted"
    assert row["result_text"] == row["result_text_full"] == row["result"]["error"]
    assert not plan.er_dispatchet("c1")
    prompt, = med_react_nudge(to_followup_results(kald, rows, {}))
    assert "Bed om det igen" not in prompt.content
    assert "Brug de værktøjer, du allerede har" in prompt.content
    assert "Reuse prior results" in prompt.content
    assert "Reuse prior results" not in row["result_text"]


def test_katalograad_kun_ved_udsat_opslag_uden_dispatch():
    plan = _RoundExecPlan(run_id="r", round_key="r:round:0")
    for i, tool in enumerate(("run_code", "load_more_tools", "write_file")):
        cid = str(i)
        plan.registrer(_kald(cid, tool), i)
        if i:
            plan.fremryk(cid, "dispatchet")
        plan.saet_disposition(cid, "deferred", "budget_exhausted")
    _, rows = plan.luk(lambda tc: {})
    assert [r["status"] for r in rows] == ["deferred", "unknown_outcome", "unknown_outcome"]
    assert "Bed om det igen" in rows[0]["result_text"]
    assert all(r["result"]["outcome_unknown"] for r in rows[1:])
    assert all("Bed om det igen" not in r["result_text"] for r in rows[1:])
    assert all("Brug de værktøjer, du allerede har" not in r["result_text"] for r in rows)
