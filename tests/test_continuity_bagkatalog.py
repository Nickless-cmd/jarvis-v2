"""Opstart af continuity: bus-bagkataloget springes over, og positionen findes ud fra ALLE indtagne bus-observationer.

Målt på CT105 30/12-2026 efter første deploy:
1. Jobbet startede uden gemt position og læste bussen fra id 0 i skridt på 4.000 pr. tick. events-tabellen havde 3,3 mio. rækker, så det tog cirka
   8 timer at nå nutiden, og heartbeat så imens ud som 14 dage tavs. Nu hoppes frem til bussens hoved minus et vindue, og det oversprungne er et
   EKSPLICIT hul (aldrig stilhed, aldrig en opfundet måling).
2. ``max_bus_seq()`` talte kun observationer med nøglepræfikset ``bus:``. Indtagne heartbeat-målinger har ``sample:``, så positionen var 0
   efter en genstart og hele historikken ville afspilles igen. Positionen er nu den højeste af begge slags.
"""
from __future__ import annotations

from datetime import UTC, datetime

import pytest

from core.services import continuity_runtime as rt
from core.services.continuity_records import Observation
from core.services.continuity_store import ContinuityStore

NOW = datetime(2026, 12, 30, 9, 0, tzinfo=UTC)
NOW_ISO = "2026-12-30T09:00:00Z"


def _clock():
    return NOW


def O(kind, key, *, source="heartbeat", seq=None, at="2026-12-16T09:50:04Z"):
    return Observation(source=source, source_generation=1, seq=seq, dedupe_key=key, subject=source, scope="shared", kind=kind,
                       occurred_at=at, ingested_at=at)


class Bus:
    """Den rigtige buss grænseflade: recent (nyeste først) og recent_since_id (stigende)."""

    def __init__(self, head, events=()):
        self.head = head
        self.events = list(events)
        self.asked: list[int] = []

    def recent(self, limit=50):
        return [{"id": self.head, "kind": "x", "created_at": NOW_ISO, "payload": {}}][:limit]

    def recent_since_id(self, after_id, *, limit=100):
        self.asked.append(after_id)
        return [e for e in self.events if e["id"] > after_id][:limit]


@pytest.fixture
def make(tmp_path, monkeypatch):
    state: dict = {}
    monkeypatch.setattr("core.runtime.db_core.get_runtime_state_value", lambda key, default=None: state.get(key, default))
    monkeypatch.setattr("core.runtime.db_core.set_runtime_state_value", lambda key, value: state.__setitem__(key, value))
    monkeypatch.setattr(rt, "BACKLOG_LIMIT_EVENTS", 1_000)
    monkeypatch.setattr(rt, "BACKLOG_WINDOW_EVENTS", 100)

    def _make(bus, store=None):
        store = store or ContinuityStore(tmp_path / "continuity.db", clock=_clock)
        return rt.ContinuityRuntime(store, bus, clock=_clock, probes=[], refresh_every=1000,
                                    heartbeat_plan=lambda: {"enabled": False})
    return _make


# ── positionen ──────────────────────────────────────────────────────────────

def test_positionen_er_den_hoejeste_af_baade_bus_og_sample_noegler(tmp_path):
    store = ContinuityStore(tmp_path / "c.db", clock=_clock)
    assert store.max_bus_seq() == 0
    assert store.add_observation(O("heartbeat.degraded", "bus:300", seq=300)) == "added"
    assert store.add_observation(O("heartbeat.sample", "sample:heartbeat:2026-12-16T09:50", seq=12_484_171)) == "added"
    assert store.add_observation(O("bridge.sample", "probe:1", source="bridge", seq=99_999_999)) == "added"  # ikke bus-oprindelse
    assert store.add_observation(O("source.monitoring_started", "monitoring_started:bridge", source="bridge")) == "added"  # ingen seq
    assert store.max_bus_seq() == 12_484_171


def test_en_bridge_probe_med_sample_noegle_er_ikke_en_bus_observation(tmp_path):
    """Målt på CT105 30/12: probens målinger hedder ``sample:bridge:<proces>:<ejer>:<klient>`` (samme præfiks som heartbeat-målinger) og har INGEN
    seq. De talte med i ``last_bus_time``, så et overset bagkatalog fik et hul på 20 sekunder i stedet for cirka tolv dage."""
    store = ContinuityStore(tmp_path / "c.db", clock=_clock)
    store.add_observation(O("heartbeat.sample", "sample:heartbeat:2026-12-18T20:58", seq=12_484_171, at="2026-12-18T20:58:03Z"))
    for i, at in enumerate(("2026-12-30T09:24:21Z", "2026-12-30T09:28:39Z")):
        key = f"sample:bridge:api:f117fb9c:jarvisx:{i}"
        assert store.add_observation(O("bridge.sample", key, source="bridge", seq=None, at=at)) == "added"
    assert store.last_bus_time() == "2026-12-18T20:58:03Z"  # den sidste RIGTIGE bus-observation, ikke probens
    assert store.max_bus_seq() == 12_484_171


def test_tidspunktet_for_sidste_bus_observation_ignorerer_alt_andet(tmp_path):
    store = ContinuityStore(tmp_path / "c.db", clock=_clock)
    assert store.last_bus_time() is None
    store.add_observation(O("heartbeat.sample", "sample:heartbeat:a", seq=10, at="2026-12-16T09:50:04Z"))
    store.add_observation(O("heartbeat.degraded", "bus:11", seq=11, at="2026-12-17T08:00:00Z"))
    store.add_observation(O("bridge.sample", "probe:z", source="bridge", seq=12, at="2026-12-29T08:00:00Z"))  # ikke bus-oprindelse
    store.add_observation(O("source.monitoring_started", "monitoring_started:x", at="2026-12-30T08:00:00Z"))
    assert store.last_bus_time() == "2026-12-17T08:00:00Z"


# ── springet ────────────────────────────────────────────────────────────────

def test_en_opstart_langt_bag_bussen_hopper_frem_og_hentede_aldrig_bagkataloget(make):
    bus = Bus(head=1_000_000, events=[{"id": 1_000_000 - 50, "kind": "heartbeat.degraded", "payload": {"subject": "hb"},
                                       "created_at": "2026-12-30T08:59:00+00:00"}])
    job = make(bus)
    job.store.add_observation(O("heartbeat.sample", "sample:heartbeat:old", seq=500))  # tidligere overvaaget, langt bagud
    out = job.tick()
    assert out["status"] == "ok"
    assert bus.asked[0] == 999_900  # hoved minus vindue, ikke 500
    assert min(bus.asked) == 999_900
    kept = [o for _, o in job.store.observations() if o.kind == "heartbeat.degraded"]
    assert [o.seq for o in kept] == [999_950]  # hændelsen inde i vinduet blev hentet


def test_det_oversprungne_er_et_eksplicit_hul_fra_sidste_maaling_til_nu(make):
    job = make(Bus(head=1_000_000))
    job.store.add_observation(O("heartbeat.sample", "sample:heartbeat:old", seq=500, at="2026-12-16T09:50:04Z"))
    job.tick()
    lost = [o for _, o in job.store.observations() if o.kind == "source.coverage_lost"]
    assert sorted(o.source for o in lost) == ["bridge", "heartbeat"]
    for o in lost:
        assert o.dedupe_key == "backlog_skipped:500:999900"
        assert (o.fields["start"], o.fields["end"], o.fields["reason"]) == ("2026-12-16T09:50:04Z", NOW_ISO, "backlog_skipped")
    for _ in range(10):  # tidsbaserede huller publiceres ved periodisk refresh
        job.tick()
    gaps = [g for g in job.store.current_revision("shared").values["unknown_intervals"] if g["reason"] == "coverage_lost"]
    assert sorted((g["source"], g["start"], g["end"], g["state"]) for g in gaps) == [
        ("bridge", "2026-12-16T09:50:04Z", NOW_ISO, "unknown"), ("heartbeat", "2026-12-16T09:50:04Z", NOW_ISO, "unknown")]


def test_et_helt_nyt_lager_hopper_ogsaa_men_opfinder_intet_hul(make):
    bus = Bus(head=1_000_000)
    job = make(bus)  # intet er nogensinde overvaaget: der er intet at have mistet
    job.tick()
    assert bus.asked[0] == 999_900
    assert [o for _, o in job.store.observations() if o.kind == "source.coverage_lost"] == []


def test_inden_for_graensen_hentes_alt_fra_lagerets_position(make):
    bus = Bus(head=1_400)
    job = make(bus)
    job.store.add_observation(O("heartbeat.sample", "sample:heartbeat:old", seq=500))
    job.tick()
    assert bus.asked[0] == 500  # 900 bagud er under grænsen: ingen spring
    assert [o for _, o in job.store.observations() if o.kind == "source.coverage_lost"] == []


def test_graensen_er_streng_og_hopper_aldrig_baglaens(make):
    bus = Bus(head=1_500)
    job = make(bus)
    job.store.add_observation(O("heartbeat.sample", "sample:heartbeat:old", seq=500))
    job.tick()
    assert bus.asked[0] == 500  # præcis 1.000 bagud: ikke OVER grænsen
    bus2 = Bus(head=1_501)
    job2 = make(bus2, store=ContinuityStore(job.store.path.with_name("andet.db"), clock=_clock))
    job2.store.add_observation(O("heartbeat.sample", "sample:heartbeat:old", seq=500))
    job2.tick()
    assert bus2.asked[0] == 1_401  # 1.001 bagud: hop til hoved minus vindue (1.501 - 100)


def test_et_vindue_stoerre_end_afstanden_flytter_aldrig_positionen_tilbage(make, monkeypatch):
    monkeypatch.setattr(rt, "BACKLOG_WINDOW_EVENTS", 5_000_000)
    bus = Bus(head=1_000_000)
    job = make(bus)
    job.store.add_observation(O("heartbeat.sample", "sample:heartbeat:old", seq=500))
    job.tick()
    assert bus.asked[0] == 500


def test_en_genstart_efter_springet_hopper_ikke_igen_og_gentager_ikke_hullet(make, tmp_path):
    bus = Bus(head=1_000_000, events=[{"id": 1_000_000 - 1, "kind": "heartbeat.degraded", "payload": {"subject": "hb"},
                                       "created_at": "2026-12-30T08:59:59+00:00"}])
    first = make(bus)
    first.store.add_observation(O("heartbeat.sample", "sample:heartbeat:old", seq=500))
    first.tick()
    n = len([1 for _, o in first.store.observations() if o.kind == "source.coverage_lost"])
    bus2 = Bus(head=1_000_050)
    second = make(bus2, store=first.store)  # ny proces over samme lager
    second.tick()
    assert bus2.asked[0] == 999_999  # fortsætter fra den indtagne position (nu tæt på hovedet)
    assert len([1 for _, o in second.store.observations() if o.kind == "source.coverage_lost"]) == n


def test_en_buss_uden_recent_opfoerer_sig_som_foer(make):
    class OldBus:
        def __init__(self):
            self.asked = []

        def recent_since_id(self, after_id, *, limit=100):
            self.asked.append(after_id)
            return []

    bus = OldBus()
    job = make(bus)
    job.store.add_observation(O("heartbeat.sample", "sample:heartbeat:old", seq=500))
    assert job.tick()["status"] == "ok"
    assert bus.asked[0] == 500


def test_en_buss_hvis_recent_fejler_bliver_et_normalt_tick_uden_spring(make):
    class BrokenHead(Bus):
        def recent(self, limit=50):
            raise OSError("db laast")

    bus = BrokenHead(head=1_000_000)
    job = make(bus)
    job.store.add_observation(O("heartbeat.sample", "sample:heartbeat:old", seq=500))
    assert job.tick()["status"] == "ok"
    assert bus.asked[0] == 500


def test_midt_i_driften_med_en_kendt_markoer_hoppes_der_aldrig(make):
    bus = Bus(head=1_000_000)
    job = make(bus)
    job.store.add_observation(O("heartbeat.sample", "sample:heartbeat:old", seq=999_000))
    job.tick()  # 1.000 bagud er ikke over graensen: læser normalt
    bus.head = 5_000_000  # en oversvømmelse mens jobbet kører
    job.tick()
    assert 5_000_000 - 100 not in bus.asked  # kun opstarten hopper; en kendt markør fortsætter i skridt


def test_to_adskilte_spring_giver_to_huller_og_det_andet_taelles_ikke_som_en_dublet_af_det_foerste(make):
    bus = Bus(head=1_000_000)
    job = make(bus)
    job.store.add_observation(O("heartbeat.sample", "sample:heartbeat:old", seq=500))
    job.tick()
    bus.head = 9_000_000
    job._cursor = None
    job.tick()
    keys = sorted({o.dedupe_key for _, o in job.store.observations() if o.kind == "source.coverage_lost"})
    # intet blev indtaget i vinduet, så positionen står stadig på 500; målet er forskelligt, og dermed nøglen
    assert keys == ["backlog_skipped:500:8999900", "backlog_skipped:500:999900"]
    assert len([1 for _, o in job.store.observations() if o.kind == "source.coverage_lost"]) == 4  # to kilder x to spring


def test_efter_en_gendannelse_hoppes_der_ogsaa_naar_lageret_er_langt_bag(make):
    bus = Bus(head=1_000_000)
    job = make(bus)
    job.store.add_observation(O("heartbeat.sample", "sample:heartbeat:old", seq=999_950))
    job.tick()  # tæt paa hovedet: ingen spring
    assert bus.asked[0] == 999_950
    bus.head = 9_000_000
    job._cursor = None  # det en erkendt gendannelse gør (se _detect_restore)
    job.tick()
    assert bus.asked[-1] == 8_999_900
