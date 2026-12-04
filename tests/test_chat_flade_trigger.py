"""Trigger-reglen i chat-prompten skal vaere de SAMME taerskler som guarden maaler.

Maalt 4/12-2026: reglen blev skrevet ind i CHAT_PRESENTATION_DECISION, men
ingen test bandt den til prosa_struktur_guardens konstanter. To sandheder om
"hvornaar noget burde have vaeret en flade" driver fra hinanden uden en vagt.
"""
from __future__ import annotations

from core.services.chat_response_policy import CHAT_PRESENTATION_DECISION
from core.services import prosa_struktur_guard as guard


def test_trigger_taerskler_er_guardens_egne() -> None:
    # Reglen citerer taersklerne i ord; de skal stemme med guardens konstanter.
    assert guard.MIN_LED == 3
    assert guard.MIN_TAL == 5
    assert guard.MIN_TABEL_RAEKKER == 4
    assert guard.MIN_TABEL_KOLONNER == 3
    assert "tre eller flere parallelle led" in CHAT_PRESENTATION_DECISION
    assert "fem eller flere tal" in CHAT_PRESENTATION_DECISION
    assert "fire rækker og tre kolonner" in CHAT_PRESENTATION_DECISION


def test_reglen_siger_prosa_ikke_er_gyldigt_svar() -> None:
    assert "ikke et gyldigt svar" in CHAT_PRESENTATION_DECISION
    assert "vælg fladen FØR" in CHAT_PRESENTATION_DECISION


def test_reglen_undtager_forklaring_og_samtale() -> None:
    assert "Prosa er stadig rigtigt til forklaring" in CHAT_PRESENTATION_DECISION
