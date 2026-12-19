"""Guard changes register a deduplicated central incident without content."""
import logging

from core.services import flade_guard_incidents


def test_registers_incident_without_run_id_in_message(monkeypatch):
    calls = []
    monkeypatch.setattr(
        "core.runtime.db_central_incidents.record_central_incident",
        lambda **kw: calls.append(kw),
    )
    flade_guard_incidents._registrér(["a", "b"], run_id="run-secret")
    assert len(calls) == 1
    kw = calls[0]
    assert kw["cluster"] == "runtime"
    assert kw["nerve"] == "chat_surface_normalised"
    assert kw["kind"] == "jarvis_ui_repaired"
    assert kw["severity"] == "info"
    assert kw["dedup"] is True
    assert "run-secret" not in kw["message"]
    assert "2" in kw["message"]


def test_registration_failure_is_swallowed(monkeypatch, caplog):
    def boom(**kw):
        raise RuntimeError("db nede")

    monkeypatch.setattr("core.runtime.db_central_incidents.record_central_incident", boom)
    with caplog.at_level(logging.DEBUG):
        flade_guard_incidents._registrér(["a"], run_id="r")
    assert "kunne ikke registrere" in caplog.text
