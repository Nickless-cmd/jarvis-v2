"""Matrix may overlap one scoring call. All observations still belong to this turn."""
from threading import Event
import time

import pytest

from core.identity import workspace_context as wc
from core.services import central_dejavu as dj, central_matrix_ensemble as matrix
from core.services import experiential_memory as em, frame_timing, prompt_assembly_runtime as runtime
from core.services import prompt_owner_cache_epoch as epoch
from core.services import scoped_recall_policy as scope


@pytest.fixture
def live(monkeypatch):
    monkeypatch.delenv("JARVIS_CENTRAL_DEJAVU_EARLY", raising=False)
    state = dict(ctx="PRIVATE-attention", rows=[
        dict(memory_id="a", narrative="PRIVATE-memory", user_id="one"),
        dict(memory_id="b", narrative="second", user_id="one")],
        mode="llm", target={"active": True}, calls=[], observed=[], shadow=[], epoch="e1",
        called=Event())

    def call(target, prompt):
        state["calls"].append((target, prompt))
        state["called"].set()
        return '{"a": 0.6, "b": 0.4}'

    monkeypatch.setattr(runtime, "visible_prompt_assembly_active", lambda: True)
    monkeypatch.setattr(scope, "require_private_scope", lambda: wc.current_user_id())
    monkeypatch.setattr(epoch, "owner_prompt_cache_epoch", lambda owner: state["epoch"])
    monkeypatch.setattr(dj, "_present_context", lambda: state["ctx"])
    monkeypatch.setattr(dj, "_candidates", lambda: state["rows"])
    monkeypatch.setattr(dj, "_observe", state["observed"].append)
    monkeypatch.setattr(em, "_memory_scoring_mode", lambda: state["mode"])
    monkeypatch.setattr(em, "_resolve_scoring_llm_target", lambda: state["target"])
    monkeypatch.setattr(em, "_llm_degraded_until", 0.0)
    monkeypatch.setattr(em, "_call_scoring_llm", call)
    monkeypatch.setattr(em, "_observe_scoring_shadow", lambda *args: state["shadow"].append(args))
    monkeypatch.setattr(em, "_score_memories_by_embedding", lambda *a: {"a": 0.9, "b": 0.51})
    token = wc.set_context(workspace_name="w", session_id="s", user_id="one")
    try:
        yield state
    finally:
        wc.reset_context(token)


def test_matrix_overlaps_only_scoring_and_preserves_every_observation(live, monkeypatch, capsys):
    started, release = Event(), Event()
    baseline = dj.build_dejavu_surface()
    live["calls"].clear()
    live["observed"].clear()
    sequence = []
    real = em._call_scoring_llm

    def scoring(*args):
        started.set()
        release.wait(3)
        return real(*args)

    def other(cid):
        sequence.append((cid, started.is_set() if sequence else started.wait(2), len(live["observed"])))
        release.set()
        return {}

    ids = [ch["id"] for ch in matrix._CHARACTERS]
    monkeypatch.setattr(em, "_call_scoring_llm", scoring)
    monkeypatch.setattr(matrix, "_SURFACE_BUILDERS", {
        cid: matrix._dejavu_surface if cid == "dejavu" else lambda cid=cid: other(cid)
        for cid in ids})
    from core.services.prompt_sections.matrix_voices import observe_matrix
    with frame_timing.assembly("initial"):
        result = observe_matrix()
    assert [r[1] for r in result if r[0]["id"] == "dejavu"] == [baseline]
    assert sequence == [(cid, True, int(i > ids.index("dejavu")))
                        for i, cid in enumerate(ids) if cid != "dejavu"]
    assert len(live["observed"]) == len(live["calls"]) == 1
    log = capsys.readouterr().err
    assert "PRIVATE" not in log and "prepare/dejavu" in log and "await/dejavu" in log


@pytest.mark.parametrize("change", ["ctx", "order", "mutation", "workspace", "session", "owner",
                                    "epoch", "target", "mode"])
def test_inputs_are_revalidated_even_if_the_wire_prompt_matches(live, change):
    live["ctx"] = "x" * 203
    build = dj.prepare_matrix_surface()
    assert build and live["called"].wait(2)
    token = None
    if change == "ctx":
        live["ctx"] += "changed beyond 200"
    elif change == "order":
        live["rows"].reverse()
    elif change == "mutation":
        live["rows"][0]["key_lesson"] = "changed"
    elif change in ("workspace", "session", "owner"):
        token = wc.set_context(workspace_name="x" if change == "workspace" else "w",
                               user_id="two" if change == "owner" else "one",
                               session_id="t" if change == "session" else "s")
    elif change == "target":
        live["target"]["model"] = "second"
    elif change == "mode":
        live["mode"] = "shadow"
    else:
        live["epoch"] = "e2"
    try:
        assert build()["fragment"] == "PRIVATE-memory"
        assert len(live["calls"]) == 2 and len(live["observed"]) == 1
    finally:
        if token:
            wc.reset_context(token)


@pytest.mark.parametrize("rows,access", [(None, "denied"), ([], "ok"),
                                          (dj._UndersoegelseFejlede("io"), "error")])
def test_revocation_or_failure_beats_pending_result(live, rows, access):
    build = dj.prepare_matrix_surface()
    live["rows"] = rows
    surface = build()
    assert surface["access"] == access and surface["fragment"] is None
    assert not live["observed"]
    assert dj.prepare_matrix_surface() is None


def test_no_speculative_call_without_a_visible_scoped_request(live, monkeypatch):
    monkeypatch.setattr(runtime, "visible_prompt_assembly_active", lambda: False)
    assert dj.prepare_matrix_surface() is None
    monkeypatch.setattr(runtime, "visible_prompt_assembly_active", lambda: True)
    live["rows"][0]["user_id"] = "two"
    assert dj.prepare_matrix_surface() is None
    live["rows"][0]["user_id"] = "one"
    live["mode"] = "embedding"
    assert dj.prepare_matrix_surface() is None
    live["mode"] = "llm"
    monkeypatch.setattr(em, "_llm_degraded_until", time.monotonic() + 10)
    assert dj.prepare_matrix_surface() is None
    assert not live["calls"]


@pytest.mark.parametrize("sid", ["", "__prewarm__"])
def test_missing_or_prewarm_session_never_touches_private_rows(live, monkeypatch, sid):
    monkeypatch.setattr(wc, "current_session_id", lambda: sid)
    monkeypatch.setattr(dj, "_candidates", lambda: pytest.fail("unexpected read"))
    assert dj.prepare_matrix_surface() is None


def test_unavailable_preparation_preserves_the_original_surface(live, monkeypatch):
    monkeypatch.setattr(matrix, "_CHARACTERS", [c for c in matrix._CHARACTERS if c["id"] == "dejavu"])
    baseline = dj.build_dejavu_surface()
    monkeypatch.setenv("JARVIS_CENTRAL_DEJAVU_EARLY", "0")
    assert dj.prepare_matrix_surface() is None
    assert matrix._karakterer_med_behov()[0][1] == baseline
    monkeypatch.delenv("JARVIS_CENTRAL_DEJAVU_EARLY")
    monkeypatch.setattr(dj, "prepare_matrix_surface", lambda: 1 / 0)
    assert matrix._karakterer_med_behov()[0][1] == baseline
    assert len(live["calls"]) == len(live["observed"]) == 3


def test_shadow_uses_on_time_answer_even_if_read_later(live, monkeypatch):
    live["mode"] = "shadow"
    monkeypatch.setattr(dj, "_SCORING_DEADLINE_S", .08)
    build = dj.prepare_matrix_surface()
    time.sleep(.12)
    assert build()["fragment"] == "PRIVATE-memory"
    assert len(live["calls"]) == len(live["shadow"]) == 1
    assert em._llm_degraded_until == 0


def test_late_answer_uses_same_embedding_reserve_and_cooldown(live, monkeypatch):
    done = Event()
    real = em._call_scoring_llm

    def slow(*args):
        time.sleep(.04)
        result = real(*args)
        done.set()
        return result

    monkeypatch.setattr(em, "_call_scoring_llm", slow)
    monkeypatch.setattr(dj, "_SCORING_DEADLINE_S", .01)
    build = dj.prepare_matrix_surface()
    assert done.wait(2)
    assert build()["fragment"] == "second"
    assert len(live["calls"]) == 1 and em._llm_degraded_until > time.monotonic()
    assert dj.prepare_matrix_surface() is None
