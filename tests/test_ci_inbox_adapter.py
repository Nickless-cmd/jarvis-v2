"""Tests for ci_inbox_adapter — durable CI results and their session binding.

Filen er gendannet fra main (blob ebe81648c) efter at den faldt ud af
fletningen 257ca2983. Testen dækker de to rene funktioner (results/remember)
og de to fejlveje i leveringen, uden at røre wake_gateway eller inbox_binding.
"""
from __future__ import annotations

import pytest

from core.services import ci_inbox_adapter as adapter


@pytest.fixture
def lager(monkeypatch):
    """In-memory erstatning for state_store — ingen filer, ingen lås."""
    gemt: dict = {}

    monkeypatch.setattr(adapter.state_store, "load_json", lambda navn, default: gemt.get(navn, default))

    class _Laas:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(adapter.state_store, "med_laas", lambda navn: _Laas())
    monkeypatch.setattr(
        adapter.state_store,
        "save_json_strict",
        lambda navn, data: gemt.__setitem__(navn, data),
    )
    return gemt


def test_results_er_tomt_uden_gemte_resultater(lager):
    assert adapter.results() == {}


def test_remember_gemmer_et_resultat_én_gang(lager):
    adapter.remember("ci-1", {"text": "grøn", "scope": {"owner_id": "bjorn"}})
    adapter.remember("ci-1", {"text": "ændret"})

    assert adapter.results()["ci-1"]["text"] == "grøn"


def test_resolve_authority_afviser_ukendt_kilde(lager):
    assert adapter.resolve_authority("findes-ikke", "result") is None


def test_resolve_authority_afviser_ugyldig_occurrence(lager):
    adapter.remember("ci-1", {"scope": {"owner_id": "bjorn", "session_id": "s1"}})

    assert adapter.resolve_authority("ci-1", "noget-andet") is None


def test_resolve_authority_afviser_resultat_uden_scope(lager):
    adapter.remember("ci-1", {"text": "grøn"})

    assert adapter.resolve_authority("ci-1", "result") is None


def test_deliver_pending_rapporterer_manglende_ejer(lager):
    adapter.remember("ci-1", {"text": "grøn"})

    udfald = adapter.deliver_pending()

    assert udfald["status"] == "delvist"
    assert udfald["antal"] == 0
    assert udfald["fejl"][0]["id"] == "ci-1"
    assert "ejer" in udfald["fejl"][0]["error"]


def test_deliver_pending_springer_allerede_leverede_over(lager):
    adapter.remember("ci-1", {"text": "grøn", "delivered": True})

    udfald = adapter.deliver_pending()

    assert udfald == {"status": "ok", "antal": 0, "fejl": []}
