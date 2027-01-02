"""Exercise real concurrent recall workers with deterministic local embeddings."""
import threading
from concurrent.futures import Future, TimeoutError

import numpy as np
import pytest

from core.services import brain_embeddings as emb, frame_timing, recall, semantic_memory
from core.services.prompt_sections import central_prompt_recall as central
from tests.test_central_prompt_recall import bound  # noqa: F401


@pytest.fixture
def cold(bound, monkeypatch):
    monkeypatch.setattr(emb, "_BRAIN_EMBED_CACHE", {})
    monkeypatch.setattr(emb, "_persist_enabled", lambda: False)
    monkeypatch.setattr(emb, "_brain_embed_provider", lambda: "openai")
    monkeypatch.setattr(semantic_memory, "_memory_embed_provider", lambda: "openai")
    monkeypatch.setattr(recall, "_default_sources_for_query", lambda q: ["brain", "private_brain", "workspace"])
    monkeypatch.delenv("JARVIS_CENTRAL_QUERY_VECTOR", raising=False)


def _three(monkeypatch, provider, *, text="hej", initial=True, decision=False):
    # Force all three cold lookups past the existing process cache.
    ready = threading.Barrier(3)
    calls, vectors, metrics = [], {}, []

    def miss():
        ready.wait(3)
        return False

    def serve(texts):
        calls.append(texts)
        return provider(texts)

    def source(fn, q, limit, reusable=False):
        if fn is recall._source_private_brain:
            v = semantic_memory._memory_embed_text(q)
        else:
            v = emb._brain_embed_text(q)
        vectors[fn.__name__] = v
        return [{"source": fn.__name__, "text": fn.__name__, "score": float(v[0])}]

    monkeypatch.setattr(emb, "_persist_enabled", miss)
    monkeypatch.setattr(emb, "_openai_embed_texts", serve)
    monkeypatch.setattr(recall, "_run_source", source)
    monkeypatch.setattr(recall, "fuse", lambda q, candidates: candidates)
    monkeypatch.setattr(frame_timing, "_emit", lambda fields, prefix: metrics.append(dict(fields)))
    with frame_timing.assembly("initial" if initial else "post_tool"), central.assembly(text, "s", 8, initial=initial):
        if decision:
            from core.services.decision_action_gate import query_current_memory
            result = query_current_memory(text, "s")
        else:
            result = central.lookup(text, session_id="s", limit=5)
    assert len(vectors) == 3, result
    return calls, vectors, metrics, result


@pytest.mark.parametrize("text,query", [
    ("Hvad  husker du?", "Hvad husker du?"),
    ("[The user attached 1 file]\n\n---\n\nHvad husker du?", "Hvad husker du?"),
    ("x" * 510, "x" * 500),
])
def test_decision_query_joins_only_its_own_three_readers(cold, monkeypatch, text, query):
    def provider(texts):
        return [np.array([.88, .22])]

    with monkeypatch.context() as m:
        m.setenv("JARVIS_CENTRAL_QUERY_VECTOR", "0")
        calls, _, _, before = _three(m, provider, text=text, decision=True)
        assert calls == [[query]] * 3 and before
    emb._BRAIN_EMBED_CACHE.clear()
    calls, vectors, metrics, after = _three(monkeypatch, provider, text=text, decision=True)
    assert calls == [[query]]
    assert after == before
    assert len({id(v) for v in vectors.values()}) == 3
    assert sum("shared_vector_wait_ms" in fields and fields.get("consumer") == "decision_current_recall"
               for fields in metrics) == 2


def test_no_cross_reader_decision_vector_or_access_to_source_results(cold):
    def read(q):
        return central.query_vector(q, emb._OPENAI_EMBED_MODEL, lambda: np.array([next(seq)])).item()
    seq = iter(range(1, 10))
    with central.assembly("full message", "s", 8):
        for expected in [1, 3]:
            with central.decision_index("full message", "s", query="full"):
                assert central.reading(index=True) and not central.reading()
                assert read("full") == read("full") == expected
                assert read("full message") == expected + 1
        with central.index_only("full message", "s", facts=True):
            assert read("full") != read("full")
        with central.decision_index("wrong", "s", query="full"):
            assert read("full") != read("full")


@pytest.mark.parametrize("initial", [True, False])
def test_three_cold_sources_one_request_same_outputs(cold, monkeypatch, initial):
    def provider(texts):
        return [np.array([.88, .22])]

    with monkeypatch.context() as m:
        m.setenv("JARVIS_CENTRAL_QUERY_VECTOR", "0")
        baseline_calls, _, _, baseline = _three(m, provider, initial=initial)
    assert len(baseline_calls) == 3
    emb._BRAIN_EMBED_CACHE.clear()
    calls, vectors, metrics, result = _three(monkeypatch, provider, initial=initial)
    assert calls == [["hej"]]
    assert result == baseline
    assert sum("shared_vector_wait_ms" in fields for fields in metrics) == 2
    assert len({id(v) for v in vectors.values()}) == 3
    for v in vectors.values():
        np.testing.assert_array_equal(v, [.88, .22])
    assert not any("hej" in str(m) for m in metrics)


@pytest.mark.parametrize("failure", ["error", "zero", "late"])
def test_failed_operation_does_not_replace_an_independent_attempt(cold, monkeypatch, failure):
    def fail():
        if failure == "error":
            raise ValueError("provider")
        return np.zeros(2)

    def exercise(*args, **kwargs):
        def read(fn):
            return central.query_vector("havn", emb._OPENAI_EMBED_MODEL, fn)
        if failure == "error":
            with pytest.raises(ValueError, match="provider"):
                read(fail)
        elif failure == "late":
            # A stalled owner must leave budget for a separate attempt.
            pending = Future()
            central._read.get().query_vector = (emb._OPENAI_EMBED_MODEL, pending)
            def deadline(timeout):
                assert 0 < timeout <= 1
                raise TimeoutError
            monkeypatch.setattr(pending, "result", deadline)
        else:
            assert not read(fail).any()
        assert read(lambda: np.ones(2)).tolist() == [1, 1]
        return {}

    monkeypatch.setattr(recall, "recall", exercise)
    with central.assembly("havn", "s", 8):
        central.lookup("havn", session_id="s", limit=5)


@pytest.mark.parametrize("change", ["message", "owner", "model", "session", "cancel", "role"])
def test_waiter_checks_binding_again_before_using_result(cold, monkeypatch, change):
    from concurrent.futures import CancelledError
    from core.services import prompt_assembly_runtime as runtime
    from core.identity import workspace_context as wc

    def exercise(*args, **kwargs):
        def read():
            return central.query_vector("havn", emb._OPENAI_EMBED_MODEL, lambda: np.ones(3))
        read()
        pending = central._read.get().query_vector[1]
        def changed(timeout):
            if change == "message":
                monkeypatch.setattr(runtime, "latest_user_msg_id", lambda sid: 9)
            elif change == "owner":
                monkeypatch.setattr(runtime, "owner_prompt_cache_epoch", lambda uid: "other")
            elif change == "model":
                monkeypatch.setattr(emb, "_brain_embed_model_name", lambda: "different")
            elif change == "session":
                monkeypatch.setattr(wc, "current_session_id", lambda: "other")
            elif change == "role":
                monkeypatch.setattr(wc, "current_role", lambda: "guest")
            else:
                central._read.get().done = True
            return np.ones(3)
        monkeypatch.setattr(pending, "result", changed)
        with pytest.raises(CancelledError):
            read()
        return {}

    monkeypatch.setattr(recall, "recall", exercise)
    with central.assembly("havn", "s", 8):
        central.lookup("havn", session_id="s", limit=5)


def test_queries_are_exact_and_only_join_inside_one_reader(cold, monkeypatch):
    calls = []

    def read(q, model=emb._OPENAI_EMBED_MODEL):
        def compute():
            calls.append(q)
            return np.array([len(calls)])
        return central.query_vector(q, model, compute).item()

    def exercise(*args, **kwargs):
        base = len(calls)
        assert read("havn") == base + 1
        assert read("havn ") == base + 2
        assert read("Havn") == base + 3
        assert read("havn", "different") == base + 4
        assert read("havn") == base + 1
        return {}

    monkeypatch.setattr(recall, "recall", exercise)
    with central.assembly("havn", "s", 8):
        central.lookup("havn", session_id="s", limit=5)
        central.lookup("havn", session_id="s", limit=5)
        with central.index_only("havn", "s", facts=True):
            assert read("havn") == 9
        assert read("havn") == 10
    assert read("havn") == 11


def test_waiters_join_while_provider_is_blocked(cold, monkeypatch):
    join = threading.Barrier(3)

    class Pending(Future):
        def result(self, timeout=None):
            join.wait(3)
            return super().result(timeout=timeout)

    def serve(texts):
        join.wait(3)
        return [np.array([.88, .22])]

    monkeypatch.setattr(central, "Future", Pending)
    calls, vectors, _, _ = _three(monkeypatch, serve)
    assert calls == [["hej"]]
    assert len(vectors) == 3
