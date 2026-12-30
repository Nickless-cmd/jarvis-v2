"""Verify the self-knowledge breakdown on the actual conductor path."""
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from itertools import count
import json
from unittest.mock import Mock

import pytest

from core.services import frame_timing as timing
from core.services import runtime_cognitive_conductor as conductor
from core.services import runtime_self_knowledge as knowledge
from core.services.prompt_sections import attention_frame as attention


EXPECTED = {
    "active_capabilities": [
        "visible_execution_readiness", "get_heartbeat_runtime_state", "build_private_brain_context",
        "list_browser_bodies", "cheap_lane_can_execute", "local_lane_execution_truth",
    ],
    "approval_gated": ["load_workspace_capabilities", "runtime_contract_candidate_counts"],
    "passive_inner_forces": [
        "build_runtime_open_loop_signal_surface", "build_runtime_private_initiative_tension_signal_surface",
        "build_runtime_autonomy_pressure_signal_surface", "build_runtime_regulation_homeostasis_signal_surface",
        "build_runtime_proactive_question_gate_surface", "get_latest_cognitive_personality_vector",
        "current_prompt_mood_state", "get_latest_cognitive_relationship_texture", "get_latest_cognitive_rhythm_state",
        "get_latest_cognitive_compass_state", "list_cognitive_experiential_memories", "get_boredom_state",
        "get_flow_state", "list_cognitive_formed_values", "get_latest_cognitive_narrative_identity",
    ],
    "structural_constraints": [],
    "unavailable_or_inactive": ["coding_lane_execution_truth", "build_runtime_webchat_execution_pilot_surface"],
    "summary": [],
}


def _logs(capsys):
    lines = capsys.readouterr().err.splitlines()

    def records(prefix):
        return [json.loads(line.removeprefix(prefix)) for line in lines if line.startswith(prefix)]

    return records("prompt-frame-timing "), records("prompt-self-knowledge-timing ")


def _build(**kwargs):
    return timing.timed("self_knowledge", conductor._safe_self_knowledge, **kwargs)


def test_real_readers_and_frame_are_separate_and_content_free(isolated_runtime, monkeypatch, capsys):
    brain = Mock(return_value={"active": True, "record_count": 1, "excerpts": [{"summary": "SECRET"}]})
    monkeypatch.setattr("core.services.session_distillation.build_private_brain_context", brain)
    monkeypatch.setattr("core.services.run_autonomy_context.current_run_id", lambda: "SECRET-id")
    expected = _build(heartbeat_state=None)
    assert expected and _logs(capsys) == ([], [])
    tick = count()
    monkeypatch.setattr(timing, "_clock", lambda: (n := next(tick) * 2_500_000, n // 5))
    with timing.assembly("initial"), timing.worker("full"):
        timing.timed("another", lambda: None)
        assert _build(heartbeat_state=None) == expected
    assert brain.call_count == 2
    frames, details = _logs(capsys)
    frame, = frames
    detail, = details
    assert "SECRET" not in str([frames, details])
    assert [r[0] for r in frame["calls"]] == ["another", "self_knowledge"]
    assert detail["build"] == frame["build"] and detail["run_hash"] == frame["run_hash"]
    assert detail["call_index"] == 1 and detail["phase"] == "initial"
    assert frame["calls"][1][1:] == [detail["wall_ms"], detail["cpu_ms"]]
    groups = detail["groups"]
    assert [g["name"] for g in groups] == list(EXPECTED)
    for group in groups:
        reads = group["reads"]
        assert [r[0] for r in reads] == EXPECTED[group["name"]]
        assert all(r[1:3] == [2.5, 0.5] and type(r[3]) is bool for r in reads)
        assert group["wall_ms"] == (2 * len(reads) + 1) * 2.5
        assert group["cpu_ms"] == (2 * len(reads) + 1) * 0.5
        assert group["ok"] is True


def test_retries_are_measured_once_per_real_read_and_hits_are_quiet(isolated_runtime, monkeypatch, capsys):
    caps = Mock(side_effect=[OSError("SECRET-error"), {"runtime_capabilities": []}, {"runtime_capabilities": []}])
    monkeypatch.setattr("core.tools.workspace_capabilities.load_workspace_capabilities", caps)
    with timing.assembly("post_tool"), timing.worker("micro"):
        for _ in range(2):
            assert _build(heartbeat_state={"enabled": True})
    assert caps.call_count == 3
    frames, details = _logs(capsys)
    assert "SECRET" not in str(details)
    assert [d["call_index"] for d in details] == [0, 1]
    assert all(d["build"] == frames[0]["build"] and d["phase"] == "post_tool" for d in details)
    assert [(g["name"], ok) for d in details for g in d["groups"]
            for name, _, _, ok in g["reads"] if name == "load_workspace_capabilities"] == [
        ("approval_gated", False), ("unavailable_or_inactive", True), ("approval_gated", True)]
    assert not any(name == "get_heartbeat_runtime_state" for d in details for g in d["groups"]
                   for name, *_ in g["reads"])
    with timing.assembly("initial"), timing.worker("full"):
        timing.outer("hit")
    assert _logs(capsys)[1] == []


def test_late_workers_errors_and_other_callers_stay_isolated(monkeypatch, capsys):
    def fail():
        with timing.knowledge_step("active_capabilities", group=True):
            with timing.knowledge_step("visible_execution_readiness"):
                raise ValueError("SECRET-exception")

    def build():
        with timing.worker("full"):
            with pytest.raises(ValueError, match="SECRET-exception"):
                timing.timed("self_knowledge", fail)
            assert timing.timed("another", lambda: 5) == 5

    with timing.assembly("initial"):
        late = copy_context()
    with timing.assembly("post_tool"):
        with ThreadPoolExecutor(1) as pool:
            pool.submit(late.run, build).result()
        build()
    frames, details = _logs(capsys)
    assert len(details) == len(frames) == 2 and frames[0]["build"] != frames[1]["build"]
    assert [d["phase"] for d in details] == ["initial", "post_tool"]
    for d, f in zip(details, frames):
        assert d["build"] == f["build"]
        group, = d["groups"]
        assert group["ok"] is False and group["reads"][0][-1] is False
    assert "SECRET" not in str(details)
    with pytest.raises(ValueError):
        fail()
    assert _logs(capsys) == ([], [])


def test_full_frame_and_cache_hit_with_real_knowledge(isolated_runtime, monkeypatch, capsys):
    for name in vars(conductor):
        if name.startswith("_safe_") and name != "_safe_self_knowledge":
            monkeypatch.setattr(conductor, name, lambda **kwargs: {})
    monkeypatch.setattr("core.identity.workspace_context.current_user_id", lambda: "test-owner")
    monkeypatch.setattr("core.identity.workspace_context.current_workspace_name", lambda: "test-space")
    monkeypatch.setattr("core.services.prompt_owner_cache_epoch.owner_prompt_cache_epoch", lambda _: "e")
    monkeypatch.setattr(attention, "_frame_cache", {})
    monkeypatch.setattr(attention, "_frame_cache_at", 0.0)
    monkeypatch.setattr(conductor, "_FRAME_CACHE", {})
    with timing.assembly("initial"):
        first = attention._cognitive_frame_section()
    with timing.assembly("post_tool"):
        assert first and attention._cognitive_frame_section() == first
        assert knowledge.build_runtime_self_knowledge_map()["summary"]
    frames, details = _logs(capsys)
    cold, warm = frames
    detail, = details
    assert len(cold["calls"]) == 31 and not warm["calls"] and warm["outer"] == "hit"
    assert cold["calls"][detail["call_index"]] == ["self_knowledge", detail["wall_ms"], detail["cpu_ms"]]
    assert detail["build"] == cold["build"] != warm["build"]
    assert sum(len(g["reads"]) for g in detail["groups"]) == 25
