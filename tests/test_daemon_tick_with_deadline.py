"""Tests for _daemon_tick_with_deadline helper.

Bug 2026-05-17: en daemon der hænger på et LLM-kald forbi heartbeat-tick's
deadline holdt currently_ticking-låsen i timevis. Senere daemons i kæden
fyrede aldrig. Fix: wrap alle inline-daemons med per-call deadline så
ÉN langsom daemon ikke blokerer 20+ andre.

Disse tests verificerer at:
1. Hurtig daemon returnerer normalt (happy-path)
2. Daemon der hænger forbi deadline orphan'es og returnerer None
3. Orphan publisher heartbeat.daemon_tick_deadline_exceeded event
4. Exception i daemon swallow'es (returnerer None) — heartbeat fortsætter
"""
from __future__ import annotations

import time

from core.services import heartbeat_runtime as hb


def test_daemon_tick_with_deadline_returns_result_when_fast() -> None:
    """Happy-path: hurtig daemon returnerer result normalt."""
    def _fast_daemon() -> dict[str, str]:
        return {"status": "ok"}

    result = hb._daemon_tick_with_deadline(
        "test-fast", _fast_daemon, deadline_seconds=2.0,
    )
    assert result == {"status": "ok"}


def test_daemon_tick_with_deadline_orphans_on_timeout(monkeypatch) -> None:
    """Daemon der hænger forbi deadline orphan'es — returnerer None."""
    def _slow_daemon() -> dict[str, str]:
        time.sleep(5.0)  # langsommere end deadline
        return {"status": "should-not-reach"}

    events: list[tuple[str, dict]] = []
    monkeypatch.setattr(
        hb.event_bus, "publish",
        lambda name, payload: events.append((name, payload)),
    )

    t0 = time.perf_counter()
    result = hb._daemon_tick_with_deadline(
        "test-slow", _slow_daemon, deadline_seconds=0.5,
    )
    elapsed = time.perf_counter() - t0

    assert result is None, "orphaned daemon skal returnere None"
    assert elapsed < 2.0, f"deadline-tick må ikke vente fuld 5s, faktisk {elapsed:.1f}s"
    deadline_events = [e for e in events if e[0] == "heartbeat.daemon_tick_deadline_exceeded"]
    assert deadline_events, "forventede heartbeat.daemon_tick_deadline_exceeded event"
    assert deadline_events[0][1]["daemon"] == "test-slow"


def test_daemon_tick_timeout_naar_daemon_health_nerven(monkeypatch) -> None:
    """Timeout skal rapporteres til Centralen — ikke kun til eventbus'en.

    Uden dette returnerer wrapperen None, kalderen sender {} til
    record_daemon_tick, og _tick_fejl({}) er tom: et hængende dæmon-tick
    stod uden spor i daemon_health-nerven.
    """
    def _slow_daemon() -> dict[str, str]:
        time.sleep(5.0)
        return {"status": "should-not-reach"}

    noted: list[tuple[str, str]] = []
    from core.services import daemon_health

    monkeypatch.setattr(hb.event_bus, "publish", lambda name, payload: None)
    monkeypatch.setattr(
        daemon_health, "note_error",
        lambda daemon, error, **kw: noted.append((daemon, error)),
    )

    assert hb._daemon_tick_with_deadline(
        "test-deadline-health", _slow_daemon, deadline_seconds=0.5,
    ) is None
    assert noted == [("test-deadline-health", "deadline_exceeded (0.5s)")]


def test_daemon_tick_uden_timeout_rapporterer_ikke_fejl(monkeypatch) -> None:
    """Et tick der bliver færdig inden deadline må ikke sende en fejl til nerven."""
    noted: list[tuple[str, str]] = []
    from core.services import daemon_health

    monkeypatch.setattr(
        daemon_health, "note_error",
        lambda daemon, error, **kw: noted.append((daemon, error)),
    )

    assert hb._daemon_tick_with_deadline(
        "test-fast-health", lambda: {"status": "ok"}, deadline_seconds=2.0,
    ) == {"status": "ok"}
    assert noted == []


def test_daemon_tick_with_deadline_swallows_exception() -> None:
    """Exception i daemon må ikke bryde heartbeat-tick — returnerer None."""
    def _crashing_daemon() -> dict:
        raise RuntimeError("simuleret daemon-crash")

    result = hb._daemon_tick_with_deadline(
        "test-crash", _crashing_daemon, deadline_seconds=2.0,
    )
    assert result is None


def test_daemon_pool_genbruger_traaden_i_stedet_for_at_foede_per_kald() -> None:
    """Poolen skal genbruge traaden — foer kostede hvert kald foe+doed.

    Maalt 13/10-2026: en raa traad per kald kostede 52 us CPU mod 14 us for at
    genbruge en traad der allerede findes. Der er 61 kaldesteder, saa forskellen
    loeber op. Testen pinner at kald nr. 2..N ikke foeder nye traade.
    """
    def _fast() -> dict[str, str]:
        return {"status": "ok"}

    # Varm puljen op, saa vi maaler genbrug og ikke den foerste spawn.
    assert hb._daemon_tick_with_deadline(
        "pool-warm", _fast, deadline_seconds=2.0,
    ) == {"status": "ok"}
    before = dict(hb._DAEMON_POOL_STATS)
    for i in range(10):
        assert hb._daemon_tick_with_deadline(
            f"pool-{i}", _fast, deadline_seconds=2.0,
        ) == {"status": "ok"}
    after = dict(hb._DAEMON_POOL_STATS)

    assert after["spawned"] == before["spawned"], (
        f"kaldene foe/dte nye traade i stedet for at genbruge: {before} -> {after}"
    )
    assert after["reused"] == before["reused"] + 10


def test_daemon_pool_traade_er_daemon_og_blokerer_ikke() -> None:
    """Puljens traade skal vaere daemon-traade — og en haengende daemon maa ikke
    blokere det naeste kald.

    Daemon-flaget er ikke kosmetik: ThreadPoolExecutor bruger NON-daemon-workers
    og joiner dem ved interpreter-exit, saa en haengende daemon ville kunne
    blokere en genstart. De raa traade i dag er daemon=True — det skal bevares.
    """
    import threading as _th

    def _hang() -> None:
        time.sleep(30.0)

    assert hb._daemon_tick_with_deadline(
        "pool-hang", _hang, deadline_seconds=0.5,
    ) is None

    t0 = time.perf_counter()
    assert hb._daemon_tick_with_deadline(
        "pool-efter", lambda: {"ok": True}, deadline_seconds=2.0,
    ) == {"ok": True}
    elapsed = time.perf_counter() - t0
    assert elapsed < 1.0, f"kaldet efter en haengende daemon blev blokeret ({elapsed:.2f}s)"

    pool_threads = [t for t in _th.enumerate() if t.name == "daemon-tick-pool"]
    assert pool_threads, "forventede mindst én traad i puljen"
    assert all(t.daemon for t in pool_threads), "puljens traade SKAL vaere daemon-traade"


def test_crash_reaches_central_once_without_exception_text(monkeypatch) -> None:
    from types import SimpleNamespace

    from core.services import central_core

    observations = []
    monkeypatch.setattr(central_core, "central", lambda: SimpleNamespace(observe=observations.append))

    def crash():
        raise RuntimeError("private diagnostic")

    assert hb._daemon_tick_with_deadline("broken", crash, deadline_seconds=2.0) is None
    assert hb._daemon_tick_with_deadline("quiet", lambda: None, deadline_seconds=2.0) is None
    assert observations == [{
        "cluster": "system", "nerve": "daemon_health",
        "daemon": "broken", "ok": False, "error": "str: tick_crashed (RuntimeError)",
    }]


def test_crash_reporter_failure_keeps_none_and_next_tick(monkeypatch) -> None:
    from core.services import daemon_health

    calls = []

    def unavailable(name, error):
        calls.append((name, error))
        raise RuntimeError("unavailable")

    monkeypatch.setattr(daemon_health, "note_error", unavailable)
    assert hb._daemon_tick_with_deadline("arithmetic", lambda: 1 / 0, deadline_seconds=2.0) is None
    assert hb._daemon_tick_with_deadline("next", lambda: 42, deadline_seconds=2.0) == 42
    assert calls == [("arithmetic", "tick_crashed (ZeroDivisionError)")]


def test_crash_after_deadline_does_not_double_count(monkeypatch) -> None:
    from threading import Event

    from core.services import daemon_health

    release, finished = Event(), Event()
    dispatch = hb._daemon_pool_dispatch

    def track(runner, box):
        def run(box):
            try:
                runner(box)
            finally:
                finished.set()
        return dispatch(run, box)

    def late_crash():
        release.wait()
        raise RuntimeError("late")

    calls = []
    monkeypatch.setattr(hb, "_daemon_pool_dispatch", track)
    monkeypatch.setattr(hb.event_bus, "publish", lambda name, payload: None)
    monkeypatch.setattr(daemon_health, "note_error", lambda name, error: calls.append((name, error)))
    try:
        assert hb._daemon_tick_with_deadline("late", late_crash, deadline_seconds=0.05) is None
    finally:
        release.set()
    assert finished.wait(2.0)
    assert calls == [("late", "deadline_exceeded (0.05s)")]


def test_private_exception_name_and_message_stay_out_of_central(monkeypatch) -> None:
    from core.services import daemon_health

    class PrivateDiagnostic(Exception):
        def __str__(self):
            raise AssertionError("exception formatting is unsafe")

    def fail():
        raise PrivateDiagnostic("private details")

    calls = []
    monkeypatch.setattr(daemon_health, "note_error", lambda name, error: calls.append((name, error)))
    assert hb._daemon_tick_with_deadline("custom", fail, deadline_seconds=2.0) is None
    assert calls == [("custom", "tick_crashed (Exception)")]
