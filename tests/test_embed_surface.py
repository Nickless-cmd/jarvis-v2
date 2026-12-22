"""Embedder-valg pr. flade: et skift maa udloese en genopbygning, aldrig en dimensionsfejl."""
from __future__ import annotations

import pickle

import numpy as np
import pytest

from core.services import embed_surface as es


@pytest.fixture
def openai_flade(monkeypatch):
    import core.runtime.secrets as secrets

    noegler = {"memory_search_embed_provider": "openai"}
    monkeypatch.setattr(secrets, "read_runtime_key", lambda k, *a, **kw: noegler.get(k, ""))
    return noegler


def _tilfaeldig(n, dim=3072, seed=0):
    return [np.random.default_rng(seed + i).normal(size=dim).astype(np.float32) for i in range(n)]


def test_uden_noegle_bruges_den_lokale_embedder(monkeypatch):
    import core.runtime.secrets as secrets

    monkeypatch.setattr(secrets, "read_runtime_key", lambda k, *a, **kw: "")
    kald = []
    assert es.model_tag("memory_search", "nomic-embed-text") == "nomic-embed-text"
    assert es.embed_corpus("memory_search", ["a"], lambda t: kald.append(t) or "lokal") == "lokal"
    assert es.embed_query("memory_search", "q", lambda t: kald.append(t) or "lokal-q") == "lokal-q"
    assert kald == [["a"], "q"]


def test_openai_giver_1024_enhedsvektorer_og_eget_modelnavn(openai_flade, monkeypatch):
    from core.services import brain_embeddings as be

    monkeypatch.setattr(be, "_openai_embed_texts", lambda texts: _tilfaeldig(len(texts)))
    m = es.embed_corpus("memory_search", ["a", "b", "c"], lambda t: pytest.fail("lokal embedder kaldt"))
    assert m.shape == (3, es.DIM) and np.allclose(np.linalg.norm(m, axis=1), 1.0, atol=1e-5)
    assert es.model_tag("memory_search", "nomic-embed-text") == es.OPENAI_TAG != "nomic-embed-text"
    assert es.model_tag("repo_index", "nomic-embed-text") == "nomic-embed-text"   # en ANDEN flade er upaavirket


def test_en_fejlet_tekst_goer_hele_korpus_til_none(openai_flade, monkeypatch):
    from core.services import brain_embeddings as be

    def delvis(texts):
        v = _tilfaeldig(len(texts))
        v[1] = np.zeros(3072, np.float32)                       # kontrakten for et fejlet kald
        return v
    monkeypatch.setattr(be, "_openai_embed_texts", delvis)
    assert es.embed_corpus("memory_search", ["a", "b", "c"], lambda t: None) is None


def test_query_er_i_samme_rum_som_korpus_og_fejl_giver_none(openai_flade, monkeypatch):
    from core.services import brain_embeddings as be

    v = _tilfaeldig(1, seed=5)[0]
    monkeypatch.setattr(be, "_openai_embed_cached", lambda texts: [v])
    q = es.embed_query("memory_search", "x", lambda t: None)
    assert q.shape == (es.DIM,) and np.linalg.norm(q) == pytest.approx(1.0, abs=1e-5)
    monkeypatch.setattr(be, "_openai_embed_cached", lambda texts: [np.zeros(3072, np.float32)])
    assert es.embed_query("memory_search", "x", lambda t: None) is None


def test_gammel_nomic_cache_afvises_naar_fladen_skifter_til_openai(openai_flade, monkeypatch, tmp_path):
    from core.services import memory_search as ms

    cache = tmp_path / "idx.pkl"
    monkeypatch.setattr(ms, "_cache_path", lambda ws=None: cache)
    pickle.dump({"model": "nomic-embed-text", "chunks": [], "embeddings": np.zeros((0, 768), np.float32)},
                open(cache, "wb"))
    assert ms._model_tag() == es.OPENAI_TAG
    assert ms._load_cached_vectors() == {}                      # 768-dim vektorer genbruges ikke i 1024-rummet
