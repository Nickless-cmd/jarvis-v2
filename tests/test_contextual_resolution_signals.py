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
