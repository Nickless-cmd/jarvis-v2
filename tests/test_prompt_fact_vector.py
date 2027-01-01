"""Overlap the query vector only inside its original bounded assembly."""
import contextvars
import threading
from concurrent.futures import ThreadPoolExecutor

from core.identity import workspace_context as wc
from core.services import prompt_assembly_runtime as runtime
from core.services.prompt_sections import central_prompt_recall as central
from tests.test_central_prompt_recall import assembly, bound  # noqa: F401


def test_fact_vector_overlaps_before_lookup_with_only_one_provider_call(bound, monkeypatch):
    from core.services import brain_embeddings as emb, frame_timing
    from core.runtime import settings
    from types import SimpleNamespace
    import numpy as np

    started = threading.Event()
    release = threading.Event()
    calls = []

    def provider(texts):
        calls.append((texts, wc.current_user_id()))
        started.set()
        assert release.wait(5)
        return [np.array([.25, .75], dtype=np.float32)]

    monkeypatch.setattr(emb, "_BRAIN_EMBED_CACHE", {})
    monkeypatch.setattr(emb, "_openai_embed_texts", provider)
    monkeypatch.setattr(emb, "_persist_enabled", lambda: False)
    monkeypatch.setattr(emb, "_brain_embed_provider", lambda: "openai")
    monkeypatch.setattr(settings, "load_settings", lambda: SimpleNamespace(jarvis_brain_enabled=True))
    with ThreadPoolExecutor(max_workers=1) as pool, frame_timing.assembly("initial"), central.assembly("havn", "s", 8, initial=True):
        def submit(label, fn):
            return pool.submit(contextvars.copy_context().run, fn)
        try:
            central.start_fact_vector(submit, "havn", "s")
            assert started.wait(3)
            assert calls == [(["havn"], "u")]
            assert not central.reading_facts()
        finally:
            release.set()
        with central.index_only("havn", "s", facts=True):
            actual = emb._brain_embed_text("havn")
        assert actual.tolist() == [.25, .75]
        assert calls == [(["havn"], "u")]


def test_fact_vector_requires_live_binding_exact_text_and_facts_reader(bound, monkeypatch):
    from core.services import brain_embeddings as emb, frame_timing
    from core.runtime import settings
    from concurrent.futures import Future
    from types import SimpleNamespace

    monkeypatch.setattr(emb, "_brain_embed_provider", lambda: "openai")
    monkeypatch.setattr(emb, "_BRAIN_EMBED_CACHE", {})
    monkeypatch.setattr(settings, "load_settings", lambda: SimpleNamespace(jarvis_brain_enabled=True))
    submitted = []

    def submit(label, fn):
        future = Future()
        submitted.append(fn)
        future.set_result("verified")
        return future

    with frame_timing.assembly("post_tool"), assembly():
        central.start_fact_vector(submit, "havn", "s")
    with frame_timing.assembly("initial"), central.assembly("havn", "s", 8, initial=True):
        central.start_fact_vector(submit, "different", "s")
        central.start_fact_vector(submit, "havn", "other")
        with monkeypatch.context() as m:
            m.setattr(settings, "load_settings", lambda: SimpleNamespace(jarvis_brain_enabled=False))
            central.start_fact_vector(submit, "havn", "s")
        with monkeypatch.context() as m:
            m.setattr("core.services.agentic_checkpoints._classified_source_restricted", lambda: True)
            central.start_fact_vector(submit, "havn", "s")
        with monkeypatch.context() as m:
            m.setattr(emb, "_brain_embed_provider", lambda: "nomic")
            central.start_fact_vector(submit, "havn", "s")
        assert not submitted
        central.start_fact_vector(submit, "havn", "s")
        assert len(submitted) == 1
        with central.decision_index("havn", "s"):
            assert central.take_fact_vector("havn") is None
        with central.index_only("havn", "s", facts=True):
            assert central.take_fact_vector("havn ") is None
            with monkeypatch.context() as m:
                m.setattr(runtime, "owner_prompt_cache_epoch", lambda uid: "changed")
                assert submitted[0]() is None
                assert central.take_fact_vector("havn") is None
            assert central.take_fact_vector("havn") == "verified"
    with assembly(), central.index_only("havn", "s", facts=True):
        assert central.take_fact_vector("havn") is None
