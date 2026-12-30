"""Codex' review af ca03f9bbc (P2): et escapet kast dræber baggrundstråden.

``_loop`` kalder ``job.tick()`` uden egen fejlhåndtering. Lå den sidste ``max_ingest_id()``-læsning UDEN FOR tikkets beskyttede blok, slap en
forbigående lagerfejl (``StoreBusy`` mens vedligeholdelse holder låsen) ud af ``tick()``, og så stoppede al ingestion og projektion til
næste genstart. Et tick skal altid ende som et resultat: en fejl er en status og et hjerteslag, aldrig et dødt job.
"""
from __future__ import annotations

import threading
import time
from datetime import UTC, datetime

import pytest

from core.services import continuity_runtime as rt
from core.services.continuity_store import ContinuityStore, StoreBusy

NOW = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)


def _clock():
    return NOW


class _Bus:
    def recent_since_id(self, after_id, *, limit=100):
        return []


@pytest.fixture
def job(tmp_path, monkeypatch):
    state: dict = {}
    monkeypatch.setattr("core.runtime.db_core.get_runtime_state_value", lambda key, default=None: state.get(key, default))
    monkeypatch.setattr("core.runtime.db_core.set_runtime_state_value", lambda key, value: state.__setitem__(key, value))
    store = ContinuityStore(tmp_path / "continuity.db", clock=_clock)
    return rt.ContinuityRuntime(store, _Bus(), clock=_clock, probes=[], refresh_every=1000,
                                heartbeat_plan=lambda: {"enabled": False})


def test_en_forbigaaende_lagerfejl_ved_tickets_sidste_laesning_er_et_fejl_tick_og_ikke_et_kast(job):
    real = job.store.max_ingest_id
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] >= 2:  # første kald (restore-detektionen) lykkes; den SIDSTE læsning fejler
            raise StoreBusy("vedligeholdelse holder låsen")
        return real()

    job.store.max_ingest_id = flaky
    out = job.tick()  # må ikke kaste
    # det der nåede at blive indtaget (bridge-tilmeldingen; heartbeat er slået fra i planen) tæller stadig med
    assert out == {"status": "error", "added": 1, "refreshed": False, "error": "StoreBusy"}
    assert job.status.read()["status"] == "error"
    job.store.max_ingest_id = real
    assert job.tick()["status"] == "ok"  # kommer sig ved næste tick


def test_tick_slipper_aldrig_en_fejl_ud_selv_naar_kontakten_ikke_kan_laeses(job):
    real = job.switches.is_on

    def broken(path):
        raise OSError("runtime-state ikke til at læse")

    job.switches.is_on = broken
    out = job.tick()
    assert out == {"status": "error", "added": 0, "refreshed": False, "error": "OSError"}
    assert job.status.read()["status"] == "error"
    job.switches.is_on = real
    assert job.tick()["status"] == "ok"


def test_baggrundstraaden_overlever_forbigaaende_fejl_og_ingesterer_igen(job):
    real = job.store.max_ingest_id
    state = {"fail": True}

    def flaky():
        if state["fail"]:
            raise StoreBusy("vedligeholdelse holder låsen")
        return real()

    job.store.max_ingest_id = flaky
    stop = threading.Event()
    thread = threading.Thread(target=rt._loop, args=(job, 0.01, stop), daemon=True)
    thread.start()
    try:
        time.sleep(0.15)
        assert thread.is_alive()  # flere fejl-tick i træk har ikke slået tråden ihjel
        state["fail"] = False
        deadline = time.time() + 5
        while time.time() < deadline and (job.status.read() or {}).get("status") != "ok":
            time.sleep(0.02)
        assert (job.status.read() or {}).get("status") == "ok"
        assert thread.is_alive()
    finally:
        stop.set()
        thread.join(5)
