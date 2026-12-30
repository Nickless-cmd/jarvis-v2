"""Continuity-v1 R2: to arbejdere, gammel skriver, nulstillet kildesekvens (spec §3, §10).

`jarvis-api` og `jarvis-runtime` kører samme kode i hver sin proces og deler
state-filerne; hver gemning skriver HELE filen. Her bruges rigtige filer og
rigtig fil-lås: en mock af låsen kan ikke se om låsen virker.

Pass-betingelse (R2): ét committet resultat pr. hændelse, gammel skriver afvist,
og sen/nulstillet evidens havner på det rigtige sted i stedet for at forsvinde.
"""
from __future__ import annotations

import contextvars
import threading

import pytest

from core.runtime import state_store
from core.services import session_wakeup as sw


class FakeBus:
    def __init__(self, events):
        self.events = list(events)

    def recent(self, limit=30):
        return sorted(self.events, key=lambda e: e["id"])[-limit:][::-1] if limit == 1 else (
            sorted(self.events, key=lambda e: e["id"])[-limit:]
        )

    def recent_since_id(self, last_id, limit=200):
        return [e for e in sorted(self.events, key=lambda e: e["id"]) if e["id"] > last_id][:limit]


def _ev(i, kind="runtime.error"):
    return {"id": i, "kind": kind, "created_at": f"2026-12-28T09:{i % 60:02d}:00+00:00",
            "payload": {"error": f"fejl {i}"}}


@pytest.fixture
def real_store(tmp_path, monkeypatch):
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path / "state")
    sw._CONFIRMED.clear()
    return tmp_path / "state"


def _bus(monkeypatch, events):
    bus = FakeBus(events)
    monkeypatch.setattr("core.eventbus.bus.event_bus", bus)
    return bus


def _confirm_concurrently(manifests):
    barrier = threading.Barrier(len(manifests))
    results: list = [None] * len(manifests)

    def run(i, m):
        barrier.wait()
        results[i] = sw.confirm_delivery(m, attempt_id=f"att-{i}")

    # Hver tråd kører i en KOPI af hovedtrådens kontekst. confirm_delivery sammenligner manifestets binding (bygget i hovedtråden) med
    # current_binding() i den kaldende kontekst; en ny tråd starter ellers med en TOM kontekst, og så afhænger testen af om en tidligere test
    # har efterladt en ContextVar i hovedtråden. Det gjorde den: i den fulde suite blev alle otte kvitteringer afvist (None), alene bestod den.
    threads = [threading.Thread(target=contextvars.copy_context().run, args=(run, i, m)) for i, m in enumerate(manifests)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def test_kvitteringerne_afhaenger_ikke_af_en_kontekst_en_tidligere_test_har_efterladt(real_store, monkeypatch):
    """Måling fra den fulde suite: testen under bestod alene, men fejlede (alle otte kvitteringer None) når en tidligere test havde efterladt
    en kontekst i hovedtråden, fordi arbejdstrådene startede med en tom. Her sættes konteksten UDTRYKKELIGT i hovedtråden."""
    from core.identity import workspace_context as wc

    _bus(monkeypatch, [_ev(1), _ev(2), _ev(3)])
    token = wc.set_context(workspace_name="laekket-workspace", user_id="laekket-bruger", role="owner")
    try:
        manifests = [sw.prepare_wakeup(s) for s in (f"s{i}" for i in range(4))]
        assert all(m is not None and m.binding != ("", "", "", "") for m in manifests)
        assert _confirm_concurrently(manifests) == [3, 3, 3, 3]
    finally:
        wc._current_state.reset(token)


def test_to_processer_mister_ikke_hinandens_kvitteringer(real_store, monkeypatch):
    _bus(monkeypatch, [_ev(1), _ev(2), _ev(3)])
    sessions = [f"s{i}" for i in range(8)]
    for round_no in range(15):
        for f in real_store.glob("*") if real_store.exists() else []:
            f.unlink()
        sw._CONFIRMED.clear()
        manifests = [sw.prepare_wakeup(s) for s in sessions]
        assert all(m is not None for m in manifests)
        results = _confirm_concurrently(manifests)
        assert results == [3] * len(sessions), f"runde {round_no}: {results}"
        marks = sw._load_marks()
        assert marks == {s: 3 for s in sessions}, f"runde {round_no}: mærke tabt {marks}"
        log = state_store.load_json(sw._DELIVERY_LOG_KEY, [])
        assert sorted(e["attempt_id"] for e in log) == sorted(f"att-{i}" for i in range(8)), (
            f"runde {round_no}: leveringslog mistede poster"
        )


def test_to_arbejdere_paa_samme_session_giver_samme_maerke(real_store, monkeypatch):
    _bus(monkeypatch, [_ev(1), _ev(2)])
    a = sw.prepare_wakeup("s1")
    b = sw.prepare_wakeup("s1")  # anden arbejder, samme tilstand
    assert sw.confirm_delivery(a) == 2
    assert sw.confirm_delivery(b) == 2  # idempotent: samme resultat, intet tilbageskridt
    assert sw.last_seen_event_id("s1") == 2
    assert sw.wakeup_digest("s1") is None


def test_gammel_skriver_afvises_efter_nulstilling(real_store, monkeypatch):
    bus = _bus(monkeypatch, [_ev(i) for i in range(1, 51)])
    first = sw.prepare_wakeup("s1")
    old = sw.prepare_wakeup("s1")  # bygget mod den gamle sekvens; hænger mens verden flytter sig
    assert sw.confirm_delivery(first) == 50
    bus.events[:] = [_ev(1), _ev(2)]  # snapshot genskabt: sekvensen starter forfra
    fresh = sw.prepare_wakeup("s1")
    assert fresh.reset is True and fresh.generation == 1
    assert sw.confirm_delivery(fresh) == 2
    assert sw.last_seen_event_id("s1") == 2
    # Den gamle skriver vågner nu. Dens generation er overhalet: afvist, intet skrevet.
    assert old.generation == 0 and sw._load_generation("s1") == 1
    assert sw.confirm_delivery(old) is None
    assert sw.last_seen_event_id("s1") == 2
    assert old.manifest_id not in sw._CONFIRMED


def test_nulstillet_kildesekvens_tier_ikke_for_evigt(real_store, monkeypatch):
    bus = _bus(monkeypatch, [_ev(i) for i in range(1, 51)])
    sw.confirm_delivery(sw.prepare_wakeup("s1"))
    assert sw.last_seen_event_id("s1") == 50
    bus.events[:] = [_ev(1), _ev(2, kind="runtime.deploy_failed")]  # restore af ældre snapshot
    manifest = sw.prepare_wakeup("s1")
    assert manifest is not None and "runtime.deploy_failed" in manifest.text
    assert sw.last_seen_event_id("s1") == 50  # forberedelse flytter intet
    assert sw.confirm_delivery(manifest) == 2
    assert sw.last_seen_event_id("s1") == 2
    assert sw.wakeup_digest("s1") is None


def test_stille_kilde_under_maerket_uden_nulstilling_er_ikke_en_nulstilling(real_store, monkeypatch):
    _bus(monkeypatch, [_ev(i) for i in range(1, 6)])
    sw.confirm_delivery(sw.prepare_wakeup("s1"))
    assert sw.prepare_wakeup("s1") is None  # intet nyt, id'erne er intakte
    assert sw._load_generation("s1") == 0


def test_to_arbejdere_der_begge_ser_nulstillingen_ender_paa_samme_tilstand(real_store, monkeypatch):
    bus = _bus(monkeypatch, [_ev(i) for i in range(1, 51)])
    sw.confirm_delivery(sw.prepare_wakeup("s1"))
    bus.events[:] = [_ev(1), _ev(2)]
    a, b = sw.prepare_wakeup("s1"), sw.prepare_wakeup("s1")
    assert a.reset and b.reset and a.generation == b.generation == 1
    assert sw.confirm_delivery(a) == 2
    assert sw.confirm_delivery(b) == 2
    assert sw.last_seen_event_id("s1") == 2 and sw._load_generation("s1") == 1


def test_lagring_der_fejler_giver_ingen_falsk_kvittering(real_store, monkeypatch):
    _bus(monkeypatch, [_ev(1)])
    manifest = sw.prepare_wakeup("s1")
    real_save = sw.save_json_strict

    def failing(name, data):
        if name == sw._DELIVERED_KEY:
            raise OSError("disk fuld")
        real_save(name, data)

    monkeypatch.setattr(sw, "save_json_strict", failing)
    assert sw.confirm_delivery(manifest) is None
    assert sw.last_seen_event_id("s1") == 0
    assert manifest.manifest_id not in sw._CONFIRMED
    assert sw.wakeup_digest("s1") is not None  # hændelsen står stadig til næste forsøg
    monkeypatch.setattr(sw, "save_json_strict", real_save)
    assert sw.confirm_delivery(manifest) == 1  # samme manifest kan prøve igen


def test_maerke_der_ikke_kunne_skrives_blokerer_ikke_et_nyt_forsoeg(real_store, monkeypatch):
    _bus(monkeypatch, [_ev(1)])
    manifest = sw.prepare_wakeup("s1")
    real_save = sw.save_json_strict

    def failing(name, data):
        if name == sw._STATE_KEY:
            raise OSError("skrivebeskyttet")
        real_save(name, data)

    monkeypatch.setattr(sw, "save_json_strict", failing)
    assert sw.confirm_delivery(manifest) is None
    assert sw.last_seen_event_id("s1") == 0
    monkeypatch.setattr(sw, "save_json_strict", real_save)
    assert sw.confirm_delivery(manifest) == 1
    assert sw.last_seen_event_id("s1") == 1
