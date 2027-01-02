"""Scheduling tests for Matrix, memory and support using the real prompt assembly."""
from concurrent.futures import Future
from threading import Event

import pytest


@pytest.mark.parametrize("enabled", [True, False])
def test_matrix_wait_overlaps_authorized_memory_once(isolated_runtime, monkeypatch, enabled):
    from core.services.prompt_sections import central_prompt_recall as central, matrix_voices
    from core.services import central_matrix_ensemble as matrix

    pc = isolated_runtime.prompt_contract
    started, seen = Event(), []
    query = "En besked om cykler"
    monkeypatch.setenv("JARVIS_MATRIX_OVERLAP_READS", "1" if enabled else "0")
    monkeypatch.setattr(central, "_binding", lambda sid: (12, "owner"))
    monkeypatch.setattr(pc, "_latest_user_msg_id", lambda sid: 12)
    monkeypatch.setattr(central, "start_fact_vector", lambda *a: None)
    monkeypatch.setattr(pc, "build_prompt_relevance_decision",
                        lambda *a, **k: pc._permissive_relevance())

    def recall(**kwargs):
        seen.append(("recall", kwargs["session_id"], kwargs["user_message"]))
        started.set()
        return None

    class Observations(Future):
        def result(self, timeout=None):
            # Start the bounded wait exactly when the assembly joins Matrix.
            seen.append(("overlap", started.wait(2 if enabled else 0)))
            return []

    def support(**kw):
        seen.append(("support", kw["session_id"], kw["user_message"]))
        return ["SUPPORT_SENTINEL"]

    monkeypatch.setattr(pc, "_visible_memory_recall_bundle_section", recall)
    monkeypatch.setattr(pc, "_visible_support_signal_sections", support)
    monkeypatch.setattr(matrix_voices, "submit_matrix", lambda _: Observations())
    monkeypatch.setattr(matrix, "tick_matrix_lifecycle", lambda **kw: seen.append(("tick", kw["grundlag"])))
    monkeypatch.setattr(matrix, "build_matrix_voices_section", lambda **kw: "MATRIX_SENTINEL")
    built = pc.build_visible_chat_prompt_assembly(
        provider="deepseek", model="deepseek-v4-flash", user_message=query, session_id="s")
    assert seen.count(("overlap", enabled)) == 1, seen
    assert seen.count(("recall", "s", query)) == 1
    assert seen.count(("support", "s", query)) == 1
    assert seen.count(("tick", [])) == 1
    assert built.text.count("MATRIX_SENTINEL") == built.text.count("SUPPORT_SENTINEL") == 1


def test_overlap_needs_current_proof_and_ready_producers(monkeypatch):
    from core.services.prompt_sections import central_prompt_recall as central, turn_context_reads
    ready, pending = Future(), Future()
    ready.set_result(True)
    monkeypatch.setattr(central, "_binding", lambda sid: (12, "one"))
    monkeypatch.delenv("JARVIS_MATRIX_OVERLAP_READS", raising=False)

    def eligible(m=pending, r=ready, d=None):
        return turn_context_reads.can_overlap(m, r, d, "s", "x")

    assert not eligible()
    with central.assembly("x", "s", 12, initial=False):
        assert not eligible()
    with central.assembly("x", "s", 12, initial=True):
        assert eligible()
        assert not eligible(m=ready) and not eligible(r=pending) and not eligible(d=pending)
        central._build.get().vector = ((12, "one"), pending)
        assert not eligible()
        central._build.get().vector = ((12, "one"), ready)
        assert eligible()
        monkeypatch.setattr(central, "_binding", lambda sid: (12, "two"))
        assert not eligible()
        monkeypatch.setattr(central, "_binding", lambda sid: (13, "one"))
        assert not eligible()
