"""Producenterne bærer deres egen identitet ind i regnskabet.

MÅLT 7/12-2026 (fase 2): ``costs`` havde 27.522 ``cheap``-rækker, 13.091
``cheap-balanced`` og 650 ``daemon`` uden ``run_id``. Den første konklusion var
«kørselsløse kald». Det var forkert: ``run_autonomy_context`` er en ContextVar,
og en ContextVar arves IKKE af en ny tråd. Identiteten blev sat — og tabt i
trådgrænsen.

Disse tests måler den anden halvdel: at producenterne faktisk SÆTTER identiteten,
så den findes når ``record_cost`` kaldes. Uden dem er ``inference_identity`` et
modul ingen kalder — samme fejlform som ``request_id``-feltet, der blev tilføjet
til INSERT'en uden at nogen gav det en værdi.

Testen patcher ``record_cost`` i stedet for at læse databasen: spørgsmålet er om
KONTEKSTEN bærer identiteten på det tidspunkt bogføringen sker. At ledgeren så
skriver felterne er dækket af ``test_inference_identity.py``.
"""
from __future__ import annotations

import pytest


@pytest.fixture
def _fanget(monkeypatch):
    """Fanger identiteten i det øjeblik ``record_cost`` bliver kaldt."""
    fanget: dict[str, str] = {}

    def _fake_record_cost(**_kw):
        from core.services.inference_identity import current_identity

        fanget.update(current_identity())

    monkeypatch.setattr("core.costing.ledger.record_cost", _fake_record_cost)
    monkeypatch.setattr("core.services.llm_pricing.compute_cost_usd", lambda *a, **k: 0.0)
    return fanget


def test_ollama_bogforing_baerer_lanen_som_producent(_fanget):
    """``lane`` ER producentens navn — den skal stå i identiteten, ikke kun i rækken."""
    from core.services import ollama_usage

    ollama_usage.bogfoer_ollama_kald_status(
        provider="ollama",
        model="deepseek-v4-flash:cloud",
        input_tokens=100,
        output_tokens=50,
        lane="brain_daemon",
        purpose="consolidation",
    )

    assert _fanget["producer"] == "brain_daemon"
    assert _fanget["purpose"] == "consolidation"
    assert _fanget["attempt_id"].startswith("att-")


def test_den_gamle_kontrakt_sender_purpose_videre(_fanget):
    """``bogfoer_ollama_kald`` er den vej de fleste kaldesteder bruger."""
    from core.services import ollama_usage

    ollama_usage.bogfoer_ollama_kald(
        provider="ollama",
        model="deepseek-v4-flash:cloud",
        input_tokens=10,
        output_tokens=5,
        lane="session_titling",
        purpose="titling",
    )

    assert _fanget["producer"] == "session_titling"
    assert _fanget["purpose"] == "titling"


def test_cheap_lanen_baerer_daemon_og_task_kind(monkeypatch):
    """Cheap-lanens egne felter er producent og formål — intet opdigtet."""
    from core.services import cheap_provider_runtime_selection as sel

    fanget: dict[str, str] = {}

    def _fake_impl(**_kw):
        from core.services.inference_identity import current_identity

        fanget.update(current_identity())
        return {"status": "completed"}

    monkeypatch.setattr(sel, "_execute_cheap_lane_via_pool_impl", _fake_impl)

    sel.execute_cheap_lane_via_pool(
        message="test", daemon="tool_tagger", task_kind="tagging"
    )

    assert fanget["producer"] == "tool_tagger"
    assert fanget["purpose"] == "tagging"


def test_cheap_lanen_uden_daemon_faar_lanens_eget_navn(monkeypatch):
    """Et tomt ``daemon``-felt er ærligt — men «cheap_lane» er sandere end tomt."""
    from core.services import cheap_provider_runtime_selection as sel

    fanget: dict[str, str] = {}

    def _fake_impl(**_kw):
        from core.services.inference_identity import current_identity

        fanget.update(current_identity())
        return {"status": "completed"}

    monkeypatch.setattr(sel, "_execute_cheap_lane_via_pool_impl", _fake_impl)

    sel.execute_cheap_lane_via_pool(message="test")

    assert fanget["producer"] == "cheap_lane"


def test_identiteten_nulstilles_efter_kaldet(_fanget):
    """En genbrugt worker-tråd må ikke bære en fremmed identitet videre."""
    from core.services import ollama_usage
    from core.services.inference_identity import current_identity

    ollama_usage.bogfoer_ollama_kald_status(
        provider="ollama", model="m", input_tokens=1, output_tokens=1,
        lane="brain_daemon",
    )

    efter = current_identity()
    assert efter["producer"] == "", "identiteten lækkede ud af kaldet"
    assert efter["attempt_id"] == ""


def test_provider_id_er_en_anden_ting_end_attempt_id():
    """Providerens id kan vi kun FANGE — det må aldrig opfindes eller blandes sammen."""
    from core.services.inference_identity import (
        attempt,
        current_identity,
        note_provider_request_id,
    )

    with attempt("cheap_lane", "test") as aid:
        forventet = note_provider_request_id("req-abc")
        ident = current_identity()

        assert forventet == "req-abc"
        assert ident["provider_request_id"] == "req-abc"
        assert ident["attempt_id"] == aid
        assert aid != "req-abc", "intern nøgle og provider-id må ikke være samme felt"
