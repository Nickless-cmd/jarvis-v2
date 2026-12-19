"""Repair failures may carry private model/provider content in exceptions."""
import logging

from core.services import flade_korrektion, flade_repair
from core.services.visible_followup_events import FollowupFailed


def test_repair_does_not_log_exception_text(monkeypatch, caplog):
    import core.services.prosa_struktur_guard as guard
    caplog.set_level(logging.DEBUG)

    def fail(_text):
        raise RuntimeError("PRIVATE_REPAIR_SENTINEL")

    monkeypatch.setattr(guard, "flade_mangel", fail)
    assert flade_repair.reparer_flade("plain text", scope="chat") == "plain text"
    assert "PRIVATE_REPAIR_SENTINEL" not in caplog.text


def test_correction_does_not_log_failed_provider_payload(monkeypatch, caplog):
    import core.services.jarvis_ui_guard as guard
    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(guard, "fejl_i_flader", lambda _: ["invalid"])

    def stream(**_kwargs):
        yield FollowupFailed(round_index=0, error="PRIVATE_PROVIDER_SENTINEL", summary="error")

    original = '```jarvis-ui\n{bad}\n```'
    assert flade_korrektion.korriger_flader(
        original, ["invalid"], stream_followup=stream, provider="test",
        model="test", base_messages=[],
    ) == original
    assert "PRIVATE_PROVIDER_SENTINEL" not in caplog.text


def test_incident_and_counter_failures_do_not_log_exception_text(monkeypatch, caplog):
    import core.runtime.db_central_incidents as incidents
    from core.services import flade_guard_incidents, flade_server_taeller
    caplog.set_level(logging.DEBUG)

    def fail(*_args, **_kwargs):
        raise RuntimeError("PRIVATE_DIAGNOSTIC_SENTINEL")

    monkeypatch.setattr(incidents, "record_central_incident", fail)
    monkeypatch.setattr(flade_server_taeller, "_tael_i_dag", fail)
    flade_guard_incidents._registrér(["change"], run_id="run")
    flade_server_taeller.noter("degraderet")
    assert "PRIVATE_DIAGNOSTIC_SENTINEL" not in caplog.text


def test_guard_failure_does_not_log_private_exception(monkeypatch, caplog):
    import core.services.jarvis_ui_guard as guard
    caplog.set_level(logging.DEBUG)

    def fail(*_args, **_kwargs):
        raise RuntimeError("PRIVATE_GUARD_SENTINEL")

    monkeypatch.setattr(guard, "_normalisér_indre", fail)
    source = '```jarvis-ui\n{bad}\n```'
    assert guard.normalisér(source, run_id="synthetic") == source
    assert "PRIVATE_GUARD_SENTINEL" not in caplog.text
