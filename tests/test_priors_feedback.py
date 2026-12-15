"""Tests for priors_feedback — kvalitets-afvigelser læses gennem summary_level.

Baggrund (15/12-2026): nyhed blev fjernet fra tick-scoren, så rubrik 1-tal og
rubrik 2-tal ikke længere er samme skala. `_quality_outlier_priors` sammenlignede
`avg_score` og `last_5_avg` direkte. Den læser nu `summary_level(...)`, som
foretrækker den sammenlignelige procentscore og kun falder tilbage til rå tal.
"""

from __future__ import annotations

import core.services.agent_self_evaluation as ase
from core.services import priors_feedback as pf


def test_quality_outlier_bruger_procentscore(monkeypatch):
    """Procentscoren afgør afvigelsen — ikke det rå tal."""
    summary = {
        "avg_score": 70,
        "last_5_avg": 68,
        "avg_score_pct": 80.0,
        "last_5_avg_pct": 55.0,
        "trend": "degrading",
    }
    monkeypatch.setattr(ase, "tick_quality_summary", lambda **kw: summary)
    out = pf._quality_outlier_priors(days=14)
    assert out, "en afvigelse på -25 pct skal give en linje"
    assert "under dit" in out[0]
    assert "55.0/100" in out[0]


def test_quality_outlier_ignorerer_raa_tal_naar_pct_findes(monkeypatch):
    """Rå score ville give en afvigelse; procentscoren er inden for 10 pct."""
    summary = {
        "avg_score": 50,
        "last_5_avg": 80,
        "avg_score_pct": 60.0,
        "last_5_avg_pct": 65.0,
        "trend": "stable",
    }
    monkeypatch.setattr(ase, "tick_quality_summary", lambda **kw: summary)
    assert pf._quality_outlier_priors(days=14) == []


def test_quality_outlier_falder_tilbage_til_raa_tal(monkeypatch):
    """Uden pct-nøgler (rubrik 1-data) bruges de rå tal som før."""
    summary = {"avg_score": 70, "last_5_avg": 50, "trend": "degrading"}
    monkeypatch.setattr(ase, "tick_quality_summary", lambda **kw: summary)
    out = pf._quality_outlier_priors(days=14)
    assert out
    assert "under dit" in out[0]


def test_quality_outlier_uden_data_giver_ingen_linje(monkeypatch):
    monkeypatch.setattr(ase, "tick_quality_summary", lambda **kw: {})
    assert pf._quality_outlier_priors(days=14) == []
