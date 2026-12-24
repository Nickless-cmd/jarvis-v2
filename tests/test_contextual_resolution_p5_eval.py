"""Tests for P5 — den isolerede eval-harness (L4).

Harnessen måler resolveren mod det frosne corpus uden modelkald. Testene
beviser at den (a) læser corpus og tæller rigtigt, (b) nægter at køre mod
produktionens database, og (c) ikke kalder en model.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import eval_contextual_resolution as ev


def test_corpus_indlaeses_og_har_65_beskeder():
    corpus = ev._load_corpus()
    assert len(corpus["messages"]) == 65
    assert corpus["frozen"] is True


def test_resolve_db_path_naegter_produktionens_database():
    prod = ev.production_db_path()
    with pytest.raises(RuntimeError):
        ev.resolve_db_path(str(prod))


def test_resolve_db_path_giver_throwaway_sti(tmp_path):
    p = ev.resolve_db_path(str(tmp_path / "x.db"))
    assert p == (tmp_path / "x.db").resolve()


def test_evaluate_taeller_abstain_og_retrieval(monkeypatch):
    """Med en stub-resolver der abstenérer på alt: abstain-kravet opfyldes,
    men retrieval-recall er 0 — harnessen skelner de to."""
    from core.services import contextual_resolution as cr

    class _Res:
        abstain = True
        uncertain = False
        candidates: list = []

    monkeypatch.setattr(cr, "resolve_context", lambda *a, **k: _Res())
    corpus = ev._load_corpus()
    out = ev.evaluate(corpus)
    assert out["total"] == 65
    assert out["abstain_expected"] == 1
    assert out["abstain_correct"] == 1
    assert out["retrieval_total"] > 0
    assert out["retrieval_hits"] == 0
    assert out["retrieval_recall"] == 0.0


def test_evaluate_kalder_ikke_en_model(monkeypatch):
    """Ingen modelrunde: resolve_context må ikke kalde en LLM."""
    from core.services import contextual_resolution as cr

    def _boom(*a, **k):
        raise AssertionError("eval-harnessen må ikke kalde en model")

    monkeypatch.setattr(cr, "resolve_context", _boom)
    corpus = ev._load_corpus()
    with pytest.raises(AssertionError):
        ev.evaluate(corpus)


def test_expected_felter_er_laesbare():
    corpus = ev._load_corpus()
    msgs = corpus["messages"]
    assert sum(1 for m in msgs if m["expected"].get("must_abstain")) == 1
    assert sum(1 for m in msgs if m["expected"].get("ask_question")) == 1
    assert sum(1 for m in msgs if m["expected"].get("relevant_threads")) > 0
