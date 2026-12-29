"""Continuity-v1: desk-broens livstegn og verificerede tilstandsskift (ChatGPT, grønt lys fra Bjørn i chatten).

Livstegn: klientens EGET pong/ping (ikke at serveren kunne SENDE) er evidens for at forbindelsen lever. Det bæres pr.
forbindelse med en generation, så en genlæst eller tom registrering aldrig kan bevise en levende bro.

Tilstandsskift: channel.bridge_offline/_recovered udsendes kun når registret SELV har set forbindelsen forsvinde/vende
tilbage, pr. forbindelse og generation. Cacheudløb og læsefejl er ikke en forbindelse og giver aldrig offline.
"""
from __future__ import annotations

import pytest

from core.runtime import state_store
from core.services import bridge_presence, bridge_state_events
from core.services import jarvisx_bridge as jb
from core.services.jarvisx_bridge import BridgeConnection, BridgeRegistry


@pytest.fixture(autouse=True)
def isolated_identity(tmp_path, monkeypatch):
    """Registret henter en stabil identitet fra state; en test må aldrig røre den rigtige."""
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path)
    monkeypatch.setattr(bridge_state_events, "_IDENTITY", None)


SPAN = bridge_state_events.GENERATION_SPAN


def _kinds(events):
    return [k for k, _ in events]


def _of(events, kind):
    return [p for k, p in events if k == kind]


class Clock:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def world(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(jb, "_now", clock)
    published: list[dict] = []
    monkeypatch.setattr(bridge_presence, "publish", lambda bridges: published.append(bridges))
    events: list[tuple[str, dict]] = []
    # Registret lægger hændelser i køen via _submit; her opsamles de synkront. Køen selv testes nederst.
    monkeypatch.setattr(bridge_state_events, "_submit", lambda kind, payload: events.append((kind, payload)))
    return BridgeRegistry(), clock, published, events


def _conn(user="owner-1", client="jarvisx-electron", client_id="desk-A"):
    return BridgeConnection(user_id=user, client=client, client_id=client_id, platform="linux", ws=object())


# ── livstegn ────────────────────────────────────────────────────────────────

def test_registreringen_er_selv_et_livstegn_og_baerer_generationen(world):
    reg, clock, published, _ = world
    conn = _conn()
    reg.register(conn)
    client = published[-1]["owner-1"]["clients"]["desk-A"]
    assert client["alive_at"] == clock.t and client["generation"] == conn.generation
    assert conn.reg_seq == 1 and conn.generation % SPAN == 1 and conn.generation > SPAN


def test_et_pong_flytter_alive_at_og_noget_andet_gor_ikke(world):
    reg, clock, published, _ = world
    conn = _conn()
    reg.register(conn)
    clock.t += 40
    reg._publish_presence()   # serveren genudgiver (efter at have SENDT en ping): ingen nyt livstegn
    assert published[-1]["owner-1"]["clients"]["desk-A"]["alive_at"] == clock.t - 40
    conn.note_alive()         # klientens svar
    reg._publish_presence()
    assert published[-1]["owner-1"]["clients"]["desk-A"]["alive_at"] == clock.t


def test_livstegn_er_pr_forbindelse_og_en_anden_enhed_kan_ikke_laane_det(world):
    reg, clock, published, _ = world
    desk, phone = _conn(client_id="desk-A"), _conn(client="jarvisx-mobile", client_id="phone-B")
    reg.register(desk)
    clock.t += 30
    reg.register(phone)
    clock.t += 30
    desk.note_alive()
    reg._publish_presence()
    clients = published[-1]["owner-1"]["clients"]
    assert clients["desk-A"]["alive_at"] == clock.t and clients["phone-B"]["alive_at"] == clock.t - 30
    assert clients["desk-A"]["generation"] != clients["phone-B"]["generation"]


def test_en_genforbundet_klient_faar_ny_generation_og_nyt_livstegn(world):
    reg, clock, published, _ = world
    first = _conn()
    reg.register(first)
    clock.t += 100
    second = _conn()
    reg.register(second)
    client = published[-1]["owner-1"]["clients"]["desk-A"]
    assert client["generation"] == second.generation > first.generation and second.generation % SPAN == 2
    assert client["alive_at"] == clock.t


# ── tilstandsskift ──────────────────────────────────────────────────────────

def test_foerste_forbindelse_er_set_forbundet_og_aldrig_en_opdigtet_recovered(world):
    reg, _, _, events = world
    conn = _conn()
    reg.register(conn)
    assert events == [("channel.bridge_online", {"subject": bridge_state_events.subject_for("owner-1", "desk-A"),
                                                  "generation": conn.generation})]
    events.clear()
    reg.unregister(conn)
    assert _kinds(events) == ["channel.bridge_offline"]
    payload = events[0][1]
    assert payload["generation"] == conn.generation and payload["reason"] == "disconnected"
    assert set(payload) == {"subject", "generation", "reason"}


def test_genforbindelse_efter_offline_giver_recovered_bundet_til_den_gamle_generation(world):
    reg, _, _, events = world
    first = _conn()
    reg.register(first)
    reg.unregister(first)
    second = _conn()
    reg.register(second)
    assert _kinds(events) == ["channel.bridge_online", "channel.bridge_offline", "channel.bridge_recovered"]
    online, offline, recovered = events[0][1], events[1][1], events[2][1]
    assert recovered["generation"] == second.generation and recovered["previous_generation"] == first.generation
    assert online["subject"] == offline["subject"] == recovered["subject"]   # samme forbindelse: samme episode


def test_en_erstattet_forbindelse_er_hverken_offline_eller_recovered(world):
    reg, _, _, events = world
    old, new = _conn(), _conn()
    reg.register(old)
    events.clear()
    reg.register(new)      # samme klient genforbinder mens den gamle endnu er registreret
    reg.unregister(old)    # den gamle sockets oprydning kommer FORSINKET fra en ældre generation
    assert events == [] and reg.klienter_for("owner-1")["desk-A"] is new


def test_clear_glemmer_ogsaa_hvad_der_var_offline(world):
    """Fundet i den samlede kørsel: registret er en proces-singleton. Uden dette lækker en tidligere afregistrering over i
    næste registrering som en falsk «recovered»."""
    reg, _, _, events = world
    old = _conn()
    reg.register(old)
    reg.unregister(old)
    reg.clear()
    events.clear()
    reg.register(_conn())
    assert _kinds(events) == ["channel.bridge_online"]   # historikken er glemt: «set forbundet», aldrig «recovered»


def test_dobbelt_unregister_giver_kun_et_offline(world):
    reg, _, _, events = world
    conn = _conn()
    reg.register(conn)
    reg.unregister(conn)
    reg.unregister(conn)
    assert _kinds(events) == ["channel.bridge_online", "channel.bridge_offline"]


def test_en_fjernet_zombie_giver_offline_med_aarsagen(world):
    reg, _, _, events = world
    conn = _conn()
    reg.register(conn)
    reg._evict_if_current("owner-1", conn, reason="send_failed")
    assert _of(events, "channel.bridge_offline")[0]["reason"] == "evicted:send_failed"


def test_to_adskilte_forbindelser_har_hver_deres_subject_og_episode(world):
    reg, _, _, events = world
    desk, phone = _conn(client_id="desk-A"), _conn(client="jarvisx-mobile", client_id="phone-B")
    reg.register(desk)
    reg.register(phone)
    reg.unregister(desk)
    reg.unregister(phone)
    subjects = [p["subject"] for p in _of(events, "channel.bridge_offline")]
    assert len(subjects) == 2 and subjects[0] != subjects[1]


def test_to_ejere_med_samme_klientnavn_deler_aldrig_subject(world):
    reg, _, _, events = world
    a, b = _conn(user="owner-1"), _conn(user="owner-2")
    reg.register(a)
    reg.register(b)
    reg.unregister(a)
    reg.unregister(b)
    off = _of(events, "channel.bridge_offline")
    assert off[0]["subject"] != off[1]["subject"]


def test_subject_afsloerer_hverken_ejer_eller_klient_id(world):
    reg, _, _, events = world
    conn = _conn(user="bjorn-privat-id", client_id="enhed-hemmelig-42")
    reg.register(conn)
    reg.unregister(conn)
    dumped = repr(events)
    assert "bjorn-privat-id" not in dumped and "enhed-hemmelig-42" not in dumped
    assert events[0][1]["subject"].startswith("bridge-")


def test_recovered_udsendes_kun_een_gang_og_ikke_ved_hver_senere_erstatning(world):
    """Offline-mærket skal FJERNES når recovered er set; ellers bliver hver senere genforbindelse en falsk recovered."""
    reg, _, _, events = world
    a = _conn()
    reg.register(a)
    reg.unregister(a)
    b = _conn()
    reg.register(b)       # recovered (den eneste)
    c = _conn()
    reg.register(c)       # samme klient erstatter b: hverken offline eller recovered
    assert _kinds(events) == ["channel.bridge_online", "channel.bridge_offline", "channel.bridge_recovered"]


def test_en_publiceringsfejl_vaelter_ikke_registret(world, monkeypatch):
    reg, _, _, _ = world

    def boom(kind, payload):
        raise RuntimeError("bus nede")

    monkeypatch.setattr(bridge_state_events, "_submit", boom)
    conn = _conn()
    reg.register(conn)
    reg.unregister(conn)   # offline-stien: må ikke kaste
    again = _conn()
    reg.register(again)    # recovered-stien: må heller ikke kaste, og registreringen lykkes
    assert reg.klienter_for("owner-1")["desk-A"] is again


def test_emit_laegger_eventet_paa_den_rigtige_bus_og_sluger_en_busfejl(monkeypatch):
    seen: list = []

    class FakeBus:
        def publish(self, kind, payload=None, **kw):
            seen.append((kind, payload))

    monkeypatch.setattr("core.eventbus.bus.event_bus", FakeBus())
    bridge_state_events._emit("channel.bridge_offline", {"subject": "bridge-x", "generation": 1, "reason": "disconnected"})
    assert seen == [("channel.bridge_offline", {"subject": "bridge-x", "generation": 1, "reason": "disconnected"})]
    def down(*a, **k):
        raise OSError("db låst")

    monkeypatch.setattr("core.eventbus.bus.event_bus", type("B", (), {"publish": down})())
    bridge_state_events._emit("channel.bridge_offline", {})  # kaster ikke, uanset hvilken fejl bussen giver
    monkeypatch.setattr("core.eventbus.bus.event_bus", type("B", (), {"publish": lambda *a, **k: 1 / 0})())
    bridge_state_events._emit("channel.bridge_offline", {})


# ── livstegn: hvad tæller, og at handleren faktisk bruger det ───────────────

@pytest.mark.parametrize("mtype, counts", [
    ("pong", True), ("ping", True),
    ("tool_result", False), ("tool_output_delta", False), ("invocation_status_report", False), ("hello", False),
    (None, False), ("", False),
])
def test_kun_pong_og_ping_er_klientens_livstegn(world, mtype, counts):
    _, clock, _, _ = world
    conn = _conn()
    conn.note_alive(clock.t)
    clock.t += 50
    assert conn.note_message(mtype) is counts
    assert conn.alive_at == (clock.t if counts else clock.t - 50)


@pytest.fixture
def ws_app(isolated_runtime, monkeypatch, world):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from apps.api.jarvis_api.routes.jarvisx_bridge import router
    from core.services.jarvisx_bridge import bridge_registry

    monkeypatch.setattr("core.runtime.jarvisx_auth.auth_required", lambda: False)
    bridge_registry.clear()
    app = FastAPI()
    app.include_router(router)
    yield TestClient(app)
    bridge_registry.clear()


def test_handleren_regner_klientens_ping_som_livstegn_og_genudgiver_presence(ws_app, world):
    from core.services.jarvisx_bridge import bridge_registry

    _, clock, published, events = world
    with ws_app.websocket_connect("/api/jarvisx-bridge/ws") as ws:
        ws.send_json({"type": "register", "user_id": "u1", "client_id": "desk-1", "client": "desk", "capabilities": []})
        assert ws.receive_json()["type"] == "registered"
        registered_at = clock.t
        clock.t += 50
        ws.send_json({"type": "ping"})
        assert ws.receive_json()["type"] == "pong"
        conn = bridge_registry.klienter_for("u1")["desk-1"]
        assert conn.alive_at == registered_at + 50
        assert published[-1]["u1"]["clients"]["desk-1"]["alive_at"] == registered_at + 50
    assert _kinds(events) == ["channel.bridge_online", "channel.bridge_offline"]   # forbundet, så socketen lukket


# ── kapløb og blokering (Codex' review af 1b3e1ac16: «Stop før merge») ──────────────────────────────────────────

import threading
import time


class GatedConn(BridgeConnection):
    """En forbindelse hvis FØRSTE cancel_all_pending står stille til testen slipper den: det er netop det vindue
    hvor en anden tråd kan registrere samme klient mens oprydningen af den gamle er i gang."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.entered = threading.Event()
        self.release = threading.Event()
        self._first = True

    def cancel_all_pending(self, *, reason="bridge_disconnected"):
        if self._first:
            self._first = False
            self.entered.set()
            assert self.release.wait(5), "testen slap aldrig den gamle forbindelse"
        super().cancel_all_pending(reason=reason)


def _race(reg, old, how):
    """Kør oprydningen af den gamle på en tråd, registrér en NY samme klient mens den står stille, slip den gamle."""
    done = threading.Event()

    def cleanup():
        how(reg, old)
        done.set()

    reg.register(old)
    thread = threading.Thread(target=cleanup)
    thread.start()
    assert old.entered.wait(5)        # den gamle er inde i oprydningen
    new = _conn()
    reg.register(new)                 # samme klient genforbinder MIDT i den gamles oprydning
    old.release.set()
    assert done.wait(5)
    thread.join(5)
    return new


def test_kapløb_unregister_af_gammel_fjerner_aldrig_den_nye_forbindelse(world):
    reg, _, _, events = world
    old = GatedConn(user_id="owner-1", client="jarvisx-electron", client_id="desk-A", platform="linux", ws=object())
    new = _race(reg, old, lambda r, c: r.unregister(c))
    assert reg.klienter_for("owner-1").get("desk-A") is new          # den nye overlever
    assert _kinds(events) == ["channel.bridge_online", "channel.bridge_offline", "channel.bridge_recovered"]
    assert events[1][1]["generation"] == old.generation and events[2][1]["generation"] == new.generation
    assert events[2][1]["previous_generation"] == old.generation


def test_kapløb_evict_af_gammel_fjerner_aldrig_den_nye_forbindelse(world):
    reg, _, _, events = world
    old = GatedConn(user_id="owner-1", client="jarvisx-electron", client_id="desk-A", platform="linux", ws=object())
    new = _race(reg, old, lambda r, c: r._evict_if_current("owner-1", c, reason="send_failed"))
    assert reg.klienter_for("owner-1").get("desk-A") is new
    assert _kinds(events) == ["channel.bridge_online", "channel.bridge_offline", "channel.bridge_recovered"]


def test_samtidige_registreringer_og_afregistreringer_efterlader_et_konsistent_register(world):
    """Mange tråde på samme klient: til sidst er der højst én forbindelse, og den er den med højeste generation."""
    reg, _, _, _ = world
    conns = [_conn() for _ in range(40)]
    barrier = threading.Barrier(len(conns))

    def run(c):
        barrier.wait()
        reg.register(c)
        reg.unregister(c)
        reg.register(c)

    threads = [threading.Thread(target=run, args=(c,)) for c in conns]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    current = reg.klienter_for("owner-1").get("desk-A")
    assert current is not None and current.generation == max(c.generation for c in conns)


def test_presence_snapshot_kan_tages_mens_andre_traade_aendrer_registret(world):
    reg, _, published, _ = world
    stop = threading.Event()
    errors: list[BaseException] = []

    def churn(i):
        n = 0
        while not stop.is_set():
            c = _conn(user=f"owner-{i}", client_id=f"c{n % 3}")
            reg.register(c)
            reg.unregister(c)
            n += 1

    def snapshot():
        try:
            for _ in range(300):
                reg._publish_presence()
        except BaseException as exc:  # noqa: BLE001 - testen skal se enhver fejl, ikke kun én type
            errors.append(exc)

    workers = [threading.Thread(target=churn, args=(i,)) for i in range(3)]
    for w in workers:
        w.start()
    snapper = threading.Thread(target=snapshot)
    snapper.start()
    snapper.join(20)
    stop.set()
    for w in workers:
        w.join(5)
    assert errors == []          # ingen «dictionary changed size during iteration»


# ── publicering må aldrig blokere registret ─────────────────────────────────

def test_en_langsom_bus_blokerer_hverken_register_eller_unregister(monkeypatch):
    gate = threading.Event()
    seen: list[tuple[str, dict]] = []

    def slow_emit(kind, payload):
        gate.wait(5)                       # en bus der hænger
        seen.append((kind, payload))

    monkeypatch.setattr(bridge_state_events, "_emit", slow_emit)
    monkeypatch.setattr(bridge_presence, "publish", lambda b: None)
    reg = BridgeRegistry()
    started = time.monotonic()
    for i in range(5):
        c = _conn(client_id=f"c{i}")
        reg.register(c)
        reg.unregister(c)
    assert time.monotonic() - started < 1.0        # intet af det ventede på bussen
    gate.set()
    assert bridge_state_events.flush(5)
    assert [k for k, _ in seen] == ["channel.bridge_online", "channel.bridge_offline"] * 5


def test_hændelserne_udsendes_i_den_raekkefoelge_registret_afgjorde(monkeypatch):
    seen: list[str] = []
    monkeypatch.setattr(bridge_state_events, "_emit", lambda kind, payload: seen.append(kind))
    monkeypatch.setattr(bridge_presence, "publish", lambda b: None)
    reg = BridgeRegistry()
    a = _conn()
    reg.register(a)
    reg.unregister(a)
    reg.register(_conn())
    assert bridge_state_events.flush(5)
    assert seen == ["channel.bridge_online", "channel.bridge_offline", "channel.bridge_recovered"]


def test_en_fuld_koe_taber_hændelser_men_kaster_og_blokerer_aldrig(monkeypatch):
    gate = threading.Event()
    monkeypatch.setattr(bridge_state_events, "_emit", lambda kind, payload: gate.wait(5))
    monkeypatch.setattr(bridge_state_events, "_QUEUE", __import__("queue").Queue(maxsize=2))
    monkeypatch.setattr(bridge_state_events, "_worker", None)
    started = time.monotonic()
    for i in range(10):
        bridge_state_events.publish_offline(user_key="u", client_key="c", generation=i, reason="x")
    assert time.monotonic() - started < 1.0          # tabte hændelser er ikke en ventetid
    gate.set()
    bridge_state_events.flush(5)


# ── låsen er der faktisk, og køen holder ────────────────────────────────────

def _blocked_while_lock_held(reg, action) -> bool:
    """Hold registrets lås udefra: handlingen må IKKE nå at fuldføre før låsen slippes, og SKAL fuldføre bagefter."""
    done = threading.Event()
    reg._lock.acquire()
    try:
        thread = threading.Thread(target=lambda: (action(), done.set()))
        thread.start()
        blocked = not done.wait(0.3)
    finally:
        reg._lock.release()
    finished = done.wait(5)
    thread.join(5)
    return blocked and finished


def test_register_venter_paa_registrets_laas(world):
    reg, _, _, _ = world
    reg._publish_presence = lambda: None   # presence tager selv låsen; her skal den KRITISKE SEKTION alene måles
    assert _blocked_while_lock_held(reg, lambda: reg.register(_conn()))


def test_unregister_og_evict_venter_paa_registrets_laas(world):
    reg, _, _, _ = world
    a, b = _conn(client_id="a"), _conn(client_id="b")
    reg.register(a)
    reg.register(b)
    reg._publish_presence = lambda: None   # som ovenfor: kun den kritiske sektion måles
    assert _blocked_while_lock_held(reg, lambda: reg.unregister(a))
    assert _blocked_while_lock_held(reg, lambda: reg._evict_if_current("owner-1", b, reason="x"))


def test_presence_og_diagnose_og_clear_venter_paa_registrets_laas(world):
    reg, _, _, _ = world
    reg.register(_conn())
    assert _blocked_while_lock_held(reg, lambda: reg._snapshot())
    assert _blocked_while_lock_held(reg, lambda: reg.list_user_ids())
    assert _blocked_while_lock_held(reg, lambda: reg.clear())


class RecordingConn(BridgeConnection):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.cancelled: list[str] = []

    def cancel_all_pending(self, *, reason="bridge_disconnected"):
        self.cancelled.append(reason)
        super().cancel_all_pending(reason=reason)


def test_en_erstattet_forbindelses_ventende_kald_annulleres_men_en_anden_klients_roeres_ikke(world):
    reg, _, _, _ = world
    old = RecordingConn(user_id="owner-1", client="jarvisx-electron", client_id="desk-A", ws=object())
    other = RecordingConn(user_id="owner-1", client="jarvisx-mobile", client_id="phone-B", ws=object())
    reg.register(old)
    reg.register(other)
    reg.register(_conn())                       # samme klient som old erstatter den
    assert old.cancelled == ["bridge_replaced"] and other.cancelled == []


def test_annullering_sker_efter_at_registret_er_opdateret_og_uden_laas(world):
    """En annullering der selv rører registret (eller blot tager tid) må ikke holde låsen: den tages UDEN for den."""
    reg, _, _, _ = world

    class Probe(BridgeConnection):
        held_during_cancel: bool | None = None

        def cancel_all_pending(self, *, reason="bridge_disconnected"):
            Probe.held_during_cancel = reg._lock.locked()

    conn = Probe(user_id="owner-1", client="jarvisx-electron", client_id="desk-A", ws=object())
    reg.register(conn)
    reg.unregister(conn)
    assert Probe.held_during_cancel is False


def test_koen_holder_sin_graense_og_en_fejl_i_koeen_vaelter_ikke_kalderen(monkeypatch):
    assert bridge_state_events.QUEUE_MAX == 256 == bridge_state_events._QUEUE.maxsize

    def broken():
        raise RuntimeError("tråd kunne ikke startes")

    monkeypatch.setattr(bridge_state_events, "_ensure_worker", broken)
    bridge_state_events.publish_offline(user_key="u", client_key="c", generation=1, reason="x")   # kaster ikke


def test_arbejdstraaden_overlever_en_udsendelse_der_fejler_og_naar_den_naeste(monkeypatch):
    seen: list[str] = []

    def flaky(kind, payload):
        if payload["generation"] == 1:
            raise RuntimeError("bus-bug")
        seen.append(kind)

    monkeypatch.setattr(bridge_state_events, "_emit", flaky)
    bridge_state_events.publish_offline(user_key="u", client_key="c", generation=1, reason="x")
    bridge_state_events.publish_offline(user_key="u", client_key="c", generation=2, reason="x")
    assert bridge_state_events.flush(5) and seen == ["channel.bridge_offline"]


# ── stabil identitet: en genstart lukker den episode den gamle proces efterlod åben ─────────────────────────────

def _to_observations(events):
    """bus-event → observation, præcis som jobbet gør det (bus_event_to_raw), så kæden testes og ikke et mellemled."""
    from datetime import UTC, datetime, timedelta

    from core.services.continuity_ingest import bus_event_to_raw
    from core.services.continuity_records import Observation

    out = []
    for i, (kind, payload) in enumerate(events):
        at = (datetime(2026, 12, 29, 12, 0, tzinfo=UTC) + timedelta(minutes=i)).isoformat()
        raw = bus_event_to_raw({"id": i + 1, "kind": kind, "payload": payload, "created_at": at})
        assert raw is not None, kind
        out.append(Observation(
            source="bridge", source_generation=1, seq=raw["seq"], dedupe_key=raw["dedupe_key"], subject=raw["subject"],
            scope="shared", kind=raw["kind"], occurred_at=raw["occurred_at"], ingested_at=raw["occurred_at"],
            fields={k: str(v) for k, v in raw["fields"].items()}))
    return out


def _episodes(events):
    from datetime import UTC, datetime

    from core.services.continuity_projector import compute_values

    return compute_values(_to_observations(events), now=datetime(2026, 12, 29, 13, 0, tzinfo=UTC))["episodes"]


def test_efter_en_genstart_har_klienten_samme_emne_og_en_hoejere_generation(world, monkeypatch):
    reg1, _, _, events = world
    old = _conn()
    reg1.register(old)
    reg1.unregister(old)
    events.clear()
    monkeypatch.setattr(bridge_state_events, "_IDENTITY", None)   # processen genstarter: cachen er tom, filen består
    reg2 = BridgeRegistry()                                       # ...og registret er nyt og tomt
    new = _conn()
    reg2.register(new)
    assert _kinds(events) == ["channel.bridge_online"]
    assert events[0][1]["subject"] == bridge_state_events.subject_for("owner-1", "desk-A")
    assert new.reg_seq == 1 and new.generation > old.generation       # reg_seq startede forfra, generationen gjorde ikke


def test_en_ny_proces_lukker_den_episode_den_gamle_efterlod_aaben(world, monkeypatch):
    """Hele historien: offline i proces 1, genstart, klienten forbinder til proces 2: SAMME episode lukkes."""
    reg1, _, _, events = world
    old = _conn()
    reg1.register(old)
    reg1.unregister(old)                                          # online, offline — episoden står åben
    assert [e["closed_at"] for e in _episodes(list(events))] == [None]
    monkeypatch.setattr(bridge_state_events, "_IDENTITY", None)
    BridgeRegistry().register(_conn())                            # proces 2: «set forbundet»
    episodes = _episodes(list(events))
    assert len(episodes) == 1 and episodes[0]["closed_at"] is not None


def test_en_sen_offline_fra_den_gamle_proces_aabner_ikke_en_episode_efter_den_nye_er_forbundet(world, monkeypatch):
    reg1, _, _, events = world
    old = _conn()
    reg1.register(old)
    monkeypatch.setattr(bridge_state_events, "_IDENTITY", None)
    BridgeRegistry().register(_conn())                            # proces 2 er forbundet
    reg1.unregister(old)                                          # proces 1's forsinkede oprydning
    assert _episodes(list(events)) == []   # den gamle proces' offline er ÆLDRE end proces 2's online og tæller ikke


def test_en_genstart_uden_historik_giver_ingen_episode_naar_intet_var_aabent(world, monkeypatch):
    reg, _, _, events = world
    reg.register(_conn())
    monkeypatch.setattr(bridge_state_events, "_IDENTITY", None)
    BridgeRegistry().register(_conn(client_id="desk-B"))
    assert _episodes(list(events)) == []                          # «online» opfinder aldrig en episode


def test_bus_eventet_online_bliver_til_en_bridge_observation():
    from core.services.continuity_ingest import bus_event_to_raw

    raw = bus_event_to_raw({"id": 3, "kind": "channel.bridge_online", "created_at": "2026-12-29T12:00:00+00:00",
                            "payload": {"subject": "bridge-x", "generation": 77, "hemmeligt": "x"}})
    assert raw["source"] == "bridge" and raw["kind"] == "bridge.online" and raw["subject"] == "bridge-x"
    assert raw["fields"] == {"generation": 77}


def test_registret_overlever_at_identiteten_ikke_kan_hentes_og_bruger_et_urbaseret_grundtal(monkeypatch):
    from core.services import jarvisx_bridge as jb

    def boom():
        raise RuntimeError("disk væk")

    monkeypatch.setattr(bridge_state_events, "generation_base", boom)
    monkeypatch.setattr(jb.time, "time", lambda: 1_800_000_000.0)
    reg = BridgeRegistry()
    conn = _conn()
    reg.register(conn)
    assert conn.generation == 1_800_000_000 * 1_000_000 + 1 and reg.klienter_for("owner-1")["desk-A"] is conn


# ── presence: ordnet, frisk og uden cache-I/O under låsen (Codex' fund efter c2ed20ee1) ─────────────────────────

class GatedPublish:
    """Erstatter bridge_presence.publish. Den FØRSTE tomme skrivning står stille til testen slipper den: det er den
    forsinkede skrivning der, uordnet, overskrev en nyere forbindelse i cachen."""

    def __init__(self):
        self.calls: list[dict] = []
        self.entered = threading.Event()
        self.release = threading.Event()
        self._held = False

    def __call__(self, bridges):
        snapshot = {uid: {"clients": sorted(info["clients"])} for uid, info in bridges.items()}
        if not bridges and not self._held:
            self._held = True
            self.entered.set()
            assert self.release.wait(5), "testen slap aldrig den forsinkede skrivning"
        # Noteres FØRST nu: rækkefølgen er den hvori skrivningerne VIRKER (cachen ender i den sidste), ikke den de begyndte i.
        self.calls.append(snapshot)


def test_en_forsinket_tom_skrivning_overskriver_ikke_en_nyere_forbindelse(world, monkeypatch):
    reg, _, _, _ = world
    gate = GatedPublish()
    monkeypatch.setattr(bridge_presence, "publish", gate)
    old = _conn()
    reg.register(old)
    cleanup = threading.Thread(target=lambda: reg.unregister(old))
    cleanup.start()
    assert gate.entered.wait(5)                     # gen. 1's oprydning står midt i en TOM cache-skrivning
    started = time.monotonic()
    new = _conn()
    reg.register(new)                               # gen. 2 registreres mens den tomme skrivning hænger
    assert time.monotonic() - started < 1.0         # og venter ikke på den (cache-I/O er ikke dens sag)
    gate.release.set()
    cleanup.join(5)
    assert gate.calls[-1] == {"owner-1": {"clients": ["desk-A"]}}      # SIDSTE skrivning viser forbindelsen
    assert gate.calls.index({}) < len(gate.calls) - 1                  # og den tomme kom FØR den


def test_den_rigtige_cache_ender_med_den_aktive_forbindelse(isolated_runtime, monkeypatch):
    """Codex' egen prøve, uden mock af bridge_presence: efter forsinkelsen svarer process_for_user stadig."""
    from core.services import shared_cache

    monkeypatch.setenv("JARVIS_ENABLE_RUNTIME_SERVICES", "0")     # vi ER api-processen
    real_set = shared_cache.set
    entered, release, held = threading.Event(), threading.Event(), []

    def delayed(key, value, *, ttl_seconds):
        if key == "bridge:presence:api" and not value.get("bridges") and not held:
            held.append(1)
            entered.set()
            assert release.wait(5)
        return real_set(key, value, ttl_seconds=ttl_seconds)

    monkeypatch.setattr(shared_cache, "set", delayed)
    monkeypatch.setattr(jb, "_now", Clock())
    reg = BridgeRegistry()
    old = _conn()
    reg.register(old)
    cleanup = threading.Thread(target=lambda: reg.unregister(old))
    cleanup.start()
    assert entered.wait(5)
    reg.register(_conn())
    release.set()
    cleanup.join(5)
    assert bridge_presence.process_for_user("owner-1") == "api"


def test_en_aendring_der_kommer_mens_en_skrivning_er_i_gang_bliver_publiceret_bagefter(world, monkeypatch):
    """Ingen tabt opdatering: den kørende skriver samler en ventende ændring op med et FRISKT øjebliksbillede."""
    reg, clock, _, _ = world
    calls: list[tuple[list[str], float]] = []
    first_conn = _conn(client_id="a")

    def publish(bridges):
        info = bridges.get("owner-1", {"clients": {}})
        calls.append((sorted(info["clients"]), max((c["alive_at"] for c in info["clients"].values()), default=0.0)))
        if len(calls) == 1:                               # mens den første skrivning står, sker der to ting:
            reg.register(_conn(client_id="b"))            # en ny forbindelse...
            clock.t += 10
            first_conn.note_alive()                       # ...og et nyt livstegn

    monkeypatch.setattr(bridge_presence, "publish", publish)
    reg.register(first_conn)
    assert [c for c, _ in calls] == [["a"], ["a", "b"]]            # den anden skrivning kom, og med begge forbindelser
    assert calls[1][1] == clock.t                                    # og med det FRISKE livstegn, ikke det gamle


def test_publicering_sker_uden_registrets_laas_og_en_fejl_laaser_ikke_skriveren(world, monkeypatch):
    reg, _, _, _ = world
    held_during_write: list[bool] = []
    boom = {"on": True}

    def publish(bridges):
        held_during_write.append(reg._lock.locked())
        if boom["on"]:
            raise OSError("cache nede")

    monkeypatch.setattr(bridge_presence, "publish", publish)
    reg.register(_conn(client_id="a"))               # må ikke kaste
    boom["on"] = False
    reg.register(_conn(client_id="b"))               # skriveren er ikke blevet hængende som «kørende»
    assert held_during_write == [False, False]
    assert reg._pub_running is False


def test_efter_mange_samtidige_aendringer_er_den_sidste_skrivning_registrets_endelige_tilstand(world, monkeypatch):
    reg, _, _, _ = world
    writes: list[dict] = []
    monkeypatch.setattr(bridge_presence, "publish", lambda bridges: writes.append(
        {uid: sorted(info["clients"]) for uid, info in bridges.items()}))
    barrier = threading.Barrier(16)

    def work(i):
        barrier.wait()
        for n in range(20):
            c = _conn(client_id=f"c{i}-{n % 3}")
            reg.register(c)
            if n % 2:
                reg.unregister(c)

    threads = [threading.Thread(target=work, args=(i,)) for i in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)
    final = {uid: sorted(clients) for uid, clients in reg._snapshot().items()}
    assert writes and writes[-1] == final


def test_to_skrivninger_koerer_aldrig_samtidigt(world, monkeypatch):
    """Selve løftet: ÉN skriver ad gangen. Tæller samtidige kald til cachen under hård trafik (med små pauser, så
    tråde faktisk når at overlappe)."""
    reg, _, _, _ = world
    state = {"active": 0, "max": 0, "writes": 0}
    guard = threading.Lock()

    def publish(bridges):
        with guard:
            state["active"] += 1
            state["max"] = max(state["max"], state["active"])
            state["writes"] += 1
        time.sleep(0.0005)
        with guard:
            state["active"] -= 1

    monkeypatch.setattr(bridge_presence, "publish", publish)
    barrier = threading.Barrier(12)

    def work(i):
        barrier.wait()
        for n in range(40):
            c = _conn(client_id=f"c{i}-{n % 4}")
            reg.register(c)
            reg.unregister(c)

    threads = [threading.Thread(target=work, args=(i,)) for i in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    assert state["max"] == 1 and state["writes"] > 0
    assert reg._pub_running is False and reg._pub_pending is False


def test_en_skriver_der_er_faerdig_giver_den_ikke_et_nyt_flag_fra_sig_to_gange(world, monkeypatch):
    """Efter normal afslutning er flaget nulstillet PRÆCIS én gang: et nyt kald skal kunne blive skriver igen."""
    reg, _, published, _ = world
    reg.register(_conn(client_id="a"))
    assert reg._pub_running is False
    reg.register(_conn(client_id="b"))
    assert len(published) == 2 and reg._pub_running is False


class _HookLock:
    """Pakker en lås og kalder ``on_exit`` LIGE efter hver frigivelse: indsætter en hændelse præcis dér."""

    def __init__(self, real, on_exit):
        self._real, self._on_exit = real, on_exit

    def __enter__(self):
        self._real.acquire()
        return self

    def __exit__(self, *exc):
        self._real.release()
        self._on_exit()


def test_en_ny_skriver_overlever_at_den_forrige_giver_flaget_fra_sig(world, monkeypatch):
    """Deterministisk version af overdragelsen: skriver A afgiver (flag nulstillet), skriver B bliver straks ny skriver og
    står midt i en skrivning, og FØR A's oprydning kører, kommer et tredje kald C. A må ikke nulstille B's flag, ellers
    bliver C en SAMTIDIG skriver."""
    reg, _, _, _ = world
    state = {"active": 0, "max": 0}
    guard = threading.Lock()
    b_inside, b_release = threading.Event(), threading.Event()
    armed = {"on": True}
    threads: list[threading.Thread] = []

    def publish(bridges):
        with guard:
            state["active"] += 1
            state["max"] = max(state["max"], state["active"])
        if threading.current_thread().name == "B":
            b_inside.set()
            assert b_release.wait(5)
        with guard:
            state["active"] -= 1

    def after_release():
        if armed["on"] and reg._pub_running is False and reg._pub_pending is False:
            armed["on"] = False                          # præcis A's afgivelse: flaget er netop nulstillet
            b = threading.Thread(target=reg._publish_presence, name="B")
            threads.append(b)
            b.start()
            assert b_inside.wait(5)                      # B er nu skriver og står midt i en skrivning

    monkeypatch.setattr(bridge_presence, "publish", publish)
    reg._pub_lock = _HookLock(reg._pub_lock, after_release)
    reg.register(_conn(client_id="a"))                   # A: skriver, afgiver, og først DEREFTER kører A's oprydning
    reg._publish_presence()                              # C kommer mens B stadig skriver
    b_release.set()
    for t in threads:
        t.join(5)
    assert state["max"] == 1                             # aldrig to samtidige skrivere
    assert reg._pub_running is False and reg._pub_pending is False
