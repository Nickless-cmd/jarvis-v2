"""Codex' review af 87fbe08e2 (P2): en gendannelse bag runtimens ryg må ikke efterlade den forbi hændelser restore'n har mistet.

Jobbet husker sin eventbus-position (``_cursor``) i hukommelsen. Gendannes et ældre snapshot mens jobbet lever, mister lageret de
observationer der kom efter snapshotten, men markøren står stadig efter dem, så de aldrig hentes igen fra den varige bus. Kodens egne
spor er næsten usynlige: tikkene lykkes, men en afsluttet episode ender som åben. Jobbet skal opdage at lageret er gået baglæns og
genfinde sin position (og sine tilmeldinger) i det gendannede lager.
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
    def __init__(self, events):
        self.events = events
        self.asked: list[int] = []

    def recent_since_id(self, after_id, *, limit=100):
        self.asked.append(after_id)
        return [e for e in self.events if e["id"] > after_id][:limit]


def _ev(i, kind):
    return {"id": i, "kind": kind, "payload": {"subject": "hb"}, "created_at": "2026-12-29T11:55:00+00:00"}


@pytest.fixture
def world(tmp_path, monkeypatch):
    state: dict = {}
    monkeypatch.setattr("core.runtime.db_core.get_runtime_state_value", lambda key, default=None: state.get(key, default))
    monkeypatch.setattr("core.runtime.db_core.set_runtime_state_value", lambda key, value: state.__setitem__(key, value))
    store = ContinuityStore(tmp_path / "continuity.db", clock=_clock)
    bus = _Bus([_ev(1, "heartbeat.degraded")])
    job = rt.ContinuityRuntime(store, bus, clock=_clock, probes=[], refresh_every=1000,
                               heartbeat_plan=lambda: {"enabled": True, "kill_switch": "enabled", "interval_minutes": 15})
    return job, bus, store, tmp_path


def _episodes(store):
    return [(e["subject"], e["closed_at"] is not None) for e in store.current_revision("shared").values["episodes"]]


def test_en_afsluttet_episode_forbliver_afsluttet_efter_en_gendannelse_midt_i_driften(world):
    job, bus, store, tmp = world
    job.tick()
    snapshot = tmp / "gammel.db"
    store.export_snapshot(snapshot)  # efter degraded, FØR recovered
    bus.events.append(_ev(2, "heartbeat.recovered"))
    job.tick()
    assert _episodes(store) == [("hb", True)]

    store.restore_snapshot(snapshot)  # recovered er nu væk fra lageret, men ikke fra den varige bus
    for _ in range(3):
        assert job.tick()["status"] == "ok"
    assert _episodes(store) == [("hb", True)]  # hentet igen fra bussen, ikke tabt for evigt
    assert 1 in bus.asked and bus.asked[-1] == 2  # positionen er lagerets (1), derefter bussens nyeste (2)


def test_tilmeldingerne_genskrives_hvis_restore_mistede_dem(world):
    job, bus, store, tmp = world
    snapshot = tmp / "foer.db"
    store.export_snapshot(snapshot)  # taget før jobbet har tilmeldt noget
    job.tick()
    kinds = lambda: sorted(o.source for _, o in store.observations() if o.kind == "source.monitoring_started")  # noqa: E731
    assert kinds() == ["bridge", "heartbeat"]

    store.restore_snapshot(snapshot)
    assert kinds() == []
    job.tick()
    assert kinds() == ["bridge", "heartbeat"]


def test_uden_en_gendannelse_nulstilles_positionen_aldrig(world):
    job, bus, store, _ = world
    for _ in range(4):
        job.tick()
    assert bus.asked == [0, 1, 1, 1]  # første tick finder positionen; resten fortsætter derfra, aldrig tilbage


def test_en_sletning_af_de_nyeste_raekker_regnes_ikke_som_en_gendannelse_der_taber_hændelser(world):
    job, bus, store, _ = world
    bus.events.append(_ev(2, "heartbeat.recovered"))
    job.tick()
    store.purge_source("heartbeat", reason="owner-delete")  # fjerner de nyeste rækker; tombstones spærrer dem for genindtagelse
    for _ in range(2):
        assert job.tick()["status"] == "ok"
    assert [o for _, o in store.observations() if o.source == "heartbeat" and o.kind != "source.monitoring_started"] == []


def test_efter_en_gendannelse_genudgives_projektionen_selv_naar_intet_nyt_hentes(world):
    job, bus, store, tmp = world
    job.tick()
    snapshot = tmp / "foer.db"
    store.export_snapshot(snapshot)
    from core.services.continuity_records import Observation
    lost = Observation(source="heartbeat", source_generation=1, seq=None, dedupe_key="sample:x", subject="hb", scope="shared",
                       kind="heartbeat.sample", occurred_at="2026-12-29T11:59:00Z", ingested_at="2026-12-29T11:59:00Z")
    assert store.add_observation(lost) == "added"  # kommer efter snapshotten og kan ikke hentes fra bussen igen
    assert job.tick()["added"] == 0  # jobbet har nu set lagerets højere position
    store.restore_snapshot(snapshot)
    assert "episodes" not in store.current_revision("shared").values  # restore blankede projektionen
    assert job.tick()["added"] == 0  # tilmeldingerne findes i snapshotten, bussen har intet nyt
    assert "episodes" in store.current_revision("shared").values  # alligevel genudgivet
    assert [o.dedupe_key for _, o in store.observations() if o.kind == "heartbeat.sample"] == []


def test_en_ekstern_skrivning_mellem_to_tick_nulstiller_ikke_markoeren(world):
    job, bus, store, _ = world
    bus.events.append(_ev(2, "ukendt.kind"))  # ikke indtaget, men markøren rykker forbi den
    job.tick()
    from core.services.continuity_records import Observation
    other = Observation(source="heartbeat", source_generation=1, seq=None, dedupe_key="sample:y", subject="hb", scope="shared",
                        kind="heartbeat.sample", occurred_at="2026-12-29T11:59:00Z", ingested_at="2026-12-29T11:59:00Z")
    assert store.add_observation(other) == "added"
    job.tick()
    assert bus.asked[-1] == 2  # fortsætter fra markøren, ikke fra lagerets (lavere) buspos
