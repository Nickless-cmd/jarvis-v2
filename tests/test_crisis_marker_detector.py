"""Tests for crisis_marker_detector — tick-kvalitet læses gennem summary_level.

Baggrund (15/12-2026): nyhed blev fjernet fra tick-scoren, så rubrik 1-tal og
rubrik 2-tal ikke længere er samme skala. `_detect_unexpected_success` sammenlignede
`avg_score` og `last_5_avg` direkte. Den læser nu `summary_level(...)`, som
foretrækker den sammenlignelige procentscore og kun falder tilbage til rå tal.
"""

from __future__ import annotations

import core.services.agent_self_evaluation as ase
from core.services import crisis_marker_detector as cmd


def test_unexpected_success_bruger_procentscore(monkeypatch):
    """Rubrik 2: procentscoren er det sammenlignelige tal, ikke rå score."""
    summary = {
        "count": 6,
        "avg_score": 70,
        "last_5_avg": 80,
        "avg_score_pct": 55.0,
        "last_5_avg_pct": 80.0,
    }
    monkeypatch.setattr(ase, "tick_quality_summary", lambda **kw: summary)
    out = cmd._detect_unexpected_success([])
    assert out is not None
    assert out["kind"] == "unexpected_success"
    # 80 - 55 = 25, ikke 80 - 70 = 10 (som ville ligge under tærsklen på 20)
    assert out["delta"] == 25.0


def test_unexpected_success_ignorerer_raa_tal_naar_pct_findes(monkeypatch):
    """Rå score ville udløse alarmen; procentscoren viser ingen spring."""
    summary = {
        "count": 6,
        "avg_score": 50,
        "last_5_avg": 80,
        "avg_score_pct": 60.0,
        "last_5_avg_pct": 62.0,
    }
    monkeypatch.setattr(ase, "tick_quality_summary", lambda **kw: summary)
    assert cmd._detect_unexpected_success([]) is None


def test_unexpected_success_falder_tilbage_til_raa_tal(monkeypatch):
    """Uden pct-nøgler (rubrik 1-data) bruges de rå tal som før."""
    summary = {"count": 6, "avg_score": 40, "last_5_avg": 70}
    monkeypatch.setattr(ase, "tick_quality_summary", lambda **kw: summary)
    out = cmd._detect_unexpected_success([])
    assert out is not None
    assert out["delta"] == 30


def test_unexpected_success_kraever_fem_ticks(monkeypatch):
    summary = {"count": 4, "avg_score_pct": 40.0, "last_5_avg_pct": 90.0}
    monkeypatch.setattr(ase, "tick_quality_summary", lambda **kw: summary)
    assert cmd._detect_unexpected_success([]) is None
