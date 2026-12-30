"""Codex' review af 2abd3b4ba (P2): en mislykket publicering må ikke melde sig som et sundt tick.

``Projector.refresh`` fanger lagringsfejl og returnerer ``None`` med ``last_outcome='storage_error'``. Runtimen ignorerede resultatet,
så tikket rapporterede ``status='ok'`` og ``refreshed=True`` og skrev et sundt hjerteslag for Centralen, mens ingen revision blev
udgivet. En fejl der bliver til en værdi man ikke kan skelne fra et lovligt svar er den klasse fejl vi ikke vil have.
"""
from __future__ import annotations

from datetime import UTC, datetime

import pytest

from core.services import continuity_runtime as rt
from core.services.continuity_store import ContinuityStore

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


def _fail_publish(job):
    real = job.store.publish

    def broken(*a, **k):
        raise OSError(28, "No space left on device")

    job.store.publish = broken
    return real


def test_en_mislykket_publicering_er_en_fejl_i_tikket_og_i_hjerteslaget(job):
    _fail_publish(job)
    out = job.tick()
    assert out == {"status": "error", "added": 1, "refreshed": False, "error": "storage_error"}
    assert job.store.current_revision("shared") is None
    beat = job.status.read()
    assert (beat["status"], beat["error"]) == ("error", "storage_error")


def test_jobbet_kommer_sig_og_naeste_tick_er_sundt_igen(job):
    real = _fail_publish(job)
    assert job.tick()["status"] == "error"
    job.store.publish = real
    out = job.tick()
    assert (out["status"], out["error"], out["refreshed"]) == ("ok", None, True)
    assert job.store.current_revision("shared") is not None
    assert job.status.read()["status"] == "ok"


def test_en_udgivet_revision_er_et_sundt_tick(job):
    out = job.tick()
    assert out == {"status": "ok", "added": 1, "refreshed": True, "error": None}
    assert job.projector.last_outcome == "published"


def test_en_uaendret_projektion_er_stadig_et_sundt_og_opdateret_tick(job):
    job.tick()
    job.projector.needs_refresh = True  # tvinger en genberegning uden nyt input
    out = job.tick()
    assert (out["status"], out["error"], out["refreshed"]) == ("ok", None, True)
    assert job.projector.last_outcome == "unchanged"


def test_en_anden_skriver_med_leasen_giver_ikke_en_udgivelse_og_meldes_ikke_som_opdateret(job):
    job.store.acquire_lease("shared", "en-anden-proces", ttl_s=3600)
    out = job.tick()
    assert job.projector.last_outcome == "stale_writer"
    assert out["status"] == "ok" and out["error"] is None
    assert out["refreshed"] is False  # intet blev udgivet
    assert job.store.current_revision("shared") is None


def test_et_behov_for_genberegning_efter_input_midt_i_beregningen_udloeser_en_refresh_naeste_tick(job):
    job.tick()
    calls = []
    real = job.projector.refresh
    job.projector.refresh = lambda **kw: (calls.append(kw), real(**kw))[1]
    assert job.tick()["refreshed"] is False and calls == []  # intet er forfaldent
    job.projector.needs_refresh = True
    job.tick()
    assert len(calls) == 1
