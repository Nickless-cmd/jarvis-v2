"""Continuity-v1 inkrement 1: en digest kan forberedes uden at blive «set».

Fejlen (spec §2): wakeup_digest() rykkede sessionens mærke til nyeste hændelse,
FØR digesten var sendt. En kasseret prompt (prewarm, afvist request, nedlagt
tur) åd dermed næste anledning til at fortælle om hændelsen. Mærket må kun
rykke, når leveringen er bekræftet, og kun gennem hændelser der er gjort rede
for (R1: ingen hændelse forsvinder tavst bag en 5-linjers grænse).
"""
from __future__ import annotations

import pytest

from core.services import session_wakeup as sw


class FakeBus:
    def __init__(self, events):
        self.events = list(events)

    def recent(self, limit=30):
        return self.events[-limit:]

    def recent_since_id(self, last_id, limit=200):
        return [e for e in self.events if int(e["id"]) > int(last_id)][:limit]


@pytest.fixture
def store(monkeypatch):
    state: dict = {}
    monkeypatch.setattr(sw, "load_json", lambda key, default: state.get(key, default))
    monkeypatch.setattr(sw, "save_json", lambda key, value: state.__setitem__(key, dict(value)))
    sw._PENDING.clear()
    return state


def _install_bus(monkeypatch, events):
    bus = FakeBus(events)
    monkeypatch.setattr("core.eventbus.bus.event_bus", bus)
    return bus


def _ev(i, kind="runtime.error", **payload):
    return {"id": i, "kind": kind, "created_at": f"2026-12-28T09:{i:02d}:00+00:00",
            "payload": payload or {"error": f"fejl {i}"}}


def test_forberedelse_flytter_ikke_maerket(store, monkeypatch):
    _install_bus(monkeypatch, [_ev(1)])
    first = sw.wakeup_digest("s1")
    assert first is not None and "runtime.error" in first
    assert sw.last_seen_event_id("s1") == 0
    assert store == {}


def test_kasseret_prompt_aeder_ikke_naeste_anledning(store, monkeypatch):
    _install_bus(monkeypatch, [_ev(1)])
    assert sw.wakeup_digest("s1") is not None  # forberedt og kasseret
    sw._PENDING.clear()  # modulet genindlæst / arbejderen genskabt
    again = sw.wakeup_digest("s1")
    assert again is not None and "runtime.error" in again


def test_bekraeftet_levering_rykker_maerket_og_ikke_to_gange(store, monkeypatch):
    _install_bus(monkeypatch, [_ev(1), _ev(2, kind="tool.invoked")])
    assert sw.wakeup_digest("s1") is not None
    assert sw.confirm_delivery("s1") == 2
    assert sw.last_seen_event_id("s1") == 2
    assert sw.wakeup_digest("s1") is None
    assert sw.confirm_delivery("s1") is None  # intet afventende


def test_fem_linjers_graensen_taber_ikke_den_sjette_art(store, monkeypatch):
    kinds = [f"runtime.k{i}_failed" for i in range(1, 7)]  # 6 forskellige arter
    _install_bus(monkeypatch, [_ev(i + 1, kind=k) for i, k in enumerate(kinds)])
    digest = sw.wakeup_digest("s1")
    assert digest is not None
    shown = [k for k in kinds if k in digest]
    assert len(shown) == 5
    sw.confirm_delivery("s1")
    # Det de fem dækkede er kvitteret; den udeladte art er stadig til stede.
    left = sw.wakeup_digest("s1")
    assert left is not None
    hidden = [k for k in kinds if k not in shown]
    assert len(hidden) == 1 and hidden[0] in left


def test_nyere_hul_foer_dækket_hændelse_blokerer_maerket(store, monkeypatch):
    # id 1 (art A) udeladt af grænsen, id 6 dækket: mærket må ikke springe over 1.
    events = [_ev(1, kind="runtime.a_failed")] + [
        _ev(i, kind=f"runtime.b{i}_failed") for i in range(2, 7)
    ] + [_ev(7, kind="runtime.a_failed")]
    _install_bus(monkeypatch, events)
    sw.wakeup_digest("s1")
    pos = sw.confirm_delivery("s1")
    assert pos is not None
    assert sw.last_seen_event_id("s1") == pos
    remaining = sw.wakeup_digest("s1")
    # alle hændelser <= pos er gjort rede for; resten er stadig synlige
    shown_ids = [e["id"] for e in events if e["id"] > pos]
    assert (remaining is None) == (not shown_ids)


def test_gentagne_forberedelser_er_idempotente(store, monkeypatch):
    _install_bus(monkeypatch, [_ev(1), _ev(2)])
    assert sw.wakeup_digest("s1") == sw.wakeup_digest("s1")
    assert store == {}


def _stream_with(monkeypatch, items, raises=None):
    from core.services import visible_model as vm

    def fake(**_kw):
        yield from items
        if raises:
            raise raises

    monkeypatch.setattr(vm, "_stream_visible_model_routed", fake)
    return vm


def test_soem_kvitterer_ved_foerste_svar_event(store, monkeypatch):
    _install_bus(monkeypatch, [_ev(1)])
    vm = _stream_with(monkeypatch, [vm_delta := object(), object()])
    assert sw.wakeup_digest("s1") is not None
    got = []
    for item in vm.stream_visible_model(message="x", provider="p", model="m", session_id="s1"):
        got.append(item)
        if len(got) == 1:
            assert sw.last_seen_event_id("s1") == 1  # kvitteret FØR videregivelse
    assert got[0] is vm_delta
    assert sw.last_seen_event_id("s1") == 1


def test_soem_kvitterer_ikke_naar_streamen_doer_foer_svar(store, monkeypatch):
    _install_bus(monkeypatch, [_ev(1)])
    vm = _stream_with(monkeypatch, [], raises=RuntimeError("timeout"))
    assert sw.wakeup_digest("s1") is not None
    with pytest.raises(RuntimeError):
        list(vm.stream_visible_model(message="x", provider="p", model="m", session_id="s1"))
    assert sw.last_seen_event_id("s1") == 0
    assert sw.wakeup_digest("s1") is not None  # stadig til stede til næste forsøg
