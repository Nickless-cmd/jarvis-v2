"""Reboot-awareness publisher gyldige events (dict-som-kind-bug fikset 1. jul)."""
import core.services.reboot_awareness_daemon as rad


def test_publish_uses_positional_str_kind(monkeypatch):
    captured = []
    monkeypatch.setattr("core.eventbus.bus.event_bus.publish",
                        lambda kind, payload=None, **k: captured.append((kind, payload)))
    # kald signal-handleren (skriver marker + publisher) via den interne emit på :186-stien
    # her: bekræft at modulet importerer og at publish-formen er (str, dict) i kildekoden
    import inspect
    src = inspect.getsource(rad)
    assert 'event_bus.publish({' not in src  # ingen dict-som-første-arg tilbage
    assert 'event_bus.publish("reboot.imminent"' in src or 'event_bus.publish(result["kind"]' in src


# ── `active` maa ikke vaere et modul-flag pr. proces (25/9-2026) ─────────
#
# Systemet stod «active: false» i mind-rapporten med summary «Genstartet
# uventet efter 42890s nede (oppe 5h14m)». Data'en var aegte — flaget var det
# ikke. `active` returnerede `_DETECTION_RUN`, som saettes naar detektionen
# koerer i DEN proces. `jarvis-api` serverer flader, `jarvis-runtime` tikker,
# saa overfladen blev bygget i en proces der aldrig havde koert detektionen.
#
# Samme fejlklasse som `_PENDING_APPROVALS` samme morgen.
from datetime import UTC, datetime, timedelta  # noqa: E402

import core.services.reboot_awareness_daemon as R  # noqa: E402


def _marker(monkeypatch, tmp_path, **felter):
    import json
    sti = tmp_path / "reboot_markers_jarvis-runtime.json"
    sti.write_text(json.dumps(felter), encoding="utf-8")
    monkeypatch.setattr(R, "_storage_dir", lambda: tmp_path)
    monkeypatch.setattr(R, "_storage_path", lambda service_id=None: sti)


def _nu(minutter_siden: float = 0.0) -> str:
    return (datetime.now(UTC) - timedelta(minutes=minutter_siden)).isoformat()


def test_active_afhaenger_IKKE_af_om_denne_proces_kortede_detektionen(
        monkeypatch, tmp_path):
    """KERNEN. Flaget er falsk her — overfladen skal stadig sige aktiv."""
    monkeypatch.setattr(R, "_DETECTION_RUN", False)
    _marker(monkeypatch, tmp_path,
            last_boot_event={"kind": "reboot.unexpected", "downtime_seconds": 42890},
            last_seen_at=_nu(1), last_boot_at=_nu(300))
    assert R.build_reboot_awareness_surface()["active"] is True, (
        "overfladen rapporterer stadig et modul-flag fra sin egen proces")


def test_uden_et_bod_event_er_den_ikke_aktiv(monkeypatch, tmp_path):
    """Ingen data, ingen lampe — og det er den aerlige udgave af «false»."""
    monkeypatch.setattr(R, "_DETECTION_RUN", True)
    _marker(monkeypatch, tmp_path, last_seen_at=_nu(1))
    assert R.build_reboot_awareness_surface()["active"] is False


def test_et_doedt_hjerteslag_slukker_lampen(monkeypatch, tmp_path):
    """Har ingen tikket i en halv time, er systemet ikke levende.

    Ellers ville lampen lyse for evigt efter den foerste genstart, og saa
    maalte den ingenting."""
    monkeypatch.setattr(R, "_DETECTION_RUN", True)
    _marker(monkeypatch, tmp_path,
            last_boot_event={"kind": "reboot.completed"},
            last_seen_at=_nu(45), last_boot_at=_nu(300))
    assert R.build_reboot_awareness_surface()["active"] is False


def test_et_ulaeseligt_tidsstempel_regnes_som_doedt(monkeypatch, tmp_path):
    monkeypatch.setattr(R, "_DETECTION_RUN", True)
    _marker(monkeypatch, tmp_path,
            last_boot_event={"kind": "reboot.completed"},
            last_seen_at="i gaar ved middagstid")
    assert R.build_reboot_awareness_surface()["active"] is False


def test_summary_og_uptime_er_uroerte(monkeypatch, tmp_path):
    """Kun flaget aendres — indholdet var rigtigt hele tiden."""
    monkeypatch.setattr(R, "_DETECTION_RUN", False)
    _marker(monkeypatch, tmp_path,
            last_boot_event={"kind": "reboot.unexpected", "downtime_seconds": 42890},
            last_seen_at=_nu(1), last_boot_at=_nu(60))
    ud = R.build_reboot_awareness_surface()
    assert ud["summary"], "summary forsvandt"
    assert ud["uptime_seconds"] is not None and ud["uptime_seconds"] > 3000


# ── Genstarter skal blive til incidents med faktisk tid (14/12-2026) ────
#
# Tre genstarter 10-11/12-2026 (to planlagte systemctl-restarts, én
# kernel-OOM) og fire hangs gav nul incidents i diagnostics:
# detect_reboot() publicerede kun et event-bus-event. Samtidig lå
# diagnosens tider 11-12 min efter de faktiske hændelser, fordi
# last_boot_at var detektionstikket (~15 min heartbeat-interval), ikke
# procestens start.
import sys  # noqa: E402
import types  # noqa: E402


def _detect(monkeypatch, tmp_path, *, process_start, **marker):
    """Kør detect_reboot() mod en marker-fil og fang incident-kaldet."""
    incidents = []
    fake_incidents = types.ModuleType("core.runtime.db_central_incidents")
    fake_incidents.record_central_incident = (
        lambda **kw: incidents.append(kw) or 1)
    monkeypatch.setitem(
        sys.modules, "core.runtime.db_central_incidents", fake_incidents)
    fake_bus = types.ModuleType("core.eventbus.bus")
    fake_bus.event_bus = types.SimpleNamespace(publish=lambda *a, **k: None)
    monkeypatch.setitem(sys.modules, "core.eventbus.bus", fake_bus)
    fake_check = types.ModuleType("core.services.reboot_repository_check")
    fake_check.schedule_check = lambda result: None
    monkeypatch.setitem(
        sys.modules, "core.services.reboot_repository_check", fake_check)
    monkeypatch.setattr(R, "_DETECTION_RUN", False)
    monkeypatch.setattr(R, "_EVENT_RESULT", None)
    monkeypatch.setattr(R, "_process_start_at", lambda: process_start)
    monkeypatch.setattr(R, "_storage_dir", lambda: tmp_path)
    monkeypatch.setattr(R, "_install_signal_handlers", lambda: {"installed": True})
    _marker(monkeypatch, tmp_path, **marker)
    result = R.detect_reboot()
    return result, incidents


def test_ren_genstart_bliver_info_incident_med_faktisk_tid(
        monkeypatch, tmp_path):
    """Graceful-markør fra samme pid = ren afslutning, men intentionen er
    stadig ukendt: SIGTERM beviser ikke "planned" (GPT-review R06)."""
    boot = datetime.now(UTC) - timedelta(minutes=12)
    result, incidents = _detect(
        monkeypatch, tmp_path, process_start=boot,
        last_seen_at=(boot - timedelta(minutes=4)).isoformat(),
        last_seen_pid=4242,
        last_shutdown_type="graceful",
        last_shutdown_pid=4242,
        last_shutdown_at=(boot - timedelta(seconds=30)).isoformat(),
    )
    assert result["classification"] == "clean_shutdown"
    assert result["intention"] == "unknown"
    assert result["outcome"] == "clean"
    assert result["kind"] == "reboot.completed"
    # Gabbet måles til procestarten (4 min), ikke til detektionen (16 min).
    assert result["downtime_seconds"] == 240
    assert len(incidents) == 1
    assert incidents[0]["kind"] == "restart_clean"
    assert incidents[0]["severity"] == "info"
    assert incidents[0]["ts"] == boot.isoformat()


def test_uventet_genstart_bliver_error_incident_med_ukendt_aarsag(
        monkeypatch, tmp_path):
    """OOM/kill: ingen graceful-markør = uventet, årsag ærligt ukendt."""
    boot = datetime.now(UTC) - timedelta(minutes=11)
    result, incidents = _detect(
        monkeypatch, tmp_path, process_start=boot,
        last_seen_at=(boot - timedelta(minutes=5)).isoformat(),
        last_seen_pid=4242,
    )
    assert result["classification"] == "unexpected"
    assert result["kind"] == "reboot.unexpected"
    assert len(incidents) == 1
    assert incidents[0]["kind"] == "restart_unexpected"
    assert incidents[0]["severity"] == "error"
    assert incidents[0]["ts"] == boot.isoformat()
    assert "årsag ukendt" in incidents[0]["message"]


def test_fremmed_graceful_markoer_klassificerer_ikke_som_planlagt(
        monkeypatch, tmp_path):
    """Markørfilen er delt mellem api og runtime: en markør fra en anden
    pid (eller en forældet markør) må ikke gøre en OOM-genstart ren."""
    boot = datetime.now(UTC) - timedelta(minutes=11)
    result, incidents = _detect(
        monkeypatch, tmp_path, process_start=boot,
        last_seen_at=(boot - timedelta(minutes=5)).isoformat(),
        last_seen_pid=4242,
        last_shutdown_type="graceful",
        last_shutdown_pid=9999,
        last_shutdown_at=(boot - timedelta(days=1)).isoformat(),
    )
    assert result["classification"] == "unexpected"
    assert incidents[0]["kind"] == "restart_unexpected"


def test_last_boot_at_er_procestarten_ikke_detektionen(
        monkeypatch, tmp_path):
    """Uptime/morgen-diagnosen læser last_boot_at — den skal være
    genstartens tid, så tiderne ikke forskydes et heartbeat-interval."""
    import json
    boot = datetime.now(UTC) - timedelta(minutes=12)
    _detect(
        monkeypatch, tmp_path, process_start=boot,
        last_seen_at=(boot - timedelta(minutes=4)).isoformat(),
        last_seen_pid=4242,
    )
    data = json.loads((tmp_path / "reboot_markers_jarvis-runtime.json").read_text())
    assert data["last_boot_at"] == boot.isoformat()
