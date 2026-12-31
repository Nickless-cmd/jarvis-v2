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
    from core.services import scoped_recall_policy as policy

    # ec._setup replaces the live scope function with its synthetic owner.
    monkeypatch.setattr(policy, "require_private_scope", policy.require_private_scope)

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
    r = es.kør_sekventiel(data, ref_to_thread)
    for nøgle in ("P", "R", "F1", "tp", "fp", "fn", "abst", "wrong_abst", "tok"):
        assert nøgle in r
    fp = r["fejlpropagering"]
    assert fp["falske_forløb"] >= 1
    assert fp["levetid_max"] >= 1
    assert fp["brudårsager"]
    # Abstention måles mod de ture corpus markerer must_abstain. Runtime-kæden
    # abstenérer ikke på m03 (målt: 0/1) — det er en dokumenteret begrænsning,
    # ikke noget testen må pynte på.
    assert r["abst"].endswith("/1")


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
    a = es.kør_sekventiel(data, ref_to_thread)
    b = es.kør_sekventiel(ren, ref_to_thread)
    assert (a["P"], a["R"], a["F1"], a["tp"], a["fp"], a["fn"]) == (
        b["P"], b["R"], b["F1"], b["tp"], b["fp"], b["fn"]
    )


def test_identitets_dedup_fjerner_aktuel_besked_milepael(monkeypatch, tmp_path):
    """Den aktuelle besked må aldrig selv være en valgt relation — hverken
    med eller uden det efterfølgende filtreringstrin."""
    _isoler(monkeypatch, tmp_path)
    corpus = ev._load_corpus()
    ec._setup(None)
    data, ref_to_thread = ec._prepare(corpus)
    for filtrer in (False, True):
        r = es.kør_sekventiel(data, ref_to_thread, filtrer=filtrer)
        for rad, d in zip(r["per_tur"], data):
            assert str(d["id"]) not in rad["valgte"]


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


def test_konfigurationer_er_runtime_og_negativ_evidens():
    """Sweep-knapperne er væk: kun runtime-kæden og den rå kontinuitet måles."""
    navne = [n for n, _ in es.konfigurationer()]
    assert navne == ["runtime", "rå_kontinuitet"]
    kw = dict(es.konfigurationer())["rå_kontinuitet"]
    assert kw == {"prior_entydig": False}


def test_valglogikken_er_delt_med_runtime(monkeypatch, tmp_path):
    """kør_sekventiel må ikke have sin egen scoring — den kalder runtime'ens."""
    import inspect

    kilde = inspect.getsource(es.kør_sekventiel)
    assert "select_candidates" in kilde
    assert "cr._weighted" not in kilde
    assert "ABSTAIN_THRESHOLD" not in kilde
