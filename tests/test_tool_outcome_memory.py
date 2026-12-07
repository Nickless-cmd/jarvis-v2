from __future__ import annotations


def test_record_tool_outcome_memory_persists_runtime_action(monkeypatch) -> None:
    from core.services import tool_outcome_memory as tom
    from core.services import runtime_action_outcome_tracking as tracking

    recorded = []
    monkeypatch.setattr(
        tracking,
        "record_runtime_action_outcome",
        lambda **kwargs: recorded.append(kwargs) or {"outcome_id": "out-tool-1", **kwargs},
    )

    stored = tom.record_tool_outcome_memory(
        tool_name="bash",
        arguments={"command": "false", "_runtime_turn_id": "hidden"},
        result={"status": "error", "error": "exit 1"},
        mode="tool",
    )

    assert stored["action_id"] == "tool:bash"
    assert recorded[0]["mode"] == "tool"
    assert recorded[0]["score"] < 0
    assert recorded[0]["payload"]["tool_family"] == "execution"
    assert recorded[0]["payload"]["arguments_preview"] == {"command": "false"}
    assert recorded[0]["result"]["tool_family"] == "execution"
    assert recorded[0]["result"]["summary"] == "exit 1"


def test_tool_outcome_scoring_uses_tool_family() -> None:
    from core.services import tool_outcome_memory as tom

    assert tom.classify_tool_family("read_file") == "read"
    assert tom.classify_tool_family("write_file") == "write"
    assert tom.classify_tool_family("browser_navigate") == "browser"
    assert tom._score_for_outcome(status="ok", family="write", result={}) > tom._score_for_outcome(status="ok", family="read", result={})
    assert tom._score_for_outcome(status="failed", family="write", result={}) < tom._score_for_outcome(status="failed", family="read", result={})


def test_simple_tool_execution_records_tool_outcome(monkeypatch) -> None:
    from core.tools import simple_tools
    from core.services import tool_outcome_memory as tom

    recorded = []
    monkeypatch.setitem(
        simple_tools._TOOL_HANDLERS,
        "unit_test_tool",
        lambda args: {"status": "ok", "summary": f"handled {args['value']}"},
    )
    monkeypatch.setattr(simple_tools.event_bus, "publish", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        tom,
        "record_tool_outcome_memory",
        lambda **kwargs: recorded.append(kwargs) or {"outcome_id": "out-tool-2"},
    )

    result = simple_tools.execute_tool("unit_test_tool", {"value": "x"})

    assert result["status"] == "ok"
    assert recorded[0]["tool_name"] == "unit_test_tool"
    assert recorded[0]["result"]["summary"] == "handled x"


def test_udfaldsdommen_styrer_det_adaptive_sporet(monkeypatch) -> None:
    """De fem tilstande ændrer både scoren og retry-dommen — ikke kun teksten.

    Målt før 8/12-2026: et `error` på et muterende værktøj blev scoret som en
    ren fejl, og `retry_safe` fandtes slet ikke i sporet. En klient-rapporteret
    fejl kan være en DELVIS virkning (Bjørn 7/12-2026), så den må ikke se ud
    som noget vi kender — og et parkeret kald må ikke se ud som et der kørte.
    """
    from core.services import runtime_action_outcome_tracking as tracking
    from core.services import tool_outcome_memory as tom

    recorded: list[dict] = []
    monkeypatch.setattr(
        tracking,
        "record_runtime_action_outcome",
        lambda **kwargs: recorded.append(kwargs) or {"outcome_id": "out-x", **kwargs},
    )

    tom.record_tool_outcome_memory(
        tool_name="write_file", arguments={"path": "x"},
        result={"status": "error", "error": "skrev halvdelen"},
    )
    tom.record_tool_outcome_memory(
        tool_name="write_file", arguments={"path": "x"},
        result={"status": "approval_needed"},
    )
    tom.record_tool_outcome_memory(
        tool_name="bash", arguments={"command": "x"},
        result={"status": "unknown_outcome"},
    )
    tom.record_tool_outcome_memory(
        tool_name="bash", arguments={"command": "x"},
        result={"status": "ok", "summary": "fine"},
    )

    halv, afventer, ukendt, ok = recorded

    # En klient-meldt fejl på et muterende værktøj UDEN observeret spor er
    # ukendt, ikke «delvist» (Bjørn 8/12-2026). Vi ved ikke om noget blev
    # efterladt — og en formodning er ikke et bevis. Straffen er derfor den
    # milde ukendt-score, ikke den hårde delvis-score.
    assert halv["payload"]["outcome_state"] == "unknown_outcome"
    assert halv["payload"]["retry_safe"] is False
    assert halv["score"] < 0
    # Parkeret før dispatch: intet kan være fordoblet.
    assert afventer["payload"]["outcome_state"] == "rejected_before_execution"
    assert afventer["payload"]["retry_safe"] is True
    # Afsendt uden svar: ukendt, aldrig automatisk gentagelig.
    assert ukendt["payload"]["outcome_state"] == "unknown_outcome"
    assert ukendt["payload"]["retry_safe"] is False
    assert ok["payload"]["outcome_state"] == "succeeded"
    assert ok["score"] > 0
    # Dommen følger også med i selve resultatet, ikke kun i payload'en.
    assert halv["result"]["outcome_state"] == "unknown_outcome"
