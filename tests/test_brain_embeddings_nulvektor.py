"""Nul-vektor-fallbacken skal kunne ses, og en nul-vektor maa aldrig gemmes som brain-embedding.

Maalt 23/12-2026 paa CT105: OpenAI-timeouts/429 gav nul-vektorer kl. 04-05, 08 og 21, og INTET tal sagde hvor mange.
Alle tre lagre var rene (memory_embeddings 0 af 248.299, brain_index 0 af 26.201, embed_cache beskyttet), men
`embed_pending_entries` gemte `_brain_embed_text`-resultatet uset: en nul-vektor ville have forladt pending-saettet.
"""
from __future__ import annotations

import numpy as np
import pytest

import core.services.brain_embeddings as be
import core.services.jarvis_brain as jb
from core.services import central_timeseries


class _Resp:
    status_code = 200

    def raise_for_status(self):
        pass

    def json(self):
        return {"data": [{"index": 0, "embedding": [1.0] * be._OPENAI_EMBED_DIM}]}


class _Sess:
    def __init__(self, svar):
        self.svar = svar

    def post(self, *a, **kw):
        if isinstance(self.svar, Exception):
            raise self.svar
        return self.svar


@pytest.fixture
def nul(monkeypatch):
    import core.runtime.secrets as secrets
    monkeypatch.setattr(secrets, "read_runtime_key", lambda k, *a, **kw: "sk-test" if k == "openai_api_key" else "")  # pragma: allowlist secret
    monkeypatch.setattr(be.time, "sleep", lambda s: None)
    be._openai_state.update(fails=0, open_until=0.0)
    saml = []
    monkeypatch.setattr(central_timeseries, "record", lambda c, n, value=None, *, meta=None: saml.append((c, n, value, meta)))
    for k in be.nulvektorer:
        be.nulvektorer[k] = 0
    yield saml
    be._openai_state.update(fails=0, open_until=0.0)


def test_et_fejlet_kald_taelles_og_meldes(nul, monkeypatch):
    monkeypatch.setattr(be, "_http_session", lambda: _Sess(ConnectionError("net nede")))
    ud = be._openai_embed_texts(["a", "b", "c"])
    assert [v.any() for v in ud] == [False, False, False]
    assert be.nulvektorer == {"nogle_mangler": 0, "afbryder_aaben": 0, "kald_fejlede": 3}
    assert len(nul) == 1
    c, n, value, meta = nul[0]
    assert (c, n, value) == ("memory", "embed_nulvektor", 3.0)
    assert meta["aarsag"] == "kald_fejlede" and meta["kum_total"] == 3


def test_manglende_noegle_og_aaben_afbryder_taelles_hver_for_sig(nul, monkeypatch):
    import core.runtime.secrets as secrets
    monkeypatch.setattr(secrets, "read_runtime_key", lambda *a, **kw: "")
    be._openai_embed_texts(["a", "b"])
    assert be.nulvektorer["nogle_mangler"] == 2
    monkeypatch.setattr(secrets, "read_runtime_key", lambda k, *a, **kw: "sk-test" if k == "openai_api_key" else "")  # pragma: allowlist secret
    monkeypatch.setattr(be, "_breaker_open", lambda: True)
    be._openai_embed_texts(["x"])
    assert be.nulvektorer == {"nogle_mangler": 2, "afbryder_aaben": 1, "kald_fejlede": 0}
    assert [m[3]["aarsag"] for m in nul] == ["nogle_mangler", "afbryder_aaben"]


def test_et_vellykket_kald_taelles_ikke(nul, monkeypatch):
    monkeypatch.setattr(be, "_http_session", lambda: _Sess(_Resp()))
    assert be._openai_embed_texts(["a"])[0].any()
    assert sum(be.nulvektorer.values()) == 0 and nul == []


def test_telemetri_der_fejler_aendrer_ikke_kontrakten(nul, monkeypatch):
    def boom(*a, **kw):
        raise RuntimeError("tidsserie nede")
    monkeypatch.setattr(central_timeseries, "record", boom)
    monkeypatch.setattr(be, "_http_session", lambda: _Sess(ConnectionError("x")))
    ud = be._openai_embed_texts(["a"])
    assert len(ud) == 1 and not ud[0].any() and be.nulvektorer["kald_fejlede"] == 1


@pytest.fixture
def brain_med_pending(tmp_path, monkeypatch):
    sti = tmp_path / "brain_index.sqlite"
    monkeypatch.setattr(jb, "index_db_path", lambda: sti)
    (tmp_path / "p").mkdir()
    (tmp_path / "p" / "e.md").write_text("---\nid: brn_e\n---\nindhold", encoding="utf-8")
    monkeypatch.setattr(jb, "_workspace_root", lambda: tmp_path)
    monkeypatch.setattr(jb, "parse_frontmatter", lambda p: ({}, "indhold"))
    conn = jb.connect_index()
    conn.execute(
        """INSERT INTO brain_index (id, path, kind, visibility, domain, title, created_at, updated_at, file_hash,
           embedding, embedding_dim, indexed_at, status) VALUES ('brn_e','p/e.md','fakta','personal','t','E','x','x','h',
           NULL, NULL, 'x', 'active')""")
    conn.commit()
    conn.close()
    return sti


def _raekke():
    conn = jb.connect_index()
    try:
        return conn.execute("SELECT embedding, embedding_dim FROM brain_index WHERE id='brn_e'").fetchone()
    finally:
        conn.close()


def test_en_nulvektor_gemmes_ikke_og_posten_forbliver_pending(brain_med_pending, monkeypatch):
    monkeypatch.setattr(jb, "_brain_embed_text", lambda t: np.zeros(8, dtype=np.float32))
    assert jb.embed_pending_entries() == 0
    assert _raekke() == (None, None)
    monkeypatch.setattr(jb, "_brain_embed_text", lambda t: np.ones(8, dtype=np.float32))
    assert jb.embed_pending_entries() == 1
    blob, dim = _raekke()
    assert dim == 8 and np.frombuffer(blob, dtype=np.float32).any()
