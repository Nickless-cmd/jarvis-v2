"""Tests for brain_embeddings — embedding-udskillelsen fra jarvis_brain.

Dækker kontrakten: 768-dim float32, zero-vektor-fallback pr. tekst, og at
blob-serialiseringen er en ren round-trip.
"""

from __future__ import annotations

import numpy as np

from core.services import brain_embeddings as be


def test_embed_text_er_768_dim_float32(monkeypatch):
    monkeypatch.setattr(
        "core.services.semantic_memory._embed_ollama",
        lambda text: np.ones(768, dtype=np.float64),
    )
    v = be._embed_text("hej")
    assert v.shape == (768,)
    assert v.dtype == np.float32


def test_embed_text_falder_til_zero_vektor_naar_embedder_svarer_none(monkeypatch):
    monkeypatch.setattr(
        "core.services.semantic_memory._embed_ollama", lambda text: None
    )
    v = be._embed_text("hej")
    assert v.shape == (768,)
    assert v.dtype == np.float32
    assert not v.any()


def test_embed_texts_bevarer_raekkefoelge_og_fallback_pr_tekst(monkeypatch):
    def fake_batch(texts):
        return [np.full(768, 1.0), None, np.full(768, 3.0)]

    monkeypatch.setattr(
        "core.services.semantic_memory._embed_ollama_batch", fake_batch
    )
    out = be._embed_texts(["a", "b", "c"])
    assert len(out) == 3
    assert out[0][0] == 1.0
    assert not out[1].any()
    assert out[2][0] == 3.0
    assert all(v.dtype == np.float32 for v in out)


def test_brain_embed_texts_bruger_nomic_som_standard(monkeypatch):
    monkeypatch.setattr(be, "_brain_embed_provider", lambda: "")
    monkeypatch.setattr(
        be, "_embed_texts",
        lambda texts: [np.full(768, 2.0, dtype=np.float32) for _ in texts],
    )
    out = be._brain_embed_texts(["a", "b"])
    assert len(out) == 2
    assert out[0].shape == (768,)


def test_brain_embed_texts_skifter_til_openai_naar_provider_er_openai(monkeypatch):
    monkeypatch.setattr(be, "_brain_embed_provider", lambda: "openai")
    monkeypatch.setattr(
        be, "_openai_embed_texts",
        lambda texts: [np.full(3072, 1.0, dtype=np.float32) for _ in texts],
    )
    be._BRAIN_EMBED_CACHE.clear()
    out = be._brain_embed_texts(["unik-tekst-til-switch-test"])
    assert out[0].shape == (3072,)


def test_blob_round_trip():
    v = np.arange(768, dtype=np.float32)
    blob = be._embedding_to_blob(v)
    assert len(blob) == 768 * 4
    back = be._embedding_from_blob(blob, 768)
    assert np.array_equal(back, v)


def test_brain_embed_model_name_foelger_provider(monkeypatch):
    monkeypatch.setattr(be, "_brain_embed_provider", lambda: "openai")
    assert be._brain_embed_model_name() == be._OPENAI_EMBED_MODEL
    monkeypatch.setattr(be, "_brain_embed_provider", lambda: "")
    assert be._brain_embed_model_name() == "nomic-embed-text"
