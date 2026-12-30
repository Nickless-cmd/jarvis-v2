"""Codex' review af a70e1e5ce (to nye P2-fund).

1. En tilbagekaldt revision (privatlivsgenerationen er rykket) skal genudgives selv når værdierne er ens; ellers svarer
   authorized_view_current refresh_pending til uafhængigt input ændrer noget.
2. Wake-up-kvitteringen skal scanne frem fra forberedelsens EGET vindue. Ved første tur genlæste den «seneste 30», så en udeladt
   notabel hændelse faldt ud af vinduet mens modellen svarede, og mærket rykkede forbi den uden at den var leveret.
"""
from __future__ import annotations

from datetime import UTC, datetime

from core.services import session_wakeup as sw
from core.services.continuity_projector import Projector
from core.services.continuity_store import ContinuityStore
from core.services.continuity_records import Audience
from core.services.continuity_views import authorized_view_current
from tests.test_session_wakeup_delivery import _ev, _install_bus, store  # noqa: F401


def _clock():
    return datetime(2026, 12, 28, 12, 10, tzinfo=UTC)


# ── fund 1: privatlivsgenerationen i «uændret»-tjekket ──────────────────────

def test_en_tilbagekaldt_revision_genudgives_selv_naar_vaerdierne_er_ens(tmp_path):
    st = ContinuityStore(tmp_path / "c.db", clock=_clock)
    p = Projector(st, clock=_clock, partition="shared")
    first = p.refresh(holder="t")
    assert first is not None
    st.bump_privacy_generation("*")
    assert authorized_view_current(st, "shared", _audience())["status"] == "refresh_pending"
    second = p.refresh(holder="t")
    assert second is not None
    assert p.last_outcome == "published"
    assert second.revision == first.revision + 1
    assert second.privacy_generation == st.privacy_generation("ALL")
    assert second.privacy_generation != first.privacy_generation
    assert second.values == first.values  # ens værdier: det var netop dét der skjulte genudgivelsen
    assert authorized_view_current(st, "shared", _audience())["status"] != "refresh_pending"


def test_uaendret_er_stadig_uaendret_naar_intet_er_rykket(tmp_path):
    st = ContinuityStore(tmp_path / "c.db", clock=_clock)
    p = Projector(st, clock=_clock, partition="shared")
    assert p.refresh(holder="t") is not None
    assert p.refresh(holder="t") is None
    assert p.last_outcome == "unchanged"
    assert st.current_revision("shared").revision == 1


def _audience():
    return Audience(owner_id="u1", workspace="w", mode="chat", destination="local")


# ── fund 2: kvitteringens vindue ────────────────────────────────────────────

def _six_groups(base=1000):
    # Seks forskellige emner = seks grupper; digesten viser højst fem, så den ÆLDSTE (base+1) udelades.
    return [_ev(base + i, "runtime.error", component=f"komponent{i}") for i in range(1, 7)]


def test_kvitteringen_bruger_forberedelsens_vindue_og_efterlader_den_udeladte_efter_maerket(store, monkeypatch):  # noqa: F811
    bus = _install_bus(monkeypatch, _six_groups())
    m = sw.prepare_wakeup("s1")
    assert m is not None
    assert m.window_start == 1001
    assert m.covered == frozenset({1002, 1003, 1004, 1005, 1006})
    bus.events += [_ev(2000 + i, "tool.invoked") for i in range(30)]  # 30 stille hændelser mens modellen svarer
    mark = sw.confirm_delivery(m)
    assert mark == 1000  # IKKE 2029: den udeladte hændelse 1001 ligger efter mærket
    assert sw.last_seen_event_id("s1") == 1000
    # Næste forberedelse læser frem fra mærket og finder den udeladte hændelse, ikke de stille.
    again = sw.prepare_wakeup("s1")
    assert again is not None
    assert again.covered == frozenset({1001})
    assert sw.confirm_delivery(again) == 2029
    assert sw.last_seen_event_id("s1") == 2029


def test_uden_stoej_i_mellemtiden_rykker_maerket_stadig_hele_vejen(store, monkeypatch):  # noqa: F811
    _install_bus(monkeypatch, _six_groups()[1:])  # fem grupper: alle vises
    m = sw.prepare_wakeup("s2")
    assert m is not None
    assert m.covered == frozenset({1002, 1003, 1004, 1005, 1006})
    assert sw.confirm_delivery(m) == 1006
    assert sw.last_seen_event_id("s2") == 1006


def test_en_eksisterende_session_bruger_stadig_sit_maerke_og_intet_vindue(store, monkeypatch):  # noqa: F811
    bus = _install_bus(monkeypatch, _six_groups()[1:])
    first = sw.prepare_wakeup("s3")
    assert sw.confirm_delivery(first) == 1006
    bus.events += [_ev(1100, "runtime.error", component="ny")]
    second = sw.prepare_wakeup("s3")
    assert second is not None
    assert second.window_start == 0
    assert second.covered == frozenset({1100})
    assert sw.confirm_delivery(second) == 1100
