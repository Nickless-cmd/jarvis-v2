"""Codex' review af 2abd3b4ba (P2): en gendannelse må aldrig omstøde ejerens samtykke.

``restore_snapshot`` bevarede tombstones, privatlivsgenerationer og leases, men lod ``source_switches`` og ``notice_settings`` følge
snapshotten. Slog en ejer en kilde eller en meddelelse fra EFTER et snapshot, tændte en gendannelse dem igen uden et nyt ejervalg.
Samme gælder de to logs: afsendelsesloggen holder nedkølingen (ellers sendes samme meddelelse igen), og kontaktloggen er revisionssporet.
Samtykke er driftsstate: det går aldrig baglæns.
"""
from __future__ import annotations

import sqlite3
from datetime import UTC, datetime

import pytest

from core.services.continuity_notices import Notices
from core.services.continuity_store import ContinuityStore
from core.services.continuity_switches import Switches

NOW = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)


def _clock():
    return NOW


@pytest.fixture
def world(tmp_path):
    store = ContinuityStore(tmp_path / "c.db", clock=_clock)
    kv: dict = {}
    switches = Switches(store, clock=_clock, kv_get=lambda k, d: kv.get(k, d), kv_set=kv.__setitem__)
    notices = Notices(store, clock=_clock, switches=switches)
    return store, switches, notices, tmp_path


def _restore(store, tmp_path, take_snapshot):
    """Tag et snapshot, lad ``take_snapshot`` ændre live-state bagefter, og gendan snapshotten."""
    snapshot = tmp_path / "gammel.db"
    store.export_snapshot(snapshot)
    take_snapshot()
    store.restore_snapshot(snapshot)


def test_en_kilde_ejeren_slukkede_efter_snapshotten_forbliver_slukket(world):
    store, switches, _, tmp = world
    assert switches.source_enabled("bridge") is True
    _restore(store, tmp, lambda: switches.set_source("bridge", False, by="owner", reason="stop"))
    assert switches.source_enabled("bridge") is False


def test_en_kilde_ejeren_taendte_efter_snapshotten_forbliver_taendt(world):
    store, switches, _, tmp = world
    assert switches.set_source("bridge", False, by="owner").status == "set"
    _restore(store, tmp, lambda: switches.set_source("bridge", True, by="owner"))
    assert switches.source_enabled("bridge") is True


def test_en_meddelelse_ejeren_fravalgte_efter_snapshotten_forbliver_fravalgt(world):
    store, _, notices, tmp = world
    assert notices.set_enabled("u1", "episode", True, by="owner").status == "set"
    _restore(store, tmp, lambda: notices.set_enabled("u1", "episode", False, by="owner"))
    decision = notices.decide("u1", "episode", "k1", urgency="optional")
    assert (decision.send, decision.reason) == (False, "not_opted_in")


def test_et_valg_taget_efter_snapshotten_overlever(world):
    store, _, notices, tmp = world
    _restore(store, tmp, lambda: notices.set_enabled("u1", "obligation", True, by="owner"))
    assert notices.decide("u1", "obligation", "k1", urgency="optional").send is True


def test_afsendelsesloggen_holder_nedkoelingen_efter_en_gendannelse(world):
    store, _, notices, tmp = world
    assert notices.set_enabled("u1", "episode", True, by="owner").status == "set"
    sent = []
    _restore(store, tmp, lambda: sent.append(notices.decide("u1", "episode", "samme", urgency="optional")))
    assert sent[0].send is True
    again = notices.decide("u1", "episode", "samme", urgency="optional")
    assert (again.send, again.reason) == (False, "cooldown")  # ikke sendt en gang til


def test_kontaktloggen_mister_ingen_ejerhandling(world):
    store, switches, _, tmp = world
    switches.set_source("bridge", False, by="owner", reason="foer")
    _restore(store, tmp, lambda: switches.set_source("heartbeat", False, by="guard", reason="efter"))
    log = switches.log()
    assert [(e["path"], e["action"], e["reason"]) for e in log] == [
        ("source:bridge", "set_off", "foer"), ("source:heartbeat", "set_off", "efter")]
    assert [e["id"] for e in log] == sorted({e["id"] for e in log})  # entydige id'er


def test_en_gendannelse_goer_ikke_en_slukket_kontakt_taendt_og_roerer_ikke_andre_kilder(world):
    store, switches, _, tmp = world
    switches.set_source("heartbeat", False, by="owner")
    _restore(store, tmp, lambda: switches.set_source("bridge", False, by="owner"))
    assert (switches.source_enabled("heartbeat"), switches.source_enabled("bridge")) == (False, False)
    assert switches.source_enabled("ukendt") is True


def test_en_tabel_snapshotten_mangler_faar_livets_raekker(tmp_path):
    store = ContinuityStore(tmp_path / "c.db", clock=_clock)
    snapshot = tmp_path / "gammel.db"
    store.export_snapshot(snapshot)  # taget FØR kontakterne fandtes: ingen samtykketabeller i snapshotten
    switches = Switches(store, clock=_clock, kv_get=lambda k, d: d, kv_set=lambda k, v: None)
    Notices(store, clock=_clock, switches=switches).set_enabled("u1", "episode", True, by="owner")
    switches.set_source("bridge", False, by="owner")
    store.restore_snapshot(snapshot)
    assert switches.source_enabled("bridge") is False
    assert Notices(store, clock=_clock, switches=switches).decide("u1", "episode", "k", urgency="optional").send is True


def test_uden_samtykketabeller_i_live_beholdes_snapshottens_og_intet_gaar_i_stykker(tmp_path):
    other = ContinuityStore(tmp_path / "other.db", clock=_clock)
    Switches(other, clock=_clock, kv_get=lambda k, d: d, kv_set=lambda k, v: None).set_source("bridge", False, by="owner")
    snapshot = tmp_path / "med.db"
    other.export_snapshot(snapshot)
    store = ContinuityStore(tmp_path / "c.db", clock=_clock)
    store.restore_snapshot(snapshot)
    conn = sqlite3.connect(tmp_path / "c.db")
    try:
        assert conn.execute("SELECT name, enabled FROM source_switches").fetchall() == [("bridge", 0)]
    finally:
        conn.close()
