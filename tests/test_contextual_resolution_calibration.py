"""Tests for kalibrerings- og fejlanalysemålingen (L4).

Beviser at måleapparatet skelner enhederne (ref-enhed vs relationel enhed),
måler tokenvolumen på tre niveauer, klassificerer intention fra expected, og
eksplicit kalder lige/ulige-splittet en intern robusthedskontrol — ikke et
uafhængigt holdout.
"""
from __future__ import annotations

import scripts.eval_contextual_resolution as ev
import scripts.eval_resolver_calibration as ec


def test_intention_klassificerer_expected():
    assert ec._intention({"expected": {"must_abstain": True}}) == "abstention"
    assert ec._intention({"expected": {"conflict_to_resolve": True}}) == "konflikt"
    assert ec._intention({"expected": {"mandate_change": True}}) == "mandat"
    assert ec._intention({"expected": {"ask_question": True}}) == "spoergsmaal"
    assert ec._intention({"expected": {}}) == "fortsaettelse"


def test_buckets_daekker_graenser():
    assert ec._bucket_sem(0.0) == "0"
    assert ec._bucket_sem(0.24) == "0-0.25"
    assert ec._bucket_sem(0.5) == "0.5-0.75"
    assert ec._bucket_obl(0.0) == "0"
    assert ec._bucket_obl(1.0) == "1"
    assert ec._bucket_rec(0.95) == ">=0.9"


def test_intern_robusthedskontrol_navngiver_sig_selv():
    out = ec.intern_robusthedskontrol([], {})
    assert "ikke uafhængigt holdout" in out["note"]
    assert out["n_dev"] == 0


def _isoler(monkeypatch, tmp_path):
    """Isolér trådfilen (JARVIS_HOME) og users.json (CONFIG_DIR) til tmp_path."""
    import core.runtime.config as cfg

    home = tmp_path / ".jarvis-v2"
    (home / "config").mkdir(parents=True, exist_ok=True)
    (home / "workspaces" / "bjorn" / "runtime").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("JARVIS_HOME", str(home))
    monkeypatch.setattr(cfg, "CONFIG_DIR", home / "config")
    return home


def test_enheder_afstemmer_og_skelner(monkeypatch, tmp_path):
    """Ref-enhed og relationel enhed er forskellige enheder og må ikke forveksles.

    Målt 25/12-2026: ref-enhed 109/258 = 42,25 %, relationel enhed 70/203 =
    34,48 %, macro 47,08 %. 258 refs dækker 203 unikke (besked→tråd)-par.
    """
    _isoler(monkeypatch, tmp_path)
    corpus = ev._load_corpus()
    ec._setup(None)
    data, ref_to_thread = ec._prepare(corpus)
    enh = ec._enheder(data, ref_to_thread)

    ref = enh["ref_enhed"]
    rel = enh["relationel_enhed_micro"]
    assert ref["total"] == 258
    assert ref["korrekte"] == 109
    assert rel["total"] == 203
    assert rel["korrekte"] == 70
    assert ref["precision"] != rel["precision"]
    assert enh["relationel_enhed_macro"]["beskeder"] == 64
    assert enh["refs_pr_par"]["par"] == 9
    assert enh["refs_pr_par"]["par_med_flere_refs"] == 9

    tok = enh["tokenvolumen"]
    assert tok["kandidat_refs"] == 1365
    assert tok["valgte_refs"] == 258
    assert tok["kandidater_est"] > tok["valgte_est"] > 0
    assert tok["injiceret_blok_est"] > 0


def test_fp_analyse_skelner_niveauer(monkeypatch, tmp_path):
    _isoler(monkeypatch, tmp_path)
    corpus = ev._load_corpus()
    ec._setup(None)
    data, ref_to_thread = ec._prepare(corpus)
    fp = ec.fp_analyse(data, ref_to_thread)

    assert fp["nivaaer"]["valgte"]["antal"] == 258
    assert fp["nivaaer"]["valgte"]["falske"] == 149
    assert fp["nivaaer"]["kandidater"]["antal"] == 1365
    assert fp["nivaaer"]["injicerede"]["antal"] == 258
    assert fp["nivaaer"]["valgte"]["by_kind_falsk"]["runtime-tråd"] == 107
    assert fp["nivaaer"]["valgte"]["by_kind_falsk"]["samtalespor"] == 42
    assert fp["intention"]["abstention"]["falske"] == 4
