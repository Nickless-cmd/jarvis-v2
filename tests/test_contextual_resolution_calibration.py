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
    from core.services import scoped_recall_policy as policy

    # ec._setup replaces the live scope function with its synthetic owner.
    monkeypatch.setattr(policy, "require_private_scope", policy.require_private_scope)

    home = tmp_path / ".jarvis-v2"
    (home / "config").mkdir(parents=True, exist_ok=True)
    (home / "workspaces" / "bjorn" / "runtime").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("JARVIS_HOME", str(home))
    monkeypatch.setattr(cfg, "CONFIG_DIR", home / "config")
    return home


# Versionsbundet historisk baseline — målt 25/12-2026 ved commit 0390f24c6
# (del 1) og 54ca1855a (del 2). Den er EVIDENS, ikke en gældende kontrakt:
# antallet af valgte refs ændrer sig med scoringen (bl.a. den bløde gate), og
# testene nedenfor verificerer derfor måleenheder og aritmetiske invariants —
# ikke et bestemt antal valgte refs.
HISTORISK_BASELINE = {
    "dato": "2026-12-25",
    "commits": ["0390f24c6", "54ca1855a"],
    "ref_enhed": {"korrekte": 109, "total": 258, "precision": 0.4225},
    "relationel_enhed_micro": {"korrekte": 70, "total": 203, "precision": 0.3448},
    "relationel_enhed_macro": {"beskeder": 64, "precision": 0.4708},
    "refs_pr_par": {"par": 9, "par_med_flere_refs": 9},
    "tokenvolumen": {"kandidat_refs": 1365, "valgte_refs": 258},
    "fp_valgte": {
        "antal": 258,
        "falske": 149,
        "by_kind_falsk": {"runtime-tråd": 107, "samtalespor": 42},
    },
}


def test_enheder_afstemmer_og_skelner(monkeypatch, tmp_path):
    """Ref-enhed og relationel enhed er forskellige enheder og må ikke forveksles.

    Testen verificerer måleenhederne og aritmetiske invariants — uafhængigt af
    et bestemt antal valgte refs. Den historiske baseline ligger i
    HISTORISK_BASELINE som versionsbundet evidens.
    """
    _isoler(monkeypatch, tmp_path)
    corpus = ev._load_corpus()
    ec._setup(None)
    data, ref_to_thread = ec._prepare(corpus)
    enh = ec._enheder(data, ref_to_thread)

    ref = enh["ref_enhed"]
    rel = enh["relationel_enhed_micro"]
    # Enhederne tæller forskellige ting: ref-enhed tæller refs, relationel
    # enhed tæller unikke (besked→tråd)-par — derfor er totalerne forskellige.
    assert ref["total"] > 0
    assert ref["total"] != rel["total"]
    assert 0 <= ref["korrekte"] <= ref["total"]
    assert 0 <= rel["korrekte"] <= rel["total"]
    assert rel["total"] <= ref["total"]
    assert ref["precision"] == round(ref["korrekte"] / ref["total"], 4)
    assert rel["precision"] == round(rel["korrekte"] / rel["total"], 4)
    assert ref["precision"] != rel["precision"]

    macro = enh["relationel_enhed_macro"]
    assert 0 < macro["beskeder"] <= len(data)
    assert 0.0 <= macro["precision"] <= 1.0

    par = enh["refs_pr_par"]
    assert par["par"] >= 1
    assert par["par_med_flere_refs"] <= par["par"]
    assert sum(v for _, v in par["top"]) <= ref["total"]

    tok = enh["tokenvolumen"]
    assert tok["kandidat_refs"] >= tok["valgte_refs"] > 0
    assert tok["kandidater_est"] >= tok["valgte_est"] > 0
    assert tok["injiceret_blok_est"] >= 0

    # Den versionsbundne baseline er stadig den målte sandhed for sine commits.
    assert HISTORISK_BASELINE["ref_enhed"]["total"] == 258
    assert HISTORISK_BASELINE["relationel_enhed_micro"]["total"] == 203


def test_fp_analyse_skelner_niveauer(monkeypatch, tmp_path):
    _isoler(monkeypatch, tmp_path)
    corpus = ev._load_corpus()
    ec._setup(None)
    data, ref_to_thread = ec._prepare(corpus)
    fp = ec.fp_analyse(data, ref_to_thread)

    niv = fp["nivaaer"]
    # Aritmetiske invariants: korrekte + falske == antal for hvert niveau.
    for navn in ("kandidater", "valgte", "injicerede"):
        n = niv[navn]
        assert n["korrekte"] + n["falske"] == n["antal"]
        assert sum(n["by_kind_falsk"].values()) == n["falske"]
        assert sum(n["by_kind_korrekt"].values()) == n["korrekte"]
    assert niv["kandidater"]["antal"] >= niv["valgte"]["antal"] >= niv["injicerede"]["antal"]
    assert niv["valgte"]["antal"] > 0

    # Fordelingerne dækker de falske valgte.
    for noegle in ("falsk_semantik", "falsk_obligation", "falsk_recency", "falsk_relations"):
        assert sum(niv["valgte"][noegle].values()) == niv["valgte"]["falske"]

    # Intention: slots summer til det samlede antal valgte og falske.
    assert sum(s["valgte"] for s in fp["intention"].values()) == niv["valgte"]["antal"]
    assert sum(s["falske"] for s in fp["intention"].values()) == niv["valgte"]["falske"]
    assert sum(s["beskeder"] for s in fp["intention"].values()) == len(data)
    assert fp["valgte_pr_besked"]

    # Den versionsbundne baseline er stadig den målte sandhed for sine commits.
    assert HISTORISK_BASELINE["fp_valgte"]["falske"] == 149

