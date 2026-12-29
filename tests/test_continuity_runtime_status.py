"""Continuity-v1 inkrement 5: delt statusflade mellem baggrundsjobbet og Centralen.

Jobbet kører i en anden proces end API'et, så status deles gennem continuity.db: ét hjerteslag pr. tick. Et
hjerteslag der er for gammelt er «står stille», ikke «ok». Intet hjerteslag er umålt, aldrig nul.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from core.services import continuity_runtime as rt
from core.services.continuity_runtime_status import RuntimeStatus, STALE_FACTOR
from core.services.continuity_store import ContinuityStore

T0 = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)


class Clock:
    def __init__(self):
        self.now = T0

    def __call__(self):
        return self.now


class Bus:
    def __init__(self, events=()):
        self.events = list(events)

    def recent_since_id(self, after_id, *, limit=100):
        return [e for e in self.events if e["id"] > after_id][:limit]


def _ev(i):
    return {"id": i, "kind": "heartbeat.degraded", "payload": {"subject": "hb"}, "created_at": "2026-12-29T11:55:00+00:00"}


@pytest.fixture
def world(tmp_path, monkeypatch):
    state: dict = {}
    monkeypatch.setattr("core.runtime.db_core.get_runtime_state_value", lambda key, default=None: state.get(key, default))
    monkeypatch.setattr("core.runtime.db_core.set_runtime_state_value", lambda key, value: state.__setitem__(key, value))
    clock = Clock()
    store = ContinuityStore(tmp_path / "continuity.db", clock=clock)
    job = rt.ContinuityRuntime(store, Bus([_ev(1), _ev(2)]), clock=clock, interval_s=30, probes=[])
    return job, clock, RuntimeStatus(store, clock=clock)


def test_uden_et_hjerteslag_er_jobbet_umaalt(world):
    _, _, status = world
    assert status.read() is None


def test_et_tick_skriver_et_hjerteslag_med_tal(world):
    job, clock, status = world
    job.tick()
    beat = status.read()
    assert beat == {
        "last_tick_at": "2026-12-29T12:00:00Z", "age_s": 0, "interval_s": 30, "stale": False, "status": "ok",
        "added": 4, "error": None, "ticks": 1, "pending": 0, "lost": 0, "degraded": False, "last_bus_id": 2,
    }


def test_alderen_vokser_og_et_gammelt_hjerteslag_er_staar_stille(world):
    job, clock, status = world
    job.tick()
    clock.now = T0 + timedelta(seconds=30 * STALE_FACTOR)
    assert status.read()["stale"] is False  # præcis på grænsen er endnu ikke stille
    clock.now = T0 + timedelta(seconds=30 * STALE_FACTOR + 1)
    beat = status.read()
    assert beat["stale"] is True and beat["age_s"] == 30 * STALE_FACTOR + 1


def test_en_slukket_kontakt_og_en_fejl_skriver_ogsaa_et_hjerteslag(world):
    job, clock, status = world
    job.switches.set("ingest", False, by="guard")
    job.tick()
    assert status.read()["status"] == "disabled"
    job.switches.set("ingest", True, by="owner")
    job.bus.recent_since_id = lambda *a, **k: (_ for _ in ()).throw(OSError("bus nede"))
    clock.now = T0 + timedelta(seconds=30)
    job.tick()
    beat = status.read()
    assert (beat["status"], beat["error"], beat["age_s"]) == ("error", "OSError", 0)


def test_koeen_og_tabt_daekning_staar_i_hjerteslaget(world):
    job, _, status = world
    job.ingestor.queue_limit = 1
    job.store.add_observation = lambda obs: (_ for _ in ()).throw(OSError(28, "No space left on device"))
    job.tick()
    beat = status.read()
    # kø på 1: den første af 4 (2 hændelser + 2 tilmeldinger) venter, de 3 øvrige er tabt og står som tabt dækning
    assert (beat["pending"], beat["lost"], beat["degraded"]) == (1, 3, True)


def test_en_ren_laeser_opretter_aldrig_tabellen_og_ser_umaalt(tmp_path):
    store = ContinuityStore(tmp_path / "c.db", clock=Clock())
    reader = RuntimeStatus(store, clock=Clock(), create=False)
    assert reader.read() is None
    with store.reader() as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    assert "runtime_status" not in tables


def test_fladen_viser_jobbets_hjerteslag_fra_en_anden_proces(world, tmp_path, monkeypatch):
    """Jobbet skriver, fladen læser — to forskellige objekter over samme fil, ligesom to processer."""
    from core.runtime import state_store
    from core.services.continuity_surface import DB_NAME, build_continuity_surface

    job, clock, _ = world
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path)
    assert (tmp_path / DB_NAME).exists()
    job.tick()
    out = build_continuity_surface(now=clock.now)
    assert out["runtime"]["status"] == "ok" and out["runtime"]["added"] == 4 and out["runtime"]["stale"] is False
    assert out["pending_delivery"] == {"pending": 0, "lost": 0, "degraded": False, "stale": False}
    later = build_continuity_surface(now=clock.now + timedelta(seconds=600))
    assert later["runtime"]["stale"] is True and later["pending_delivery"]["stale"] is True


def test_hjerteslaget_oplyser_det_interval_traaden_faktisk_koerer_med(world, monkeypatch):
    import time

    job, _, status = world
    monkeypatch.setattr(rt, "_build", lambda: job)
    assert rt.start_continuity_runtime(interval_s=7) is True
    try:
        deadline = time.monotonic() + 3
        while status.read() is None and time.monotonic() < deadline:
            time.sleep(0.01)
    finally:
        rt.stop_continuity_runtime()
    assert status.read()["interval_s"] == 7  # ikke standarden: ellers vurderes «står stille» mod forkert tal


def test_fladen_opretter_aldrig_status_tabellen_i_et_lager_uden_job(tmp_path, monkeypatch):
    from core.runtime import state_store
    from core.services.continuity_surface import DB_NAME, build_continuity_surface

    ContinuityStore(tmp_path / DB_NAME, clock=Clock())  # lageret findes, men jobbet har aldrig kørt
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path)
    out = build_continuity_surface(now=T0)
    assert out["runtime"] == {"measured": False}
    with ContinuityStore(tmp_path / DB_NAME, clock=Clock()).reader() as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    assert "runtime_status" not in tables  # en læsning opretter aldrig det den læser


def test_et_hjerteslag_der_ikke_kan_skrives_vaelter_ikke_jobbet(world):
    job, _, status = world
    real = status.write
    job.status.write = lambda **kw: (_ for _ in ()).throw(OSError("laas"))
    out = job.tick()
    assert out["status"] == "ok" and out["added"] == 4  # indtagelsen lykkedes; kun målingen af den fejlede
    job.status.write = real
