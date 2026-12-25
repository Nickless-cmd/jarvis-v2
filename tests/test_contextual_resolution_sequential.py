"""Tests for den sekventielle offline-evaluering (L4).

Beviser at:
- arv kommer fra resolverens EGNE tidligere valgte relationer — ikke fra
  corpus' ``thread_refs`` (facit) — ved at fjerne ``thread_refs`` fra data
  og få identisk resultat,
- abstention måles efter filtrering (m03's egen milepæl fjernes),
- fejlpropagering måler sammenhængende levetid og brudårsag,
- «støjfri» score udelader recency/provenance-konstanterne,
- begge corpora evalueres.
"""
from __future__ import annotations

import copy

import scripts.eval_contextual_resolution as ev
import scripts.eval_relational_signals as ers
import scripts.eval_resolver_calibration as ec
import scripts.eval_sequential_resolution as es


def _isoler(monkeypatch, tmp_path):
    """Isolér trådfilen (JARVIS_HOME) og users.json (CONFIG_DIR) til tmp_path."""
    import core.runtime.config as cfg

    home = tmp_path / ".jarvis-v2"
    (home / "config").mkdir(parents=True, exist_ok=True)
    (home / "workspaces" / "bjorn" / "runtime").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("JARVIS_HOME", str(home))
    monkeypatch.setattr(cfg, "CONFIG_DIR", home / "config")
    return home


def test_støjfri_score_udelader_konstanter():
    from core.services import contextual_resolution as cr

    # recency og provenance alene er konstanter i corpus og giver 0 i støjfri.
    ax = {"semantics": 0.0, "relations": 0.0, "obligation": 0.0,
          "recency": 1.0, "provenance": 1.0}
    assert es._score_støjfri(ax, cr) == 0.0
    # Betinget støtte: recency/provenance bærer kun når semantikken selv bærer.
    assert cr._weighted(ax) == 0.0
    ax2 = dict(ax, semantics=0.5)
    assert es._score_støjfri(ax2, cr) > 0.0
    assert cr._weighted(ax2) > 0.0


def test_sekventiel_har_fejlpropagering_og_abstention(monkeypatch, tmp_path):
    _isoler(monkeypatch, tmp_path)
    corpus = ev._load_corpus()
    ec._setup(None)
    data, ref_to_thread = ec._prepare(corpus)
    r = es.kør_sekventiel(data, ref_to_thread, score_mode="støjfri", tråd_obligation=0.0)
    for nøgle in ("P", "R", "F1", "tp", "fp", "fn", "abst", "wrong_abst", "tok"):
        assert nøgle in r
    fp = r["fejlpropagering"]
    assert fp["falske_forløb"] >= 1
    assert fp["levetid_max"] >= 1
    assert fp["brudårsager"]
    # m03 (must_abstain) abstenérer når dens egen milepæl fjernes af filtreringen
    assert r["abst"].endswith("/1")
    assert r["abst"].startswith("1/")


def test_arv_laeser_valgte_ikke_facit(monkeypatch, tmp_path):
    """Arv må ikke bruge thread_refs (facit) — kun egne valgte relationer.

    Fjernes thread_refs fra data, skal resultatet være identisk.
    """
    _isoler(monkeypatch, tmp_path)
    corpus = ev._load_corpus()
    ec._setup(None)
    data, ref_to_thread = ec._prepare(corpus)
    ren = copy.deepcopy(data)
    for d in ren:
        d["thread_refs"] = set()
    kw = dict(score_mode="støjfri", tråd_obligation=0.0, arv_w=0.3, arv_mode="lav_sem")
    a = es.kør_sekventiel(data, ref_to_thread, **kw)
    b = es.kør_sekventiel(ren, ref_to_thread, **kw)
    assert (a["P"], a["R"], a["F1"], a["tp"], a["fp"], a["fn"]) == (
        b["P"], b["R"], b["F1"], b["tp"], b["fp"], b["fn"]
    )


def test_filtrering_fjerner_aktuel_besked_milepael(monkeypatch, tmp_path):
    """Uden filtrering blokerer m03's egen milepæl (sem=1.0) abstention."""
    _isoler(monkeypatch, tmp_path)
    corpus = ev._load_corpus()
    ec._setup(None)
    data, ref_to_thread = ec._prepare(corpus)
    uden = es.kør_sekventiel(
        data, ref_to_thread, score_mode="støjfri", tråd_obligation=0.0, filtrer=False
    )
    med = es.kør_sekventiel(
        data, ref_to_thread, score_mode="støjfri", tråd_obligation=0.0, filtrer=True
    )
    assert uden["abst"].startswith("0/1")
    assert med["abst"].startswith("1/1")


def test_begge_corpora_evalueres(monkeypatch, tmp_path):
    _isoler(monkeypatch, tmp_path)
    ec._setup(None)
    ho = ev._load_corpus(es.HOLDOUT)
    assert len(ho["messages"]) == 44
    data, ref_to_thread = ec._prepare(ho)
    # Målene måles på den gældende scoringsmodel (betingede recency/provenance).
    r = es.kør_sekventiel(data, ref_to_thread)
    assert r["P"] >= 0.60 and r["R"] >= 0.90 and r["F1"] >= 0.72


def test_entitetssignal_er_blødt():
    class K:
        title = "E-måling (prompt-arkitektur)"
        text = "TTFT og cache"

    assert es._entitet_signal(K(), "helt uden entiteter her") == 0.0
    assert es._entitet_signal(K(), "kør E-målingen nu") == 0.5
    assert es._entitet_signal(K(), "kør E-målingen og TTFT nu") == 1.0


def test_konfigurationer_daekker_signalerne():
    navne = [n for n, _ in es.konfigurationer()]
    assert "baseline" in navne
    assert any("trådobl=0" in n for n in navne)
    assert any("støjfri" in n for n in navne)
    assert any("lav_sem" in n for n in navne)
