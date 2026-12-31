"""Cross-check Centralen's live view against the complete self-model."""
from __future__ import annotations

import pytest

from core.services import runtime_self_model as model, runtime_self_model_builder as builder
from core.services.prompt_sections import runtime_self_report as report


def _report():
    return report._runtime_self_report_instruction(
        user_message="Hvordan er din aktuelle tilstand?",
        runtime_self_report_context={},
        _visible=True,
    )


def test_desk_reads_only_current_awareness(monkeypatch, isolated_runtime):
    from core.services import runtime_self_model_builder as b

    def unexpected():
        pytest.fail("the full catalogue belongs to the full self-model")

    monkeypatch.setattr(b, "_collect_layers", unexpected)
    first = _report()
    assert first and first.text.startswith("RUNTIME SELF-REPORT GROUNDING")
    assert len(first.text) >= 600


def test_projection_failure_and_opt_out_use_full_model(monkeypatch, isolated_runtime):
    from core.services.prompt_sections import central_self_report as central
    calls = []

    def fail():
        calls.append("live")
        raise RuntimeError("unavailable")

    def complete():
        calls.append("full")
        return ["  longing_awareness: state=present"]

    monkeypatch.setattr(builder, "build_awareness_fields", fail)
    monkeypatch.setattr(model, "build_self_model_prompt_lines", complete)
    assert "longing_awareness: state=present" in _report().text
    assert calls == ["live", "full"]
    monkeypatch.setenv("JARVIS_CENTRAL_SELF_REPORT", "0")
    assert "longing_awareness: state=present" in _report().text
    assert calls == ["live", "full", "full"]


def test_fresh_projection_not_shared_with_next_user_or_round(monkeypatch, isolated_runtime):
    from core.services.prompt_sections import central_self_report as central
    state = ["one"]
    monkeypatch.setattr(builder, "build_awareness_fields", lambda: {
        "wonder_awareness": {"wonder_state": "active", "narrative": state[0]},
    })
    for name in ("one", "two", "three"):
        state[0] = name
        assert f"'{name}'" in "\n".join(central.visible_lines())


def test_timing_groups_worker_and_wait_without_content(monkeypatch, isolated_runtime):
    from concurrent.futures import Future, TimeoutError
    import json
    from core.services import frame_timing as ft
    from core.services.prompt_sections import central_self_report as central
    events = []
    monkeypatch.setattr(ft, "_emit", lambda fields, prefix: events.append((prefix, fields)))
    with ft.assembly("initial"):
        with central.timing():
            assert central.measure("experience", lambda: "private-payload") == "private-payload"
        future = Future()
        with pytest.raises(TimeoutError):
            central.resolve(future, 0)
        future.set_result("private-payload")
        assert central.resolve(future, 1) == "private-payload"
    assert all(prefix == "prompt-self-report-timing" for prefix, fields in events)
    worker, timeout, ok = [fields for _, fields in events]
    assert worker["calls"][0][0] == "experience"
    assert worker["end_ms"] >= worker["start_ms"] and worker["cpu_ms"] >= 0
    assert timeout["result"] == "timeout" and ok["result"] == "ready"
    assert timeout["wait_ms"] >= 0 and ok["wait_ms"] >= 0
    assert "private-payload" not in json.dumps(events)
