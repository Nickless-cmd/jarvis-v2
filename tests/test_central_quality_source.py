"""Only the numeric inputs are prepared. Time windows and effects remain live."""
from datetime import UTC, datetime, timedelta
import json
from types import SimpleNamespace

import pytest

from core.identity import users, workspace_context as wc
from core.runtime import state_store
from core.services import (
    agent_self_evaluation as ae, assembly_prewarm, central_xproc, prompt_assembly_runtime as runtime,
)


@pytest.fixture()
def quality(monkeypatch, isolated_runtime, tmp_path):
    from core.services.prompt_sections import central_quality_source as source

    origin = datetime(2026, 12, 31, 12, 0, tzinfo=UTC)

    class Clock(datetime):
        instant = origin

        @classmethod
        def now(cls, tz=None):
            return cls.instant

    path = tmp_path / "quality.json"
    rows = [{"evaluated_at": (origin - timedelta(days=i)).isoformat(),
             "score": 15 + i, "rubric_version": 2, "score_max": 90, "notes": ["private"]}
            for i in (15, 14, 12, 11, 10, 7, 6, 5, 4, 3, 2, 1, 0)]
    rows[3].update(rubric_version=1, notes=["første → 20p", "nyhed → 4p"])
    rows[-1].update(rubric_version=1, notes=[])
    path.write_text(json.dumps(rows), encoding="utf-8")
    calls = []
    orig = ae.load_json
    def load(name, default):
        calls.append(name)
        return orig(name, default)
    monkeypatch.setattr(ae, "datetime", Clock)
    monkeypatch.setattr(ae, "load_json", load)
    monkeypatch.setattr(state_store, "_path", lambda name: path)
    monkeypatch.setattr(central_xproc, "process_role", lambda: "api")
    monkeypatch.setattr(assembly_prewarm, "assembly_prewarm_enabled", lambda: True)
    monkeypatch.setattr(runtime, "visible_prompt_assembly_active", lambda: True)
    monkeypatch.setattr(users, "get_owner", lambda: SimpleNamespace(workspace="desk", discord_id="uid"))
    monkeypatch.setattr(source, "_ready", None)
    monkeypatch.delenv("JARVIS_ASSEMBLY_INDEX_READS", raising=False)
    token = wc.set_context(workspace_name="desk", user_id="uid", role="owner")
    try:
        yield source, calls, path, Clock
    finally:
        wc.reset_context(token)


def test_same_window_results_inclusive_boundary_and_expiry(quality):
    source, calls, path, clock = quality
    def results():
        return [ae.tick_quality_summary(days=d) for d in (7, 14, 30, -1)]
    reference = results()
    assert [r["count"] for r in reference] == [8, 12, 13, 0]
    assert len(calls) == 4 and source.prepare() and source.prepare()
    assert "private" not in repr(source._ready)
    calls.clear()
    assert results() == reference and not calls
    clock.instant += timedelta(microseconds=1)
    advanced = results()
    assert [r["count"] for r in advanced] == [7, 11, 13, 0] and not calls
    source._ready = None
    assert results() == advanced and len(calls) == 4


def test_new_source_and_other_context_preserve_full_reader(quality, monkeypatch):
    from core.services.visible_stream_gate import visible_stream
    source, calls, path, clock = quality
    with visible_stream():
        assert not source.prepare()
    assert source.prepare()
    for key, value in (("role", "member"), ("workspace_name", "elsewhere"), ("user_id", "other")):
        scope = {"workspace_name": "desk", "role": "owner", "user_id": "uid", key: value}
        token = wc.set_context(**scope)
        try:
            calls.clear()
            assert ae.tick_quality_summary()["count"] == 8 and len(calls) == 1
        finally:
            wc.reset_context(token)
    with monkeypatch.context() as m:
        m.setenv("JARVIS_ASSEMBLY_INDEX_READS", "0")
        calls.clear()
        assert ae.tick_quality_summary()["count"] == 8 and len(calls) == 1
    calls.clear()
    before = ae.tick_quality_summary()
    assert not calls
    path.write_bytes(path.read_bytes().replace(b'"score": 17', b'"score": 89'))
    after = ae.tick_quality_summary()
    assert after != before and len(calls) == 1
    assert source.prepare()
    calls.clear()
    assert ae.tick_quality_summary() == after and not calls
    path.write_text("{", encoding="utf-8")
    assert not source.prepare()
    errors = []
    monkeypatch.setattr(state_store, "_meld_fejl", lambda *args: errors.append(args[:2]))
    assert ae.tick_quality_summary()["count"] == 0 and len(calls) == len(errors) == 1


def test_alarm_record_and_decisions_stay_live(quality, monkeypatch):
    from core.eventbus.bus import event_bus
    from core.services import reasoning_store
    source, calls, path, clock = quality
    effects = []
    monkeypatch.setattr(event_bus, "publish", lambda name, event: effects.append((name, event)))
    monkeypatch.setattr(reasoning_store, "capture_conclusion", lambda **kw: effects.append(("record", kw)))
    monkeypatch.setattr(ae, "decision_adherence_summary", lambda: effects.append(("decisions", {})) or {})
    monkeypatch.setattr(ae, "detect_stale_goals", lambda **kw: [])
    reference = ae.self_evaluation_section()
    expected = effects[:]
    assert [x[0] for x in expected] == ["tick_quality.alarm", "record", "decisions"]
    calls.clear()
    effects.clear()
    assert source.prepare() and not effects
    for _ in range(2):
        assert ae.self_evaluation_section() == reference
    assert effects == expected * 2 and not calls

def test_same_size_edit_even_with_unchanged_version_and_locked_scores(quality, monkeypatch):
    from core.services.prompt_sections import central_self_source
    source, calls, path, clock = quality
    rows = json.loads(path.read_bytes())
    for row in rows:
        row["score"] = 15
    path.write_text(json.dumps(rows), encoding="utf-8")
    assert source.prepare()
    assert ae.tick_quality_summary(days=14)["trend"] == "locked"
    assert not calls
    version = source._version(path)
    monkeypatch.setattr(source, "_version", lambda path: version)
    monkeypatch.setattr(central_self_source, "_version", lambda path: version)
    path.write_bytes(path.read_bytes().replace(b'"score": 15', b'"score": 55', 2))
    assert source._read(path, version) == path.read_bytes()
    assert ae.tick_quality_summary(days=14)["trend"] != "locked"
    assert len(calls) == 1
