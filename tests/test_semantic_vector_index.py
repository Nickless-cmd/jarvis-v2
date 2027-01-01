"""Vektorindekset skal give de samme svar som blob-skanningen — bare uden at laese hele tabellen."""
from __future__ import annotations

import numpy as np
import pytest

from core.services import semantic_vector_index as vi

VERSION = "test"


def _seed(db, rows):
    """rows: (record_id, user_id, status, vektor)."""
    from core.runtime.db_embeddings import upsert_embedding
    from core.runtime.db_private_brain import _ensure_private_brain_records_table
    from core.services import semantic_memory as semantic

    with db.connect() as conn:
        _ensure_private_brain_records_table(conn)
        for record_id, user_id, status, _ in rows:
            conn.execute(
                "INSERT OR REPLACE INTO private_brain_records "
                "(record_id, summary, status, created_at, updated_at, user_id) VALUES (?, ?, ?, 't', 't', ?)",
                (record_id, record_id, status, user_id),
            )
        conn.commit()
    for record_id, _u, _s, vec in rows:
        upsert_embedding(
            source_table="private_brain_records", source_id=record_id, modality="inner",
            content_hash=record_id, embedding_bytes=semantic._encode_vector(np.array(vec, np.float32)),
            model_version=VERSION,
        )


def _tom(db):
    """isolated_runtime deles mellem tests i filen: ryd raekkerne de efterlader."""
    from core.runtime.db_embeddings import count_embeddings  # sikrer at tabellen findes
    count_embeddings()
    with db.connect() as conn:
        conn.execute("DELETE FROM memory_embeddings")
        try:
            conn.execute("DELETE FROM private_brain_records")
        except Exception:  # tabellen oprettes foerst af _seed
            pass
        conn.commit()


@pytest.fixture
def indeks(isolated_runtime, monkeypatch, tmp_path):
    from core.runtime import db
    from core.services import semantic_memory as semantic

    monkeypatch.setattr(vi, "INDEX_DIM", 2)
    monkeypatch.setattr(vi, "_cache_dir", lambda: tmp_path / "idx")
    monkeypatch.setattr(vi, "enabled", lambda: True)
    monkeypatch.setattr(semantic, "_memory_model_version", lambda: VERSION)
    monkeypatch.setattr(semantic, "require_private_scope", lambda: "u1")
    monkeypatch.setattr(semantic, "_embed_ollama", lambda q: np.array([1.0, 0.0], np.float32))
    vi.reset_for_tests()
    _tom(db)
    yield db, semantic
    vi.reset_for_tests()
    _tom(db)


def _soeg(semantic, **kw):
    return semantic.search("q", source_tables=["private_brain_records"], limit=5, min_score=0, **kw)


def test_giver_samme_svar_som_skanningen(indeks, monkeypatch):
    db, semantic = indeks
    _seed(db, [
        ("mine-active", "u1", "active", [0.8, 0.2]),
        ("mine-archived", "u1", "archived", [1.0, 0.0]),   # forkert status
        ("other-active", "u2", "active", [1.0, 0.0]),      # forkert ejer
        ("mine-fading", "u1", "fading", [0.5, 0.5]),
    ])
    monkeypatch.setattr(vi, "enabled", lambda: False)
    skan = _soeg(semantic)
    monkeypatch.setattr(vi, "enabled", lambda: True)
    vi._background_build(VERSION)
    via_index = _soeg(semantic)
    assert [h["source_id"] for h in via_index] == ["mine-active", "mine-fading"]
    assert [(h["source_id"], h["score"]) for h in via_index] == [(h["source_id"], h["score"]) for h in skan]
    assert all(set(h) == {"score", "source_table", "source_id", "modality", "indexed_at", "record"} for h in via_index)
    assert [h["record"] for h in via_index] == [h["record"] for h in skan]


def test_soegningen_logger_om_indekset_blev_brugt(indeks, caplog, monkeypatch):
    """Loglinjen er det eneste sted man kan se om soegningen gik via indekset eller faldt tilbage til skanning."""
    db, semantic = indeks
    _seed(db, [("a", "u1", "active", [1.0, 0.0])])
    vi._background_build(VERSION)
    with caplog.at_level("INFO", logger="core.services.semantic_memory"):
        via_index = _soeg(semantic)
    assert [h["source_id"] for h in via_index] == ["a"]
    assert "vektorindeks brugt" in caplog.text
    caplog.clear()
    monkeypatch.setattr(vi, "get", lambda _version: None)  # indekset ikke klar endnu
    with caplog.at_level("INFO", logger="core.services.semantic_memory"):
        skan = _soeg(semantic)
    assert [h["source_id"] for h in skan] == ["a"]
    assert "vektorindeks ikke klar" in caplog.text


def test_bruger_skanningen_mens_indekset_bygges(indeks, monkeypatch):
    db, semantic = indeks
    _seed(db, [("a", "u1", "active", [1.0, 0.0])])

    class _IngenTraad:
        def __init__(self, *a, **k): pass
        def start(self): pass
    monkeypatch.setattr(vi.threading, "Thread", _IngenTraad)
    assert vi.get(VERSION) is None
    assert [h["source_id"] for h in _soeg(semantic)] == ["a"]  # faldt tilbage til skanningen


def test_nye_og_aendrede_raekker_findes_efter_refresh(indeks):
    db, semantic = indeks
    _seed(db, [("a", "u1", "active", [0.0, 1.0]), ("b", "u1", "active", [0.6, 0.8])])
    vi._background_build(VERSION)
    assert [h["source_id"] for h in _soeg(semantic)] == ["b", "a"]
    _seed(db, [("c", "u1", "active", [1.0, 0.0]), ("a", "u1", "active", [0.9, 0.1])])  # ny + aendret
    idx = vi.get(VERSION)
    assert vi.refresh(idx) is False
    assert [h["source_id"] for h in _soeg(semantic)] == ["c", "a", "b"]
    assert idx.live_count() == 3  # den gamle 'a' er doed, ikke talt dobbelt


def test_slettet_raekke_kraever_genopbygning(indeks):
    db, semantic = indeks
    _seed(db, [("a", "u1", "active", [1.0, 0.0]), ("b", "u1", "active", [0.0, 1.0])])
    vi._background_build(VERSION)
    idx = vi.get(VERSION)
    with db.connect() as conn:
        conn.execute("DELETE FROM memory_embeddings WHERE source_id = 'b'")
        conn.commit()
    assert vi.refresh(idx) is True


def test_snapshot_giver_samme_indeks(indeks, tmp_path):
    db, semantic = indeks
    _seed(db, [("a", "u1", "active", [0.3, 0.9]), ("b", "u1", "active", [1.0, 0.1])])
    bygget = vi.build(VERSION, directory=tmp_path / "snap")
    indlaest = vi.load_snapshot(VERSION, directory=tmp_path / "snap")
    q = np.array([1.0, 0.0], np.float32)
    args = dict(source_tables=["private_brain_records"], modalities=None, owner_ids=["u1"], keep=5)
    assert indlaest is not None
    assert indlaest.search(q, **args) == bygget.search(q, **args)
    assert vi.load_snapshot("anden-model", directory=tmp_path / "snap") is None


def test_vektorer_afkortes_og_renormaliseres(isolated_runtime):
    idx = vi.SemanticVectorIndex(version=VERSION, dim=2)
    # Tredje komponent er stoej uden for de to afkortede dimensioner og maa ikke paavirke scoren.
    idx.apply([("t", "x", "m", "2026", vi._unit(np.array([[3.0, 4.0]], np.float32))[0], "")])
    (score, *_), = idx.search(np.array([3.0, 4.0, 99.0], np.float32), source_tables=None, modalities=None,
                              owner_ids=None, keep=1)
    assert score == pytest.approx(1.0, abs=1e-6)


def test_delta_kan_vokse_over_sin_kapacitet_og_beholder_raekkerne(isolated_runtime):
    """Delta-segmentet starter paa kapacitet 1024 med seg.n < kapacitet; en vaekst skal kopiere de n brugte raekker."""
    idx = vi.SemanticVectorIndex(version=VERSION, dim=2)
    ens = np.array([1.0, 0.0], np.float32)
    foerste = [("t", f"a{i}", "m", "2026", ens, "") for i in range(1018)]
    idx.apply(foerste)
    anden = [("t", f"b{i}", "m", "2026", ens, "") for i in range(30)]
    idx.apply(anden)  # 1048 > 1024 → _grow med seg.n=1018 != kapacitet
    assert idx.delta.n == 1048
    assert idx.delta.vecs.shape[0] >= 1048
    assert ("t", "a0") in idx.where and ("t", "b29") in idx.where
    assert float(idx.delta.vecs[1017][0]) == 1.0 and float(idx.delta.vecs[1047][0]) == 1.0


def test_filtre_pa_tabel_modalitet_og_ejer(isolated_runtime):
    idx = vi.SemanticVectorIndex(version=VERSION, dim=2)
    v = np.array([1.0, 0.0], np.float32)
    idx.apply([
        ("private_brain_records", "mine", "inner", "1", v, "u1"),
        ("private_brain_records", "andres", "inner", "2", v, "u2"),
        ("sensory_memories", "syn", "visual", "3", v, "u1"),
        ("offentlig", "o", "inner", "4", v, ""),
    ])
    def ids(**kw):
        base = dict(source_tables=None, modalities=None, owner_ids=None, keep=10)
        return sorted(h[2] for h in idx.search(v, **{**base, **kw}))
    assert ids() == ["andres", "mine", "o", "syn"]
    assert ids(owner_ids=["u1"]) == ["mine", "o", "syn"]            # ejerfilter rammer kun private tabeller
    assert ids(source_tables=["private_brain_records"], owner_ids=["u1"]) == ["mine"]
    assert ids(modalities=["visual"]) == ["syn"]
    assert ids(source_tables=["findes-ikke"]) == []


def _gem_raekke(db, record_id, vec, ts):
    """Skriv en embedding-række DIREKTE med et bestemt indexed_at (upsert_embedding stempler 'nu')."""
    from core.services import semantic_memory as semantic
    with db.connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO memory_embeddings (source_table, source_id, modality, content_hash, embedding, "
            "model_version, indexed_at) VALUES ('private_brain_records', ?, 'inner', ?, ?, ?, ?)",
            (record_id, record_id, semantic._encode_vector(np.array(vec, np.float32)), VERSION, ts))
        conn.commit()


def test_refresh_bruger_metadata_og_bevarer_raekkeorden_og_graense(indeks):
    db, _ = indeks
    for key, ts in (("a", "2027-03"), ("b", "2027-01")):
        _gem_raekke(db, key, [1.0, 0.0], ts)
    idx = vi.build(VERSION)
    assert [key for _, key in idx.base.keys] == ["a", "b"]
    for key, ts in (("c", "2027-05"), ("d", "2027-03"), ("e", "2027-04")):
        _gem_raekke(db, key, [1.0, 0.0], ts)
    _gem_raekke(db, "kort", [1.0], "2027-06")
    _gem_raekke(db, "anden", [1.0, 0.0], "2027-06")
    with db.connect() as conn:
        conn.execute("UPDATE memory_embeddings SET model_version='anden' WHERE source_id='anden'")
        conn.commit()
        queries = []
        conn.set_trace_callback(queries.append)
        try:
            assert vi.refresh(idx) is False
        finally:
            conn.set_trace_callback(None)
        assert [key for _, key in idx.delta.keys] == ["c", "d", "e"]
        assert idx.live_count() == 5
        reads = [q for q in queries if "FROM memory_embeddings" in q]
        assert len(reads) == 2
        for query in reads:
            plan = [r[3] for r in conn.execute("EXPLAIN QUERY PLAN " + query)]
            assert any("idx_memory_embeddings_refresh" in detail for detail in plan), plan
            assert not any("SCAN memory_embeddings" in detail for detail in plan), plan


def test_enkelt_slettet_og_enkelt_manglende_raekke_afstemmes_uden_genopbygning(indeks):
    db, semantic = indeks
    _seed(db, [(f"p{i}", "u1", "active", [1.0, i / 10]) for i in range(12)])
    vi._background_build(VERSION)
    idx = vi.get(VERSION)
    with db.connect() as conn:
        conn.execute("DELETE FROM memory_embeddings WHERE source_id = 'p3'")
        conn.commit()
    _gem_raekke(db, "ny", [1.0, 0.0], "2999-01-01T00:00:00")       # ny række: det inkrementelle trin finder den
    with db.connect() as conn:
        conn.execute("INSERT INTO private_brain_records (record_id, summary, status, created_at, updated_at, user_id) "
                     "VALUES ('ny', 'ny', 'active', 't', 't', 'u1')")
        conn.commit()
    assert vi.refresh(idx) is False                                  # IKKE en genopbygning
    ids = {h["source_id"] for h in _soeg(semantic)}
    assert "ny" in ids and "p3" not in ids
    assert idx.live_count() == 12                                    # 12 - 1 slettet + 1 ny


def test_en_raekke_der_kommer_ind_midt_i_et_tjek_giver_ikke_genopbygning(indeks, monkeypatch):
    """Selve fejlen fra produktion: antal og rækker aflæses i to forespørgsler, og en post imellem lignede en sletning."""
    db, semantic = indeks
    _seed(db, [(f"r{i}", "u1", "active", [1.0, i / 10]) for i in range(12)])
    vi._background_build(VERSION)
    idx = vi.get(VERSION)
    ægte = vi._fresh_rows
    def _med_indsaettelse(conn, i, rows):
        ud = ægte(conn, i, rows)
        _gem_raekke(db, "midt-i", [0.5, 0.5], "1999-01-01T00:00:00")   # lander EFTER række-forespørgslen, FØR optællingen
        return ud
    monkeypatch.setattr(vi, "_fresh_rows", _med_indsaettelse)
    assert vi.refresh(idx) is False


def test_stor_afvigelse_giver_stadig_genopbygning(indeks):
    db, _ = indeks
    _seed(db, [(f"q{i}", "u1", "active", [1.0, i / 10]) for i in range(10)])
    vi._background_build(VERSION)
    idx = vi.get(VERSION)
    with db.connect() as conn:
        conn.execute("DELETE FROM memory_embeddings WHERE source_id IN ('q0','q1','q2','q3')")   # 40 %
        conn.commit()
    assert vi.refresh(idx) is True


def test_genopbygning_serverer_det_gamle_indeks_hele_vejen(indeks, monkeypatch):
    db, _ = indeks
    _seed(db, [("a", "u1", "active", [1.0, 0.0])])
    vi._background_build(VERSION)
    idx = vi.get(VERSION)
    startet = []

    class _Traad:
        def __init__(self, target=None, args=(), kwargs=None, **k):
            startet.append((target, args, kwargs or {}))
        def start(self): pass
    monkeypatch.setattr(vi.threading, "Thread", _Traad)
    monkeypatch.setattr(vi, "refresh", lambda i: True)
    monkeypatch.setattr(vi, "_last_rebuild", 0.0)
    vi._background_refresh(idx)
    assert vi._current is idx                                        # det gamle indeks staar til det nye er klar
    assert startet and startet[0][2] == {"fresh": True}              # og det nye bygges uden om snapshotten


# ---- Et forældet indeks maa være ufuldstændigt, men aldrig give noget uautoriseret tilbage -------------------

def _byg_og_frys(db, rows):
    """Byg indekset og ROER IKKE refresh bagefter: det er netop det forældede indeks vi tester."""
    _seed(db, rows)
    vi._background_build(VERSION)
    assert vi.get(VERSION) is not None
    monkey_refresh = vi._last_refresh
    return monkey_refresh


@pytest.fixture
def frossen(indeks, monkeypatch):
    monkeypatch.setattr(vi, "REFRESH_EVERY_S", 10**9)       # ingen baggrundsopdatering under testen
    monkeypatch.setattr(vi, "_last_refresh", __import__("time").time())
    return indeks


def test_post_slettet_efter_indekseringen_returneres_ikke(frossen):
    db, semantic = frossen
    _byg_og_frys(db, [("mit", "u1", "active", [1.0, 0.0]), ("slettet", "u1", "active", [0.99, 0.1])])
    with db.connect() as conn:
        conn.execute("DELETE FROM private_brain_records WHERE record_id = 'slettet'")   # embedding-rækken bliver stående
        conn.commit()
    assert [h["source_id"] for h in _soeg(semantic)] == ["mit"]


def test_post_der_skifter_ejer_efter_indekseringen_gives_ikke_til_den_gamle_ejer(frossen):
    db, semantic = frossen
    _byg_og_frys(db, [("mit", "u1", "active", [1.0, 0.0]), ("flyttet", "u1", "active", [0.99, 0.1])])
    with db.connect() as conn:
        conn.execute("UPDATE private_brain_records SET user_id = 'u2' WHERE record_id = 'flyttet'")
        conn.commit()
    assert [h["source_id"] for h in _soeg(semantic)] == ["mit"]


def test_post_der_arkiveres_efter_indekseringen_returneres_ikke(frossen):
    db, semantic = frossen
    _byg_og_frys(db, [("mit", "u1", "active", [1.0, 0.0]), ("arkiv", "u1", "active", [0.99, 0.1])])
    with db.connect() as conn:
        conn.execute("UPDATE private_brain_records SET status = 'archived' WHERE record_id = 'arkiv'")
        conn.commit()
    assert [h["source_id"] for h in _soeg(semantic)] == ["mit"]


def test_sansning_slettet_eller_flyttet_efter_indekseringen_returneres_ikke(frossen):
    from core.runtime.db_embeddings import upsert_embedding
    from core.services import semantic_memory as sem

    db, semantic = frossen
    from core.runtime.db_sensory import _ensure_sensory_memories_table
    with db.connect() as conn:
        _ensure_sensory_memories_table(conn)
        conn.execute("DELETE FROM sensory_memories")
        conn.executemany(
            "INSERT INTO sensory_memories (id, timestamp, modality, content, user_id) VALUES (?, 't', 'visual', 'x', ?)",
            [("s-mit", "u1"), ("s-slet", "u1"), ("s-flyt", "u1")])
        conn.commit()
    for sid in ("s-mit", "s-slet", "s-flyt"):
        upsert_embedding(source_table="sensory_memories", source_id=sid, modality="visual", content_hash=sid,
                         embedding_bytes=sem._encode_vector(np.array([1.0, 0.0], np.float32)), model_version=VERSION)
    vi._background_build(VERSION)
    with db.connect() as conn:
        conn.execute("DELETE FROM sensory_memories WHERE id='s-slet'")
        conn.execute("UPDATE sensory_memories SET user_id='u2' WHERE id='s-flyt'")
        conn.commit()
    hits = semantic.search("q", source_tables=["sensory_memories"], limit=10, min_score=0)
    assert [h["source_id"] for h in hits] == ["s-mit"]


def test_privat_raekke_uden_bruger_scope_frigives_aldrig(frossen):
    """Uden source_tables (og dermed uden scope) maa indekset ikke aabne for andres private rækker."""
    db, semantic = frossen
    _byg_og_frys(db, [("a", "u1", "active", [1.0, 0.0]), ("b", "u2", "active", [1.0, 0.0])])
    hits = semantic.search("q", limit=10, min_score=0)             # ingen source_tables
    assert hits == []


def test_en_genopbygning_under_en_aaben_gammel_visning_er_stadig_autoriseret(frossen, monkeypatch):
    """Mens et nyt indeks bygges serveres det gamle — og det gamle er stadig kun kandidater, ikke autoritet."""
    db, semantic = frossen
    _byg_og_frys(db, [("mit", "u1", "active", [1.0, 0.0]), ("faerdig", "u1", "active", [0.9, 0.2])])
    gamle = vi.get(VERSION)

    class _Traad:
        def __init__(self, *a, **k): pass
        def start(self): pass
    monkeypatch.setattr(vi.threading, "Thread", _Traad)           # genopbygningen "koerer" men bliver aldrig faerdig
    monkeypatch.setattr(vi, "refresh", lambda i: True)
    monkeypatch.setattr(vi, "_last_rebuild", 0.0)
    vi._background_refresh(gamle)
    with db.connect() as conn:
        conn.execute("UPDATE private_brain_records SET user_id = 'u2' WHERE record_id = 'faerdig'")
        conn.commit()
    assert vi._current is gamle                                     # det gamle indeks serveres stadig
    assert [h["source_id"] for h in _soeg(semantic)] == ["mit"]


def test_snapshot_og_cache_er_kun_laesbare_for_ejeren(indeks, tmp_path):
    import os
    import stat
    db, _ = indeks
    _seed(db, [("a", "u1", "active", [1.0, 0.0])])
    vi._background_build(VERSION)
    mappe = tmp_path / "idx"
    assert stat.S_IMODE(os.stat(mappe).st_mode) == 0o700
    for navn in ("vectors.npy", "meta.json"):
        assert stat.S_IMODE(os.stat(mappe / navn).st_mode) == 0o600
