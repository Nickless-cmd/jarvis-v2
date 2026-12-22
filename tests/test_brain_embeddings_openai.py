"""OpenAI-embedderen paa soege-stien: genbrugt forbindelse, korte timeouts, ingen cachede fejl, kredsloebsafbryder."""
from __future__ import annotations

import numpy as np
import pytest

from core.services import brain_embeddings as be


class _Svar:
    def __init__(self, n, fejl=None, status=200, headers=None):
        self.n, self.fejl, self.status_code, self.headers = n, fejl, status, headers or {}

    def raise_for_status(self):
        if self.fejl:
            raise self.fejl
        if self.status_code >= 400:
            raise ConnectionError(f"HTTP {self.status_code}")

    def json(self):
        return {"data": [{"index": i, "embedding": [float(i + 1)] * be._OPENAI_EMBED_DIM} for i in range(self.n)]}


class _Session:
    def __init__(self, svar):
        self.svar, self.kald = svar, []

    def post(self, url, headers=None, json=None, timeout=None):
        self.kald.append({"n": len(json["input"]), "timeout": timeout})
        s = self.svar() if callable(self.svar) else self.svar
        if isinstance(s, Exception):
            raise s
        return s


@pytest.fixture
def embed(monkeypatch):
    import core.runtime.secrets as secrets

    monkeypatch.setattr(secrets, "read_runtime_key", lambda k, *a, **kw: "sk-test" if k == "openai_api_key" else "")  # pragma: allowlist secret
    with be._BRAIN_EMBED_CACHE_LOCK:
        be._BRAIN_EMBED_CACHE.clear()
    be._openai_state.update(fails=0, open_until=0.0)

    def saet(svar):
        sess = _Session(svar)
        monkeypatch.setattr(be, "_http_session", lambda: sess)
        return sess
    yield saet
    be._openai_state.update(fails=0, open_until=0.0)
    with be._BRAIN_EMBED_CACHE_LOCK:
        be._BRAIN_EMBED_CACHE.clear()


def test_samme_tekst_embeddes_kun_en_gang(embed):
    sess = embed(lambda: _Svar(1))
    a = be._openai_embed_cached(["min soegning"])[0]
    b = be._openai_embed_cached(["min soegning"])[0]
    assert len(sess.kald) == 1
    assert np.array_equal(a, b) and a.any()


def test_en_fejlet_embedding_gemmes_aldrig_som_nulvektor(embed):
    sess = embed(lambda: ConnectionError("net nede"))
    fejlet = be._openai_embed_cached(["x"])[0]
    assert not fejlet.any()                                    # kontrakten: nul-vektor, ingen exception
    sess.svar = lambda: _Svar(1)                               # udbyderen er tilbage
    rask = be._openai_embed_cached(["x"])[0]
    assert rask.any()                                          # en ny forsoeg, ikke den cachede fejl
    assert len(sess.kald) == 2


def test_enkelt_tekst_faar_kort_timeout_og_batch_den_lange(embed):
    sess = embed(lambda: _Svar(1))
    be._openai_embed_texts(["en"])
    sess.svar = lambda: _Svar(2)
    be._openai_embed_texts(["a", "b"])
    assert sess.kald[0]["timeout"] == (3.05, be._OPENAI_QUERY_TIMEOUT_S)
    assert sess.kald[1]["timeout"] == (3.05, be._OPENAI_BATCH_TIMEOUT_S)


def test_kredsloebsafbryderen_holder_kald_i_ro_efter_gentagne_fejl(embed):
    sess = embed(lambda: TimeoutError("langsom"))
    for i in range(be._OPENAI_BREAKER_FAILS):
        be._openai_embed_texts([f"t{i}"])
    assert len(sess.kald) == be._OPENAI_BREAKER_FAILS
    v = be._openai_embed_texts(["ny"])[0]                      # afbryderen er aaben: ingen netvaerkskald
    assert len(sess.kald) == be._OPENAI_BREAKER_FAILS and not v.any()
    be._openai_state["open_until"] = 0.0                       # vinduet er gaaet
    sess.svar = lambda: _Svar(1)
    assert be._openai_embed_texts(["igen"])[0].any()
    assert len(sess.kald) == be._OPENAI_BREAKER_FAILS + 1


def test_indeksering_forurener_ikke_soegecachen(embed):
    sess = embed(lambda: _Svar(be._OPENAI_CACHE_MAX_BATCH + 1))
    be._openai_embed_cached([f"d{i}" for i in range(be._OPENAI_CACHE_MAX_BATCH + 1)])
    assert be._BRAIN_EMBED_CACHE == {}
    assert len(sess.kald) == 1


def test_semantic_memory_deler_cachen(embed, monkeypatch):
    from core.services import semantic_memory as sm

    sess = embed(lambda: _Svar(1))
    monkeypatch.setattr(sm, "_memory_embed_provider", lambda: "openai")
    sm._memory_embed_text("fælles søgetekst")
    sm._memory_embed_text("fælles søgetekst")
    assert len(sess.kald) == 1


def test_batch_proever_igen_paa_429_og_respekterer_retry_after(embed, monkeypatch):
    ventet = []
    monkeypatch.setattr(be.time, "sleep", lambda sek: ventet.append(sek))
    svar = iter([_Svar(0, status=429, headers={"retry-after": "7"}), _Svar(2)])
    sess = embed(lambda: next(svar))
    vecs = be._openai_embed_texts(["a", "b"])
    assert len(sess.kald) == 2 and all(v.any() for v in vecs)
    assert 7.0 in ventet                                       # Retry-After vundet over standard-backoff


def test_batch_giver_op_efter_fem_forsoeg_men_aabner_ikke_soege_afbryderen(embed, monkeypatch):
    monkeypatch.setattr(be.time, "sleep", lambda sek: None)
    sess = embed(lambda: _Svar(0, status=503))
    vecs = be._openai_embed_texts(["a", "b"])
    assert len(sess.kald) == be._OPENAI_BATCH_ATTEMPTS and not any(v.any() for v in vecs)
    assert be._breaker_open() is False                         # et fejlet reindeks lukker ikke for soegninger
    assert be._openai_state["fails"] == 0


def test_en_soegning_proever_kun_en_gang(embed, monkeypatch):
    monkeypatch.setattr(be.time, "sleep", lambda sek: (_ for _ in ()).throw(AssertionError("soegning ventede")))
    sess = embed(lambda: _Svar(0, status=429))
    assert not be._openai_embed_texts(["en soegning"])[0].any()
    assert len(sess.kald) == 1
