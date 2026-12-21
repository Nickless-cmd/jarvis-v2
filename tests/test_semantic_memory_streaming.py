"""semantic_memory.search maa ikke hente og stable HELE embedding-tabellen.

MAALT 21/12-2026 paa CT105: en private-brain-soegning laeste 109.549 raekker (321 MB)
med ``SELECT * … ORDER BY indexed_at`` — SQLite sorterede alle raekker INKLUSIVE blobs i
et midlertidigt B-trae (26,7 s; 0,94 s uden ORDER BY), og bagefter bygges en matrix paa
336 MB plus en normaliseret kopi: >1 GB spids pr. kald, og det blev haengende i api'ens
trade-arenaer. Soegningen scorer nu blok for blok og beholder kun top-k.
"""
from __future__ import annotations

import numpy as np
import pytest


def _seed(n, dim=8, user="u1", seed=7):
    from core.runtime import db
    from core.runtime.db_embeddings import upsert_embedding
    from core.runtime.db_private_brain import _ensure_private_brain_records_table
    from core.services import semantic_memory as semantic

    rng = np.random.default_rng(seed)
    vecs = rng.normal(size=(n, dim)).astype(np.float32)
    with db.connect() as conn:
        _ensure_private_brain_records_table(conn)
        for i in range(n):
            conn.execute(
                "INSERT INTO private_brain_records (record_id, summary, status, created_at, updated_at, user_id) "
                "VALUES (?, ?, 'active', 't', 't', ?)", (f"r{i}", f"r{i}", user),
            )
        conn.commit()
    for i in range(n):
        upsert_embedding(
            source_table="private_brain_records", source_id=f"r{i}", modality="inner",
            content_hash=f"h{i}", embedding_bytes=semantic._encode_vector(vecs[i]), model_version="test",
        )
    return vecs


@pytest.fixture
def opsaet(isolated_runtime, monkeypatch):
    from core.services import semantic_memory as semantic

    monkeypatch.setattr(semantic, "require_private_scope", lambda: "u1")
    return semantic


def _soeg(semantic, monkeypatch, q, **kw):
    monkeypatch.setattr(semantic, "_embed_ollama", lambda _q: np.asarray(q, dtype=np.float32))
    return semantic.search("x", source_tables=["private_brain_records"], min_score=-1.0, **kw)


def test_streaming_giver_samme_top_k_som_bruteforce(opsaet, monkeypatch):
    vecs = _seed(53)
    monkeypatch.setattr(opsaet, "_SEARCH_BATCH_ROWS", 7)  # 8 blokke
    q = np.random.default_rng(1).normal(size=8).astype(np.float32)

    hits = _soeg(opsaet, monkeypatch, q, limit=6)

    sim = (vecs / (np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-10)) @ (q / (np.linalg.norm(q) + 1e-10))
    forventet = [f"r{i}" for i in np.argsort(sim)[::-1][:6]]
    assert [h["source_id"] for h in hits] == forventet
    assert [h["score"] for h in hits] == [round(float(sim[int(s[1:])]), 4) for s in forventet]


def test_soegningen_henter_aldrig_alle_raekker_i_et_hug(opsaet, monkeypatch):
    from core.runtime import db_embeddings

    _seed(40)
    monkeypatch.setattr(opsaet, "_SEARCH_BATCH_ROWS", 9)
    stoerrelser: list[int] = []
    orig = db_embeddings.iter_embedding_batches

    def spion(**kw):
        for blok in orig(**kw):
            stoerrelser.append(len(blok))
            yield blok

    monkeypatch.setattr(opsaet, "iter_embedding_batches", spion)

    def forbudt(**_kw):
        raise AssertionError("search maa ikke kalde list_embeddings (henter ALLE raekker)")

    monkeypatch.setattr(opsaet, "list_embeddings", forbudt, raising=False)
    _soeg(opsaet, monkeypatch, np.ones(8), limit=3)

    assert sum(stoerrelser) == 40
    assert max(stoerrelser) <= 9 and len(stoerrelser) >= 5


def test_blob_scanningen_har_ingen_order_by():
    from core.runtime import db_embeddings

    sql, _ = db_embeddings._scan_query(source_tables=["private_brain_records"], user_id="u1")
    assert "ORDER BY" not in sql.upper(), "ORDER BY paa SELECT * sorterer alle blobs: 26,7 s mod 0,94 s"
    assert "SELECT *" in sql


def test_raekker_med_forkert_dimension_springes_over(opsaet, monkeypatch):
    from core.runtime.db_embeddings import upsert_embedding

    _seed(5)
    upsert_embedding(
        source_table="private_brain_records", source_id="r0", modality="inner", content_hash="skaev",
        embedding_bytes=opsaet._encode_vector(np.ones(3, dtype=np.float32)), model_version="test",
    )
    hits = _soeg(opsaet, monkeypatch, np.ones(8), limit=10)
    assert "r0" not in [h["source_id"] for h in hits]
    assert len(hits) == 4


def test_ingen_embeddings_giver_tom_liste_uden_at_embedde_soegningen(opsaet, monkeypatch):
    from core.runtime import db
    from core.runtime.db_private_brain import _ensure_private_brain_records_table

    with db.connect() as conn:
        _ensure_private_brain_records_table(conn)

    def forbudt(_q):
        raise AssertionError("query skal ikke embeddes naar der intet er at soege i")

    monkeypatch.setattr(opsaet, "_embed_ollama", forbudt)
    assert opsaet.search("x", source_tables=["private_brain_records"]) == []


def test_min_score_filtrerer_efter_top_k(opsaet, monkeypatch):
    _seed(12)
    monkeypatch.setattr(opsaet, "_embed_ollama", lambda _q: np.ones(8, dtype=np.float32))
    hits = opsaet.search("x", source_tables=["private_brain_records"], limit=5, min_score=0.99)
    assert hits == [] or all(h["score"] >= 0.99 for h in hits)
