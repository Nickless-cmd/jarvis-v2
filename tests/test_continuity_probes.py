"""Continuity-v1 inkrement 5: periodiske målinger for heartbeat og bridge.

En måling er POSITIV evidens for at kilden blev observeret: heartbeat måles på rigtige tick-events fra bussen,
bridge på et friskt tilstedeværelses-snapshot. Findes evidensen ikke, kommer der INGEN måling — og hullet opstår
som ``no_samples``. En måling opfindes aldrig for at holde en kilde grøn.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from core.services import continuity_runtime as rt
from core.services.continuity_ingest import bus_event_to_raw, default_registry
from core.services.continuity_probes import (
    ALIVE_MAX_AGE_S, BRIDGE_TTL_S, HEARTBEAT_DEFAULT_MINUTES, HEARTBEAT_TOLERANCE_S, BridgePresenceProbe, heartbeat_expected_interval_s,
)
from core.services.continuity_records import Audience
from core.services.continuity_store import ContinuityStore
from core.services.continuity_views import authorized_view_current

T0 = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
LOCAL = Audience(owner_id="u1", workspace="w", mode="chat", destination="local")


class Clock:
    def __init__(self):
        self.now = T0

    def __call__(self):
        return self.now


def _tick(i, at, kind="heartbeat.tick_completed"):
    return {"id": i, "kind": kind, "payload": {}, "created_at": at.isoformat()}


class Bus:
    def __init__(self):
        self.events: list[dict] = []

    def recent_since_id(self, after_id, *, limit=100):
        return [e for e in self.events if e["id"] > after_id][:limit]


# ── heartbeat: rigtige tick-events bliver til målinger ──────────────────────

def test_et_afsluttet_heartbeat_tick_bliver_en_maaling_paa_eventets_egen_tid():
    raw = bus_event_to_raw(_tick(7, T0 + timedelta(seconds=13)))
    assert raw == {
        "source": "heartbeat", "source_generation": 1, "seq": 7, "dedupe_key": "sample:heartbeat:2026-12-29T12:00",
        "subject": "heartbeat", "kind": "heartbeat.sample", "occurred_at": "2026-12-29T12:00:13Z", "fields": {},
    }


@pytest.mark.parametrize("kind", ["heartbeat.tick_started", "heartbeat.cadence_tick", "heartbeat.tick_blocked"])
def test_et_startet_blokeret_eller_cadence_tick_er_ingen_maaling(kind):
    """Et startet tick er ikke et afsluttet (ChatGPT), og cadence_tick er en ANDEN løkke (60 s) end heartbeat."""
    assert bus_event_to_raw(_tick(7, T0, kind)) is None


def test_maalinger_i_samme_minut_deler_noegle_saa_en_travl_bus_ikke_bliver_en_strom():
    a = bus_event_to_raw(_tick(1, T0 + timedelta(seconds=5)))
    b = bus_event_to_raw(_tick(2, T0 + timedelta(seconds=50)))
    c = bus_event_to_raw(_tick(3, T0 + timedelta(seconds=65)))
    assert a["dedupe_key"] == b["dedupe_key"] != c["dedupe_key"]


def test_tilstandsskift_er_uaendrede_og_en_maaling_aabner_aldrig_en_episode():
    degraded = bus_event_to_raw({"id": 1, "kind": "heartbeat.degraded", "payload": {"subject": "heartbeat"},
                                 "created_at": T0.isoformat()})
    assert degraded["kind"] == "heartbeat.degraded" and degraded["dedupe_key"] == "bus:1"
    from core.services.continuity_projector import _episode_role
    assert _episode_role("heartbeat.sample") is None


def test_bridge_har_et_fast_interval_men_heartbeats_komme_fra_planen():
    """Heartbeats frist er schedulerens EGEN plan (læst hvert tick), ikke et tal i registret."""
    assert default_registry().expected_intervals() == {"bridge": 300}


# ── bridge: kun klientens eget livstegn er evidens ──────────────────────────

def _snap(alive, bridges=1, process="api", generation=1, published=None, uid="owner-secret"):
    """Et tilstedeværelses-snapshot i den nye form: livstegn og generation PR. forbindelse (jarvisx_bridge)."""
    clients = {f"c{i}": {"client": "desk", "alive_at": alive, "generation": generation + i} for i in range(bridges)}
    return {"process": process, "ts": alive if published is None else published,
            "bridges": {uid: {"client": "desk", "clients": clients}} if bridges else {}}


def test_en_forbindelse_med_friskt_livstegn_giver_en_maaling_paa_livstegnets_egen_tid():
    probe = BridgePresenceProbe(lambda: [_snap(T0.timestamp() - 30, bridges=2),
                                         _snap(T0.timestamp() - 10, 1, "runtime", generation=7)], clock=Clock())
    out = probe.sample()
    # Observationens tid er det NYESTE livstegn (11:59:50), ikke det øjeblik vi læste det (12:00:00).
    assert out["occurred_at"] == "2026-12-29T11:59:50Z" and out["kind"] == "bridge.sample" and out["source"] == "bridge"
    assert out["fields"] == {"snapshots": "2", "alive_clients": "3"}
    assert "owner-secret" not in repr(out)   # ejer-id er aldrig en del af målingen


def test_genlaesning_af_samme_livstegn_giver_samme_tid_og_noegle_ogsaa_naar_uret_er_gaaet():
    """ChatGPTs fund: en genlæsning må ikke flytte last_good. Nøglen identificerer selve livstegnet."""
    clock = Clock()
    snapshot = [_snap(T0.timestamp() - 20)]
    probe = BridgePresenceProbe(lambda: snapshot, clock=clock)
    first = probe.sample()
    clock.now = T0 + timedelta(seconds=60)
    assert probe.sample() == first and first["occurred_at"] == "2026-12-29T11:59:40Z"


def test_et_nyt_livstegn_er_en_ny_maaling_og_en_ny_generation_ogsaa_med_samme_sekund():
    clock = Clock()
    snapshot = [_snap(T0.timestamp() - 20)]
    probe = BridgePresenceProbe(lambda: snapshot, clock=clock)
    first = probe.sample()
    snapshot[:] = [_snap(T0.timestamp() - 5)]
    newer = probe.sample()
    snapshot[:] = [_snap(T0.timestamp() - 20, generation=2)]   # samme livstegn-sekund, men en genforbundet klient
    regenerated = probe.sample()
    assert len({first["dedupe_key"], newer["dedupe_key"], regenerated["dedupe_key"]}) == 3
    assert newer["occurred_at"] == "2026-12-29T11:59:55Z"


def test_noeglen_afhaenger_ikke_af_i_hvilken_raekkefoelge_snapshottene_blev_laest():
    a, b = _snap(T0.timestamp() - 30), _snap(T0.timestamp() - 10, 1, "runtime")
    forward = BridgePresenceProbe(lambda: [a, b], clock=Clock()).sample()
    backward = BridgePresenceProbe(lambda: [b, a], clock=Clock()).sample()
    assert forward["dedupe_key"] == backward["dedupe_key"]


def test_to_ejere_med_samme_klientnavn_og_generation_deler_aldrig_noegle():
    a = _snap(T0.timestamp() - 5, uid="owner-A")
    b = _snap(T0.timestamp() - 5, uid="owner-B")
    ka = BridgePresenceProbe(lambda: [a], clock=Clock()).sample()["dedupe_key"]
    kb = BridgePresenceProbe(lambda: [b], clock=Clock()).sample()["dedupe_key"]
    assert ka != kb and "owner-A" not in ka and "owner-B" not in kb


TTL_STALE = T0.timestamp() - BRIDGE_TTL_S - 1


@pytest.mark.parametrize("snapshots", [
    [],                                                       # intet snapshot: læsefejl og «ingen» ligner hinanden
    [None, "ikke et dict"],                                   # ulæselige
    [_snap(T0.timestamp() - 5, bridges=0)],                   # en TOM registrering beviser ingen levende forbindelse
    [{"process": "api", "ts": T0.timestamp() - 5, "bridges": {"u": {"client": "desk"}}}],   # gammel form uden clients
    [{"process": "api", "ts": T0.timestamp() - 5, "bridges": {"u": {"clients": {"c": {"client": "d"}}}}}],  # uden alive_at
    [_snap(T0.timestamp() - 5, published=TTL_STALE)],         # selve snapshottet er forældet
    [_snap(T0.timestamp() - 5, published=T0.timestamp() + 60)],  # snapshottets tid ligger i fremtiden
    [_snap(T0.timestamp() - 5, published=True)],              # en bool er ikke et tidsstempel
    [_snap(T0.timestamp() - ALIVE_MAX_AGE_S - 1)],            # snapshot genudgivet FRISKT, men klienten har ikke svaret længe
    [_snap(T0.timestamp() + 60)],                             # livstegn fra fremtiden: urforskydning
    [_snap(True)],                                            # bool er ikke et livstegn
    [_snap("nu")],                                            # tekst er det heller ikke
])
def test_uden_klientens_eget_friske_livstegn_er_der_ingen_maaling(snapshots):
    assert BridgePresenceProbe(lambda: snapshots, clock=Clock()).sample() is None


def test_kun_de_levende_forbindelser_tælles_naar_en_anden_er_gaaet_stille():
    live = _snap(T0.timestamp() - 10, bridges=1)
    zombie = {"process": "runtime", "ts": T0.timestamp() - 5, "bridges": {"u2": {"clients": {
        "gammel": {"alive_at": T0.timestamp() - ALIVE_MAX_AGE_S - 5, "generation": 3}}}}}
    out = BridgePresenceProbe(lambda: [live, zombie], clock=Clock()).sample()
    assert out["fields"] == {"snapshots": "1", "alive_clients": "1"} and out["occurred_at"] == "2026-12-29T11:59:50Z"


def test_en_laesefejl_i_proben_bliver_ingen_maaling_og_ikke_en_nedbrud():
    def boom():
        raise OSError("cache nede")

    assert BridgePresenceProbe(boom, clock=Clock()).sample() is None


# ── jobbet: målinger ind i dækningen, huller når de udebliver ───────────────

@pytest.fixture
def job(tmp_path, monkeypatch):
    state: dict = {}
    monkeypatch.setattr("core.runtime.db_core.get_runtime_state_value", lambda key, default=None: state.get(key, default))
    monkeypatch.setattr("core.runtime.db_core.set_runtime_state_value", lambda key, value: state.__setitem__(key, value))
    clock = Clock()
    bus = Bus()
    snaps: list = []
    plan: dict = {"enabled": True, "kill_switch": "enabled", "interval_minutes": 15}
    runtime = rt.ContinuityRuntime(ContinuityStore(tmp_path / "c.db", clock=clock), bus, clock=clock,
                                   probes=[BridgePresenceProbe(lambda: list(snaps), clock=clock)], probe_every_s=60,
                                   heartbeat_plan=lambda: plan, refresh_every=1)
    runtime.plan = plan  # testen ændrer planen undervejs
    return runtime, clock, bus, snaps


def _view(job):
    return authorized_view_current(job.store, "shared", LOCAL)


def _hb_gaps(job):
    """Heartbeats huller. Bridge har sin egen frist og — uden en forbindelse — sit eget baseline-hul (se test_continuity_coverage_scope_and_baseline)."""
    return [g for g in _view(job)["unknown_intervals"] if g["source"] == "heartbeat"]


def test_heartbeat_ticks_giver_last_good_og_stilhed_giver_et_ikke_opfundet_hul(job):
    runtime, clock, bus, _ = job
    bus.events.append(_tick(1, T0))
    runtime.tick()
    assert _view(runtime)["last_good"]["heartbeat"]["at"] == "2026-12-29T12:00:00Z"
    assert _hb_gaps(runtime) == []
    deadline = 2 * (15 * 60 + HEARTBEAT_TOLERANCE_S)   # to udeblevne forventede ticks: planens interval + tolerance
    clock.now = T0 + timedelta(seconds=deadline)
    runtime.tick()
    assert _hb_gaps(runtime) == []   # præcis på fristen er der endnu ikke et hul
    clock.now = T0 + timedelta(seconds=deadline + 1)
    runtime.tick()
    gaps = _hb_gaps(runtime)
    assert [(g["source"], g["state"], g["reason"], g["end"]) for g in gaps] == [("heartbeat", "unknown", "no_samples", None)]


def test_proben_koerer_hvert_interval_ikke_hvert_tick(job):
    runtime, clock, _, snaps = job
    snaps.append(_snap(T0.timestamp() - 1))
    runtime.tick()
    assert runtime.tick()["added"] == 0                     # samme øjeblik: ikke forfalden
    clock.now = T0 + timedelta(seconds=61)
    snaps[:] = [_snap(clock.now.timestamp() - 1)]
    assert runtime.tick()["added"] == 1                     # nu forfalden: en ny måling


def test_proben_kaldes_kun_naar_intervallet_er_gaaet_og_ikke_hvert_tick(job):
    """Tæller KALD, ikke observationer: dedupe-nøglen kan skjule et ekstra kald, så throttlen skal måles direkte."""
    runtime, clock, _, _ = job
    calls: list[int] = []

    class Counting:
        def sample(self):
            calls.append(1)
            return None

    runtime.probes = [Counting()]
    runtime.tick()
    runtime.tick()
    clock.now = T0 + timedelta(seconds=59)
    runtime.tick()
    assert len(calls) == 1
    clock.now = T0 + timedelta(seconds=60)
    runtime.tick()
    assert len(calls) == 2


def test_en_bridge_maaling_giver_last_good_og_ingen_episode(job):
    runtime, _, _, snaps = job
    snaps.append(_snap(T0.timestamp() - 1, bridges=2))
    runtime.tick()
    view = _view(runtime)
    assert view["last_good"]["bridge"]["at"] == "2026-12-29T11:59:59Z" and view["episodes"] == []


def test_genlaesning_af_samme_snapshot_flytter_ikke_last_good_og_giver_kun_en_observation(job):
    """Gennem hele jobbet: samme snapshot læst i flere probe-intervaller må ikke se ud som ny levende evidens."""
    runtime, clock, _, snaps = job
    snaps.append(_snap(T0.timestamp() - 1))
    runtime.tick()
    for seconds in (61, 122, 183):
        clock.now = T0 + timedelta(seconds=seconds)
        runtime.tick()
    assert _view(runtime)["last_good"]["bridge"]["at"] == "2026-12-29T11:59:59Z"
    assert len([1 for _, o in runtime.store.observations() if o.kind == "bridge.sample"]) == 1


def test_uden_snapshot_er_bridge_ikke_daekket_og_siges_ikke_at_vaere_det(job):
    runtime, _, _, _ = job
    runtime.tick()
    assert "bridge" not in _view(runtime)["last_good"]


def test_en_slukket_kilde_faar_ingen_maaling_selv_om_proben_har_evidens(job):
    runtime, _, _, snaps = job
    snaps.append(_snap(T0.timestamp() - 1))
    assert runtime.ingestor.disable_source("bridge", by="owner").status == "set"
    runtime.tick()
    assert [o.kind for _, o in runtime.store.observations() if o.kind == "bridge.sample"] == []


def test_en_probe_der_kaster_vaelter_ikke_tikket(job):
    runtime, _, bus, _ = job

    class Bad:
        def sample(self):
            raise RuntimeError("probe-bug")

    runtime.probes = [Bad()]
    bus.events.append(_tick(1, T0))
    out = runtime.tick()
    assert out["status"] == "ok" and out["added"] == 3       # heartbeat-målingen + de to tilmeldinger kom med alligevel


# ── heartbeat-fristen udledes af schedulerens egen plan ─────────────────────

@pytest.mark.parametrize("plan, expected", [
    ({"enabled": True, "kill_switch": "enabled", "interval_minutes": 15}, 15 * 60 + HEARTBEAT_TOLERANCE_S),
    ({"enabled": True, "kill_switch": "enabled", "interval_minutes": 180}, 180 * 60 + HEARTBEAT_TOLERANCE_S),
    ({"enabled": False, "kill_switch": "enabled", "interval_minutes": 15}, None),   # planlagt pause: ingen forventning
    ({"enabled": True, "kill_switch": "disabled", "interval_minutes": 15}, None),   # kill switch: ingen forventning
    (None, HEARTBEAT_DEFAULT_MINUTES * 60 + HEARTBEAT_TOLERANCE_S),                  # planen kan ikke læses: schedulerens egen standard
    ({"enabled": True, "kill_switch": "enabled", "interval_minutes": 0}, HEARTBEAT_DEFAULT_MINUTES * 60 + HEARTBEAT_TOLERANCE_S),
    ({"enabled": True, "kill_switch": "enabled", "interval_minutes": "x"}, HEARTBEAT_DEFAULT_MINUTES * 60 + HEARTBEAT_TOLERANCE_S),
    ({"enabled": True, "kill_switch": "enabled", "interval_minutes": True}, HEARTBEAT_DEFAULT_MINUTES * 60 + HEARTBEAT_TOLERANCE_S),
])
def test_heartbeat_fristen_afledes_af_planen(plan, expected):
    assert heartbeat_expected_interval_s(plan) == expected


def test_en_planlagt_pause_giver_ikke_et_falsk_hul(job):
    runtime, clock, bus, _ = job
    bus.events.append(_tick(1, T0))
    runtime.tick()
    runtime.plan.update(enabled=False)
    clock.now = T0 + timedelta(hours=6)
    runtime.tick()
    assert _hb_gaps(runtime) == []  # heartbeat er slukket med vilje: ingen forventning, ingen hul


def test_en_aendring_af_intervallet_slaar_igennem_ved_naeste_tick(job):
    runtime, clock, bus, _ = job
    bus.events.append(_tick(1, T0))
    runtime.tick()
    runtime.plan.update(interval_minutes=5)            # konfigurationen strammes
    clock.now = T0 + timedelta(seconds=2 * (5 * 60 + HEARTBEAT_TOLERANCE_S) + 1)
    runtime.tick()
    assert [g["source"] for g in _hb_gaps(runtime)] == ["heartbeat"]


def test_en_plan_der_ikke_kan_laeses_bruger_standarden_og_vaelter_ikke_tikket(job):
    runtime, clock, bus, _ = job
    runtime.heartbeat_plan = lambda: (_ for _ in ()).throw(RuntimeError("state nede"))
    bus.events.append(_tick(1, T0))
    assert runtime.tick()["status"] == "ok"
    assert runtime.projector.expected_intervals["heartbeat"] == HEARTBEAT_DEFAULT_MINUTES * 60 + HEARTBEAT_TOLERANCE_S


def test_standardintervallet_er_schedulerens_eget_og_ikke_et_tal_testen_selv_har_opfundet():
    """Konstanten må ikke kunne drive væk: den måles mod assess_liveness' egen standard (stall = 2 x interval)."""
    from core.services.heartbeat_scheduler import assess_liveness

    verdict = assess_liveness(scheduler_active=True, scheduler_health="active", next_tick_at="", thread_running=None,
                              iterations_count=None, now=T0)
    assert HEARTBEAT_DEFAULT_MINUTES == verdict["stall_threshold_minutes"] / 2 == 15


def test_en_planaendring_genberegner_med_det_samme_og_venter_ikke_paa_den_periodiske_tur(job):
    runtime, clock, bus, _ = job
    runtime._refresh_every = 1000                      # den periodiske genberegning er sat ud af spil
    bus.events.append(_tick(1, T0))
    runtime.tick()                                     # første revision (ingen findes endnu)
    runtime.plan.update(interval_minutes=5)
    clock.now = T0 + timedelta(seconds=2 * (5 * 60 + HEARTBEAT_TOLERANCE_S) + 1)
    assert runtime.tick()["refreshed"] is True         # kun planændringen kan have udløst det
    assert [g["source"] for g in _hb_gaps(runtime)] == ["heartbeat"]


# ── grænser og nøgler der ikke må kunne drive ───────────────────────────────

def test_graensen_for_et_livstegn_er_bundet_til_forbindelsens_egen_taktik_og_ikke_et_tal_testen_opfandt():
    """Serveren pinger hvert 25. s og lukker en tavs forbindelse efter 70 s. Livstegnets levetid må ligge mellem to
    ping-runder og to gange lukketiden, ellers vurderes en levende forbindelse død eller en død levende."""
    from apps.api.jarvis_api.routes.jarvisx_bridge import _KEEPALIVE_S, _RECEIVE_TIMEOUT_S

    assert ALIVE_MAX_AGE_S == 90
    assert 2 * _KEEPALIVE_S <= ALIVE_MAX_AGE_S <= 2 * _RECEIVE_TIMEOUT_S


def test_graensen_ligger_praecist_ved_90_sekunder():
    ok = BridgePresenceProbe(lambda: [_snap(T0.timestamp() - 89)], clock=Clock()).sample()
    gone = BridgePresenceProbe(lambda: [_snap(T0.timestamp() - 91)], clock=Clock()).sample()
    assert ok is not None and gone is None


def test_maalingens_tid_er_klientens_livstegn_og_ikke_snapshottets_udgivelsestid():
    """Registret genudgiver hvert 25. s, men et genudgivet snapshot må ikke fremstille et gammelt livstegn som nyt."""
    out = BridgePresenceProbe(lambda: [_snap(T0.timestamp() - 60, published=T0.timestamp() - 1)], clock=Clock()).sample()
    assert out["occurred_at"] == "2026-12-29T11:59:00Z"


def test_samme_livstegn_fra_to_processer_er_to_maalinger():
    api = _snap(T0.timestamp() - 5, process="api")
    runtime = _snap(T0.timestamp() - 5, process="runtime")
    ka = BridgePresenceProbe(lambda: [api], clock=Clock()).sample()["dedupe_key"]
    kr = BridgePresenceProbe(lambda: [runtime], clock=Clock()).sample()["dedupe_key"]
    assert ka != kr


def test_bus_eventet_baerer_generationerne_med_ind_i_observationen():
    base = {"id": 9, "created_at": T0.isoformat()}
    offline = bus_event_to_raw({**base, "kind": "channel.bridge_offline",
                                "payload": {"subject": "bridge-x", "generation": 3, "reason": "disconnected", "hemmeligt": "x"}})
    recovered = bus_event_to_raw({**base, "kind": "channel.bridge_recovered",
                                  "payload": {"subject": "bridge-x", "generation": 5, "previous_generation": 3}})
    assert offline["fields"] == {"generation": 3, "reason": "disconnected"}          # ukendte felter følger ikke med
    assert recovered["fields"] == {"generation": 5, "previous_generation": 3}
    assert offline["subject"] == recovered["subject"] == "bridge-x" and offline["kind"] == "bridge.offline"
