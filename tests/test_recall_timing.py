"""Recall instrumentation observes durations and constant labels only."""
import pytest


def test_timer_keeps_query_and_results_private_and_survives_failure(monkeypatch):
    from core.services import frame_timing as frame
    from core.services.brain_search import recall_timing as timing

    events = []
    monkeypatch.setattr(frame, "_emit", lambda fields, prefix: events.append((fields, prefix)))

    @timing.measured("embedding")
    def embed(text):
        return "private result"

    with timing.source("brain"):
        embed("personal message")
    assert not events
    with frame.assembly("post_tool"), timing.source("brain"):
        assert embed("personal message") == "private result"
        timing.index_source("central")
    assert len(events) == 1
    fields, prefix = events[0]
    assert prefix == "prompt-recall-detail"
    assert fields["source"] == "brain" and fields["index"] == "central"
    assert fields["wall_ms"] >= fields["embedding_ms"] >= 0
    assert "private result" not in str(events) and "personal" not in str(events)
    monkeypatch.setattr(frame, "_emit", lambda *a: 1 / 0)
    with pytest.raises(ValueError, match="original"):
        with frame.assembly("initial"), timing.source("brain"):
            raise ValueError("original")


def test_actual_brain_source_path_and_unchanged_embedding(monkeypatch):
    from core.services import brain_embeddings as be, frame_timing as frame, recall
    import numpy as np

    events = []
    vector = np.ones(3)
    calls = []
    monkeypatch.setattr(frame, "_emit", lambda fields, prefix: events.append(fields))
    monkeypatch.setattr(be, "_BRAIN_EMBED_CACHE", {})
    monkeypatch.setattr(be, "_persist_enabled", lambda: False)
    monkeypatch.setattr(be, "_brain_embed_provider", lambda: "openai")
    monkeypatch.setattr(be, "_openai_embed_texts_checked",
                        lambda texts: (calls.append(texts) or [vector], [True]))
    monkeypatch.setattr(recall, "_run_source", lambda f, q, k: be._brain_embed_text(q))
    with frame.assembly("initial"):
        for i in range(2):
            assert recall._timed_source(recall._source_brain, "text", 5, [None], 0) is vector
    assert calls == [["text"]]
    assert "provider_ms" in events[0] and "provider_ms" not in events[1]
    assert all("embedding_ms" in event for event in events)


@pytest.mark.parametrize("status", ["ready", "timeout"])
def test_decision_wait_measures_only_result_and_preserves_deadline(monkeypatch, status):
    import time
    from concurrent.futures import Future
    from core.services import frame_timing as frame
    from core.services.prompt_future_resolution import resolve_future

    events = []
    monkeypatch.setattr(frame, "_emit", lambda fields, prefix: events.append((prefix, fields)))
    future = Future()
    if status == "ready":
        future.set_result("private memory")
    with frame.assembly("initial"):
        value = resolve_future(future, "decision_current_recall", started=time.monotonic(),
                               phase_timeout=lambda *a, **kw: 0, default="fallback")
    assert value == ("private memory" if status == "ready" else "fallback")
    assert len(events) == 1
    prefix, fields = events[0]
    assert prefix == "prompt-decision-recall-wait"
    assert fields["result"] == status and fields["wait_ms"] >= 0
    assert fields["end_ms"] >= fields["start_ms"] >= 0
    assert "private memory" not in repr(events)
