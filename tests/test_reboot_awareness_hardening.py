"""Regressionstests for GPT's review af PR #30 (R01–R12).

Hver test navngiver de krav (01–40) den dækker. Krav der kræver ægte
SQLite/lifecycle hos Jarvis er markeret i PR-beskrivelsen, ikke her.
"""
from __future__ import annotations

import json
import os
import signal
import sys
import threading
import types
from datetime import UTC, datetime, timedelta

import pytest

import core.services.reboot_awareness_daemon as R

_REAL_INSTALL_HANDLERS = R._install_signal_handlers


@pytest.fixture()
def env(monkeypatch, tmp_path):
    """Isoleret marker-mappe + fangede incidents/events/checks."""
    incidents: list[dict] = []
    fake_incidents = types.ModuleType("core.runtime.db_central_incidents")
    fake_incidents.record_central_incident = (
        lambda **kw: incidents.append(kw) or len(incidents))
    monkeypatch.setitem(sys.modules, "core.runtime.db_central_incidents",
                        fake_incidents)
    fake_bus = types.ModuleType("core.eventbus.bus")
    fake_bus.event_bus = types.SimpleNamespace(publish=lambda *a, **k: None)
    monkeypatch.setitem(sys.modules, "core.eventbus.bus", fake_bus)
    fake_check = types.ModuleType("core.services.reboot_repository_check")
    fake_check.schedule_check = lambda result: None
    monkeypatch.setitem(sys.modules, "core.services.reboot_repository_check",
                        fake_check)
    monkeypatch.setattr(R, "_storage_dir", lambda: tmp_path)
    monkeypatch.setattr(R, "_install_signal_handlers",
                        lambda: {"installed": True})
    monkeypatch.setattr(R, "_DETECTION_RUN", False)
    monkeypatch.setattr(R, "_EVENT_RESULT", None)
    monkeypatch.setattr(R, "_GENERATION", None)
    monkeypatch.delenv("JARVIS_SERVICE_ID", raising=False)
    monkeypatch.setenv("JARVIS_ENABLE_RUNTIME_SERVICES", "1")
    return types.SimpleNamespace(dir=tmp_path, incidents=incidents,
                                 monkeypatch=monkeypatch)


def _write(env, service="jarvis-runtime", **fields):
    path = env.dir / f"reboot_markers_{service}.json"
    path.write_text(json.dumps(fields), encoding="utf-8")
    return path


def _read(env, service="jarvis-runtime"):
    return json.loads(
        (env.dir / f"reboot_markers_{service}.json").read_text())


def _identity(pid=4242, ticks="111", service="jarvis-runtime"):
    return {"service_id": service, "boot_id": "boot-1", "host": "h",
            "pid": pid, "start_ticks": ticks, "invocation_id": "",
            "process_mark": f"h:{pid}:{ticks}"}


def _detect(env, boot, **marker):
    env.monkeypatch.setattr(R, "_process_start_at", lambda: boot)
    _write(env, **marker)
    return R.detect_reboot()


# ── R01/R02: ejerskab og samtidighed (krav 01–08) ────────────────────────

def test_api_og_runtime_har_separate_markerfiler(env, monkeypatch):
    """Krav 01–03: API-skrivning rører ikke runtime-state og omvendt."""
    boot = datetime.now(UTC) - timedelta(minutes=2)
    _detect(env, boot, last_seen_at=(boot - timedelta(minutes=5)).isoformat(),
            last_seen_pid=4242, identity=_identity(), generation=3)
    runtime_before = _read(env)
    monkeypatch.setenv("JARVIS_ENABLE_RUNTIME_SERVICES", "0")
    assert R._service_id() == "jarvis-api"
    R._save({"last_seen_at": "api"})
    assert _read(env) == runtime_before
    assert _read(env, "jarvis-api") == {"last_seen_at": "api"}


def test_samtidige_tik_og_shutdown_overskriver_ikke_hinanden(env):
    """Krav 04–05: låst RMW + separat shutdown-fil + unikke tmp-filer."""
    boot = datetime.now(UTC) - timedelta(minutes=2)
    _detect(env, boot, last_seen_at=(boot - timedelta(minutes=5)).isoformat(),
            last_seen_pid=4242, identity=_identity(), generation=1)
    errors = []

    def hammer():
        try:
            for _ in range(30):
                R._update_last_seen(9999)
                R._graceful_shutdown_marker()
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    threads = [threading.Thread(target=hammer) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    data = _read(env)  # gyldig JSON, ingen delvis skrivning (krav 08)
    assert data["last_boot_event"]["kind"] == "reboot.unexpected"
    shutdown = json.loads(
        (env.dir / "reboot_shutdown_jarvis-runtime.json").read_text())
    assert shutdown["shutdown_type"] == "graceful"


def test_samtidig_detektion_giver_en_logisk_incident(env):
    """Krav 06: én overgang, ét event_id, én incident."""
    boot = datetime.now(UTC) - timedelta(minutes=2)
    env.monkeypatch.setattr(R, "_process_start_at", lambda: boot)
    _write(env, last_seen_at=(boot - timedelta(minutes=5)).isoformat(),
           last_seen_pid=4242, identity=_identity(), generation=1)
    results = []
    threads = [threading.Thread(target=lambda: results.append(R.detect_reboot()))
               for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(env.incidents) == 1
    assert _read(env)["pending_incidents"] == []


def test_foraeldet_generation_overskriver_ikke_nyere(env):
    """Krav 07: gammel proces' heartbeat afvises efter nyere boot."""
    boot = datetime.now(UTC) - timedelta(minutes=2)
    _detect(env, boot, last_seen_at=(boot - timedelta(minutes=5)).isoformat(),
            last_seen_pid=4242, identity=_identity(), generation=5)
    seen_before = _read(env)["last_seen_at"]
    env.monkeypatch.setattr(R, "_GENERATION", 2)  # vi er den gamle proces
    assert R._update_last_seen(4242) is False
    assert _read(env)["last_seen_at"] == seen_before


# ── R04–R06: identitet og klassifikation (krav 09–18) ────────────────────

def test_pid_genbrug_med_nye_start_ticks_er_genstart(env, monkeypatch):
    """Krav 09–11: samme pid, anden starttid/boot = ny proces."""
    boot = datetime.now(UTC) - timedelta(minutes=2)
    current = R._identity()
    prev = dict(current, start_ticks="999999", boot_id="old-boot")
    result = _detect(
        env, boot,
        last_seen_at=(boot - timedelta(minutes=5)).isoformat(),
        last_seen_pid=current["pid"], identity=prev, generation=1)
    assert result["kind"] == "reboot.unexpected"


def test_samme_komplette_identitet_er_ikke_genstart(env):
    """Krav 10."""
    boot = datetime.now(UTC) - timedelta(minutes=2)
    result = _detect(
        env, boot,
        last_seen_at=(boot - timedelta(minutes=5)).isoformat(),
        last_seen_pid=R.os.getpid(), identity=R._identity(), generation=1)
    assert result is None
    assert env.incidents == []


@pytest.mark.parametrize("shutdown_offset_s,expected", [
    (-3600, "unexpected"),   # krav 13: før sidste tik (langt før)
    (3600, "unexpected"),    # krav 14/15: efter ny processtart/fremtid
    (-30, "clean_shutdown"),  # gyldig kronologi
])
def test_shutdown_kronologi_valideres(env, shutdown_offset_s, expected):
    boot = datetime.now(UTC) - timedelta(minutes=2)
    result = _detect(
        env, boot,
        last_seen_at=(boot - timedelta(minutes=5)).isoformat(),
        last_seen_pid=4242, identity=_identity(), generation=1,
        last_shutdown_type="graceful", last_shutdown_pid=4242,
        last_shutdown_at=(boot + timedelta(seconds=shutdown_offset_s)).isoformat())
    assert result["classification"] == expected
    if expected == "unexpected":
        assert result["shutdown_evidence"] == "invalid"


def test_fremmed_service_evidens_afvises(env):
    """Krav 12: shutdown-evidens fra anden identitet tæller ikke."""
    boot = datetime.now(UTC) - timedelta(minutes=2)
    shutdown = {"shutdown_at": (boot - timedelta(seconds=30)).isoformat(),
                "shutdown_type": "graceful", "evidence": "signal",
                "identity": _identity(pid=7777), "pid": 7777}
    (env.dir / "reboot_shutdown_jarvis-runtime.json").write_text(
        json.dumps(shutdown))
    result = _detect(
        env, boot,
        last_seen_at=(boot - timedelta(minutes=5)).isoformat(),
        last_seen_pid=4242, identity=_identity(), generation=1)
    assert result["classification"] == "unexpected"
    assert result["shutdown_evidence"] == "invalid"


def _ticks_for(moment):
    """start_ticks for et tidspunkt i denne boot (samme regning som koden)."""
    btime = None
    for line in open("/proc/stat", encoding="utf-8"):
        if line.startswith("btime "):
            btime = int(line.split()[1])
            break
    tps = os.sysconf("SC_CLK_TCK")
    return int((moment.timestamp() - btime) * tps)


def test_forgaenger_doed_foer_foerste_tik_giver_ren_nedlukning(env):
    """Generation 190: forgængeren levede mellem to tik.

    Markøren bærer forgængerens egen identitet, mens tilstanden husker
    den sidst tikkende proces. Evidensen er ægte når forgængeren
    startede efter sidste tik og lukkede før den nye proces.
    """
    boot = datetime.now(UTC) - timedelta(minutes=1)
    prev_seen = boot - timedelta(minutes=10)
    intermediate = dict(
        _identity(pid=5555, ticks=str(_ticks_for(prev_seen + timedelta(minutes=5)))),
        boot_id=R._boot_id())
    shutdown = {"shutdown_at": (boot - timedelta(seconds=30)).isoformat(),
                "shutdown_type": "graceful", "evidence": "signal",
                "identity": intermediate, "pid": 5555}
    (env.dir / "reboot_shutdown_jarvis-runtime.json").write_text(
        json.dumps(shutdown))
    result = _detect(
        env, boot,
        last_seen_at=prev_seen.isoformat(), last_seen_pid=4242,
        identity=_identity(pid=4242, ticks=str(_ticks_for(prev_seen - timedelta(minutes=5)))),
        generation=1)
    assert result["classification"] == "clean_shutdown"
    assert result["shutdown_evidence"] == "observed"
    assert result["outcome"] == "clean"


def test_stale_markoer_fra_aeldre_proces_afvises_stadig(env):
    """Et markør der ligger fra en proces FØR sidste tik er ikke evidens."""
    boot = datetime.now(UTC) - timedelta(minutes=1)
    prev_seen = boot - timedelta(minutes=5)
    old = dict(
        _identity(pid=4444, ticks=str(_ticks_for(prev_seen - timedelta(minutes=30)))),
        boot_id=R._boot_id())
    shutdown = {"shutdown_at": (prev_seen - timedelta(minutes=20)).isoformat(),
                "shutdown_type": "graceful", "evidence": "signal",
                "identity": old, "pid": 4444}
    (env.dir / "reboot_shutdown_jarvis-runtime.json").write_text(
        json.dumps(shutdown))
    result = _detect(
        env, boot,
        last_seen_at=prev_seen.isoformat(), last_seen_pid=4242,
        identity=_identity(pid=4242, ticks=str(_ticks_for(prev_seen - timedelta(minutes=1)))),
        generation=1)
    assert result["classification"] == "unexpected"
    assert result["shutdown_evidence"] == "invalid"


def test_sigterm_alene_beviser_ikke_planned(env):
    """Krav 16–17: ren afslutning, intention ukendt, aldrig falsk planned."""
    boot = datetime.now(UTC) - timedelta(minutes=2)
    result = _detect(
        env, boot,
        last_seen_at=(boot - timedelta(minutes=5)).isoformat(),
        last_seen_pid=4242, identity=_identity(), generation=1,
        last_shutdown_type="graceful", last_shutdown_pid=4242,
        last_shutdown_at=(boot - timedelta(seconds=30)).isoformat())
    assert result["outcome"] == "clean"
    assert result["intention"] == "unknown"
    assert result["cause"] == "unknown"
    assert env.incidents[0]["kind"] == "restart_clean"


# ── R03: pending og crash recovery (krav 19–28) ──────────────────────────

def _failing_incidents(env, monkeypatch):
    fake = types.ModuleType("core.runtime.db_central_incidents")
    fake.record_central_incident = lambda **kw: None  # DB-fejl sluges til None
    monkeypatch.setitem(sys.modules, "core.runtime.db_central_incidents", fake)


def test_db_fejl_bevarer_pending_og_retry_leverer(env, monkeypatch):
    """Krav 19–23: None = ikke kvitteret; recovery leverer pending."""
    _failing_incidents(env, monkeypatch)
    boot = datetime.now(UTC) - timedelta(minutes=2)
    _detect(env, boot, last_seen_at=(boot - timedelta(minutes=5)).isoformat(),
            last_seen_pid=4242, identity=_identity(), generation=1)
    assert len(_read(env)["pending_incidents"]) == 1
    # DB kommer tilbage: næste tik leverer og kvitterer.
    fake = types.ModuleType("core.runtime.db_central_incidents")
    fake.record_central_incident = lambda **kw: env.incidents.append(kw) or 7
    monkeypatch.setitem(sys.modules, "core.runtime.db_central_incidents", fake)
    R.tick()
    assert len(env.incidents) == 1
    assert _read(env)["pending_incidents"] == []


def test_pending_overlever_yderligere_genstart(env, monkeypatch):
    """Krav 26–27: flere pending bevares individuelt over genstarter."""
    _failing_incidents(env, monkeypatch)
    boot = datetime.now(UTC) - timedelta(minutes=2)
    _detect(env, boot, last_seen_at=(boot - timedelta(minutes=5)).isoformat(),
            last_seen_pid=4242, identity=_identity(), generation=1)
    first_id = _read(env)["pending_incidents"][0]["event_id"]
    # Ny proces (ny identitet) detekterer igen med DB stadig nede.
    monkeypatch.setattr(R, "_DETECTION_RUN", False)
    monkeypatch.setattr(R, "_EVENT_RESULT", None)
    monkeypatch.setattr(R, "_identity",
                        lambda: _identity(pid=5555, ticks="222"))
    boot2 = datetime.now(UTC) - timedelta(minutes=1)
    monkeypatch.setattr(R, "_process_start_at", lambda: boot2)
    R.detect_reboot()
    pending = _read(env)["pending_incidents"]
    assert len(pending) == 2
    assert pending[0]["event_id"] == first_id
    assert pending[0]["event_id"] != pending[1]["event_id"]


def test_stabilt_event_id_ved_replay(env):
    """Krav 25 (daemon-siden): samme overgang giver samme event_id."""
    prev, new = _identity(), _identity(pid=5555, ticks="222")
    assert (R._stable_event_id("jarvis-runtime", prev, new)
            == R._stable_event_id("jarvis-runtime", prev, new))
    assert (R._stable_event_id("jarvis-runtime", prev, new)
            != R._stable_event_id("jarvis-runtime", new, prev))


def test_persistensfejl_er_ikke_falsk_succes(env, monkeypatch):
    """Krav 24/28: kan overgangen ikke persistéres, meldes ingen detektion."""
    boot = datetime.now(UTC) - timedelta(minutes=2)
    _write(env, last_seen_at=(boot - timedelta(minutes=5)).isoformat(),
           last_seen_pid=4242, identity=_identity(), generation=1)
    monkeypatch.setattr(R, "_process_start_at", lambda: boot)
    monkeypatch.setattr(R, "_atomic_write_json",
                        lambda *a, **k: (_ for _ in ()).throw(OSError("disk")))
    assert R.detect_reboot() is None
    assert R._DETECTION_RUN is False  # genforsøges ved næste tik
    assert env.incidents == []


# ── R09–R11: tid og markørstatus (krav 29–35, 40) ───────────────────────

def test_korrupt_marker_er_ikke_first_boot_og_bevares(env):
    """Krav 29: korrupt evidens bevares, klassifikation ukendt."""
    (env.dir / "reboot_markers_jarvis-runtime.json").write_text("{ikke json")
    boot = datetime.now(UTC) - timedelta(minutes=2)
    env.monkeypatch.setattr(R, "_process_start_at", lambda: boot)
    result = R.detect_reboot()
    assert result["kind"] == "reboot.unknown"
    assert result["classification"] == "unknown"
    assert list(env.dir.glob("*.corrupt-*"))
    assert env.incidents[0]["kind"] == "restart_unknown"


def test_manglende_marker_er_aegte_first_boot(env):
    """Krav 31: kun aldrig-initialiseret state er first_boot, ingen incident."""
    boot = datetime.now(UTC) - timedelta(minutes=2)
    env.monkeypatch.setattr(R, "_process_start_at", lambda: boot)
    result = R.detect_reboot()
    assert result["kind"] == "reboot.first_boot"
    assert env.incidents == []
    assert _read(env)["pending_incidents"] == []


def test_fremtidigt_heartbeat_er_ikke_liveness(env):
    """Krav 32/34: fremtidig tid tæller ikke som levende."""
    now = datetime.now(UTC)
    assert R._tikket_for_nylig((now + timedelta(hours=1)).isoformat(), now) is False
    assert R._tikket_for_nylig((now - timedelta(minutes=1)).isoformat(), now) is True


def test_naive_timestamps_kaster_ikke(env):
    """Krav 33: naive tider tolkes eksplicit, ingen TypeError."""
    parsed, quality = R._parse_ts_quality("2026-12-15T10:00:00")
    assert parsed is not None and parsed.tzinfo is not None
    assert quality == "naive_assumed_utc"
    assert R._tikket_for_nylig("2026-12-15T10:00:00", datetime.now(UTC)) in (True, False)


def test_gab_er_oevre_graense_ikke_maalt_nedetid(env):
    """Krav 40/R10: summary og incident skelner gab fra nedetid."""
    boot = datetime.now(UTC) - timedelta(minutes=2)
    result = _detect(
        env, boot,
        last_seen_at=(boot - timedelta(minutes=5)).isoformat(),
        last_seen_pid=4242, identity=_identity(), generation=1)
    assert result["heartbeat_gap_seconds"] == 300
    assert result["downtime_upper_bound_seconds"] == 300
    assert result["observed_downtime_seconds"] is None
    assert "ikke målt nedetid" in env.incidents[0]["message"]
    surface = R.build_reboot_awareness_surface()
    assert "s nede" not in surface["summary"]
    assert surface["pending_incidents"] == 0
    assert surface["generation"] == 2


# ── Codex-fund på PR #36 ─────────────────────────────────────────────────

def test_forbigaaende_transitionfejl_taber_ikke_incidenten(env, monkeypatch):
    """Codex P1: fejler første transition-skrivning, må tick() ikke
    fremrykke markørens identitet; næste tik skal registrere genstarten."""
    boot = datetime.now(UTC) - timedelta(minutes=2)
    # Legacy-markør uden identity: det er her, heartbeat førhen skrev
    # den nye identitet og næste tik tog same_identity-grenen.
    _write(env, last_seen_at=(boot - timedelta(minutes=5)).isoformat(),
           last_seen_pid=4242, generation=1)
    monkeypatch.setattr(R, "_process_start_at", lambda: boot)
    real_write = R._atomic_write_json
    calls = {"n": 0}

    def flaky_write(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("forbigående diskfejl")
        return real_write(*args, **kwargs)

    monkeypatch.setattr(R, "_atomic_write_json", flaky_write)
    assert R.tick() == {"ok": False}  # fejlet tik, markøren urørt
    marker = _read(env)
    assert "identity" not in marker
    assert "last_boot_event" not in marker
    assert env.incidents == []

    assert R.tick() == {"ok": True}  # genopdaget og registreret
    marker = _read(env)
    assert marker["last_boot_event"]["kind"] == "reboot.unexpected"
    assert len(env.incidents) == 1


def test_handler_retry_bevarer_previous_handlers(env, monkeypatch):
    """Codex P2: retry af handler-installation må ikke slette de gemte
    previous handlers, så custom shutdown-cleanup stadig kaldes."""
    def custom_term(signum, frame):  # pragma: no cover - kaldes ikke her
        pass

    def custom_int(signum, frame):  # pragma: no cover - kaldes ikke her
        pass

    monkeypatch.setattr(R, "_HANDLER_STATUS", {
        "installed": True, "previous": {}, "errors": {},
        "previous_handlers": {signal.SIGTERM: custom_term,
                              signal.SIGINT: custom_int},
    })
    # Begge signaler har allerede vores handler installeret (retry).
    monkeypatch.setattr(signal, "getsignal", lambda signum: R._signal_handler)
    monkeypatch.setattr(signal, "signal", lambda *a, **k: None)

    status = _REAL_INSTALL_HANDLERS()
    assert status["previous_handlers"][signal.SIGTERM] is custom_term
    assert status["previous_handlers"][signal.SIGINT] is custom_int

    # Og en retry mere ændrer stadig ingenting.
    status = _REAL_INSTALL_HANDLERS()
    assert status["previous_handlers"][signal.SIGTERM] is custom_term
    assert status["previous_handlers"][signal.SIGINT] is custom_int


def test_failed_directory_fsync_is_not_reported_as_durable(monkeypatch, tmp_path):
    def fail(_fd):
        raise OSError("fsync failed")
    monkeypatch.setattr(R.os, "fsync", fail)
    with pytest.raises(OSError, match="fsync failed"):
        R._fsync_dir(tmp_path)
