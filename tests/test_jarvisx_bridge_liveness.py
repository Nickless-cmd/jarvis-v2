"""Continuity-v1: desk-broens livstegn og verificerede tilstandsskift (ChatGPT, grønt lys fra Bjørn i chatten).

Livstegn: klientens EGET pong/ping (ikke at serveren kunne SENDE) er evidens for at forbindelsen lever. Det bæres pr.
forbindelse med en generation, så en genlæst eller tom registrering aldrig kan bevise en levende bro.

Tilstandsskift: channel.bridge_offline/_recovered udsendes kun når registret SELV har set forbindelsen forsvinde/vende
tilbage, pr. forbindelse og generation. Cacheudløb og læsefejl er ikke en forbindelse og giver aldrig offline.
"""
from __future__ import annotations

import pytest

from core.services import bridge_presence, bridge_state_events
from core.services import jarvisx_bridge as jb
from core.services.jarvisx_bridge import BridgeConnection, BridgeRegistry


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
    monkeypatch.setattr(bridge_state_events, "_emit", lambda kind, payload: events.append((kind, payload)))
    return BridgeRegistry(), clock, published, events


def _conn(user="owner-1", client="jarvisx-electron", client_id="desk-A"):
    return BridgeConnection(user_id=user, client=client, client_id=client_id, platform="linux", ws=object())


# ── livstegn ────────────────────────────────────────────────────────────────

def test_registreringen_er_selv_et_livstegn_og_baerer_generationen(world):
    reg, clock, published, _ = world
    conn = _conn()
    reg.register(conn)
    client = published[-1]["owner-1"]["clients"]["desk-A"]
    assert client["alive_at"] == clock.t and client["generation"] == conn.reg_seq == 1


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
    assert client["generation"] == second.reg_seq == 2 and client["alive_at"] == clock.t


# ── tilstandsskift ──────────────────────────────────────────────────────────

def test_foerste_forbindelse_er_ingen_recovered_og_en_lukning_giver_offline_med_generation(world):
    reg, _, _, events = world
    conn = _conn()
    reg.register(conn)
    assert events == []   # intet kendt tidligere: ingen opdigtet «recovered»
    reg.unregister(conn)
    assert [k for k, _ in events] == ["channel.bridge_offline"]
    payload = events[0][1]
    assert payload["generation"] == 1 and payload["reason"] == "disconnected"
    assert set(payload) == {"subject", "generation", "reason"}


def test_genforbindelse_efter_offline_giver_recovered_bundet_til_den_gamle_generation(world):
    reg, _, _, events = world
    first = _conn()
    reg.register(first)
    reg.unregister(first)
    second = _conn()
    reg.register(second)
    assert [k for k, _ in events] == ["channel.bridge_offline", "channel.bridge_recovered"]
    offline, recovered = events[0][1], events[1][1]
    assert recovered["generation"] == second.reg_seq == 2 and recovered["previous_generation"] == 1
    assert offline["subject"] == recovered["subject"]   # samme forbindelse: samme episode


def test_en_erstattet_forbindelse_er_hverken_offline_eller_recovered(world):
    reg, _, _, events = world
    old, new = _conn(), _conn()
    reg.register(old)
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
    assert events == []


def test_dobbelt_unregister_giver_kun_et_offline(world):
    reg, _, _, events = world
    conn = _conn()
    reg.register(conn)
    reg.unregister(conn)
    reg.unregister(conn)
    assert [k for k, _ in events] == ["channel.bridge_offline"]


def test_en_fjernet_zombie_giver_offline_med_aarsagen(world):
    reg, _, _, events = world
    conn = _conn()
    reg.register(conn)
    reg._evict_if_current("owner-1", conn, reason="send_failed")
    assert events[0][1]["reason"] == "evicted:send_failed"


def test_to_adskilte_forbindelser_har_hver_deres_subject_og_episode(world):
    reg, _, _, events = world
    desk, phone = _conn(client_id="desk-A"), _conn(client="jarvisx-mobile", client_id="phone-B")
    reg.register(desk)
    reg.register(phone)
    reg.unregister(desk)
    reg.unregister(phone)
    subjects = [p["subject"] for _, p in events]
    assert len(subjects) == 2 and subjects[0] != subjects[1]


def test_to_ejere_med_samme_klientnavn_deler_aldrig_subject(world):
    reg, _, _, events = world
    a, b = _conn(user="owner-1"), _conn(user="owner-2")
    reg.register(a)
    reg.register(b)
    reg.unregister(a)
    reg.unregister(b)
    assert events[0][1]["subject"] != events[1][1]["subject"]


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
    assert [k for k, _ in events] == ["channel.bridge_offline", "channel.bridge_recovered"]


def test_en_publiceringsfejl_vaelter_ikke_registret(world, monkeypatch):
    reg, _, _, _ = world

    def boom(kind, payload):
        raise RuntimeError("bus nede")

    monkeypatch.setattr(bridge_state_events, "_emit", boom)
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
    assert [k for k, _ in events] == ["channel.bridge_offline"]   # lukningen af socketen: verificeret offline
