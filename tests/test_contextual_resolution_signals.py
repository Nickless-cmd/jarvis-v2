"""Tests for betingede recency/provenance-signaler og obligation adskilt fra relevans.

Maalt 25/12-2026: ved lav semantik (<0.25) har falske kandidater hoejere recency
(0.71) end korrekte (0.51), og provenance er konstant 1.0 for alle kandidater.
Recency og provenance maa derfor kun baere naar semantikken selv baerer
(``SEMANTIC_SUPPORT_FLOOR``). En erklaeret traad er relevans, ikke en
forpligtelse — et faelles ord maa ikke i sig selv etablere en forpligtelse.
"""
from __future__ import annotations

import pytest

from core.services import contextual_resolution as cr


def test_recency_provenance_baerer_kun_ved_semantisk_stotte():
    lav = {
        "semantics": 0.0,
        "relations": 0.0,
        "recency": 1.0,
        "obligation": 0.0,
        "provenance": 1.0,
    }
    # under støtte-gulvet: recency/provenance bidrager ikke — intet konstant gulv
    assert cr._weighted(lav) == 0.0

    hoej = {
        "semantics": cr.SEMANTIC_SUPPORT_FLOOR,
        "relations": 0.0,
        "recency": 1.0,
        "obligation": 0.0,
        "provenance": 1.0,
    }
    assert cr._weighted(hoej) > cr._weighted(lav)
    assert cr._weighted(hoej) > 0.0


def test_kandidat_under_gulvet_naar_ikke_taersklen_alene():
    ax = {
        "semantics": cr.SEMANTIC_SUPPORT_FLOOR - 0.01,
        "relations": 0.0,
        "recency": 1.0,
        "obligation": 0.0,
        "provenance": 1.0,
    }
    assert cr._weighted(ax) < cr.ABSTAIN_THRESHOLD


def test_traad_obligation_er_adskilt_fra_relevans(monkeypatch):
    monkeypatch.setattr(
        "core.services.cross_session_threads.list_threads",
        lambda status=None: [
            {
                "thread_id": "T1",
                "topic": "paste-proveniens",
                "synopsis": "paste-proveniens i content_json",
                "status": "active",
            }
        ]
        if status == "active"
        else [],
    )
    from datetime import datetime, timezone

    out = cr._thread_candidates("paste-proveniens", datetime.now(timezone.utc))
    assert out, "tråden skal være en kandidat"
    assert out[0].axes["semantics"] > 0.0
    # Ét fælles ord etablerer ikke en forpligtelse
    assert out[0].axes["obligation"] == 0.0


def test_åben_forpligtelse_baerer_stadig_obligation(monkeypatch):
    monkeypatch.setattr(
        "core.services.open_loop_signal_tracking.build_runtime_open_loop_signal_surface",
        lambda limit=8: {
            "items": [
                {
                    "status": "open",
                    "title": "paste-proveniens",
                    "summary": "paste-proveniens i content_json",
                    "signal_id": "s1",
                }
            ]
        },
    )
    from datetime import datetime, timezone

    out = cr._open_loop_candidates("paste-proveniens", datetime.now(timezone.utc))
    assert out and out[0].axes["obligation"] == 1.0


def test_bloed_gate_ved_semantisk_floor():
    """Den semantiske støtte er blød: recency og provenance bærer proportionalt
    med semantikken (sem/(sem+FLOOR)) — ikke som en binær gate ved 0.25.

    Målt 25/12-2026: gaten gav et spring på 0.25 point for 0.05 i semantik, og
    alle 14 tabte korrekte relationer efter 54ca1855a havde sem=0.2.
    """
    from core.services import contextual_resolution as cr

    ax = {"semantics": 0.0, "relations": 0.0, "obligation": 0.0,
          "recency": 1.0, "provenance": 1.0}
    # Intet konstant gulv: ved sem=0 bidrager recency/provenance ikke.
    assert cr._weighted(ax) == 0.0

    lav = dict(ax, semantics=0.2)
    mid = dict(ax, semantics=0.5)
    høj = dict(ax, semantics=1.0)
    assert 0.0 < cr._weighted(lav) < cr._weighted(mid) < cr._weighted(høj)

    # Kontinuerlig over den gamle tærskel — intet spring ved 0.25.
    lige_under = dict(ax, semantics=0.24)
    lige_over = dict(ax, semantics=0.26)
    assert abs(cr._weighted(lige_over) - cr._weighted(lige_under)) < 0.05
