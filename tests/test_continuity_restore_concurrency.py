"""Continuity-v1 R5 under samtidighed (Codex' blokerende fund på b119c7413).

Fundet: tag et snapshot af 200 observationer; lad proces A læse driftsstate; lad proces B kalde
purge_source (0 tilbage); fortsæt A med backup og overlejring → ALLE 200 kom tilbage, og add_observation
gav «duplicate». Læsere så desuden de slettede rækker mellem backup og overlejring, selv uden skrivere.

Kravet: eksklusiv vedligeholdelse på tværs af processerne under HELE restore inkl. læsere, og en
færdigbygget og VERIFICERET kopi før frigivelse, så en fejl midtvejs heller ikke viser slettet indhold.
«Hold transaktioner korte og håndtér timeout eksplicit.»
"""
from __future__ import annotations

import sqlite3
import threading
import time
from datetime import UTC, datetime

import pytest

from core.services.continuity_ingest import Ingestor, SourceRegistry, SourceSpec
from core.services.continuity_records import Observation
from core.services.continuity_store import ContinuityStore, StoreBusy

NOW = datetime(2026, 12, 28, 13, 0, tzinfo=UTC)


def _clock():
    return NOW


def O(i, source="kilde"):
    ts = "2026-12-28T08:00:00Z"
    return Observation(source=source, source_generation=1, seq=None, dedupe_key=f"k{i}", subject=f"s{i}",
                       scope="shared", kind="link.down", occurred_at=ts, ingested_at=ts)


@pytest.fixture
def store(tmp_path):
    return ContinuityStore(tmp_path / "c.db", clock=_clock)


def _seed(store, n=200):
    for i in range(n):
        store.add_observation(O(i))


def test_en_purge_midt_i_restore_bliver_ikke_overskrevet(store, tmp_path):
    _seed(store)
    snapshot = tmp_path / "snap.db"
    store.export_snapshot(snapshot)
    purged: dict = {}

    def purge_from_other_process():
        purged["count"] = store.purge_source("kilde", reason="owner-delete")

    other: list[threading.Thread] = []

    def hook():  # kører INDE I vedligeholdelsen, efter driftsstate er læst
        thread = threading.Thread(target=purge_from_other_process)
        thread.start()
        other.append(thread)
        time.sleep(0.4)
        assert "count" not in purged  # B skal vente: vedligeholdelsen er eksklusiv

    store._restore_hook = hook
    store.restore_snapshot(snapshot)
    other[0].join(timeout=10)

    assert purged["count"] == 200                       # B's purge kørte EFTER restore og fjernede alt igen
    assert store.observations() == []                   # ingen genopstandelse
    assert store.add_observation(O(7)) == "tombstoned"  # ikke «duplicate»: tombstonen overlevede


def test_en_laeser_ser_aldrig_det_slettede_midt_i_en_restore(store, tmp_path):
    _seed(store)
    snapshot = tmp_path / "snap.db"
    store.export_snapshot(snapshot)
    store.purge_source("kilde", reason="owner-delete")
    assert store.observations() == []
    seen: dict = {}

    def reader():
        seen["rows"] = len(store.observations())

    threads: list[threading.Thread] = []

    def hook():  # midt i restore, hvor den gamle kode havde lagt de 200 rækker tilbage i live-filen
        t = threading.Thread(target=reader)
        t.start()
        threads.append(t)
        time.sleep(0.3)

    store._restore_hook = hook
    store.restore_snapshot(snapshot)
    threads[0].join(timeout=10)
    assert seen["rows"] == 0  # læseren blev holdt ude og så kun det færdige resultat


def test_en_fejl_midtvejs_efterlader_live_filen_uaendret_og_viser_intet_slettet(store, tmp_path):
    _seed(store, 20)
    snapshot = tmp_path / "snap.db"
    store.export_snapshot(snapshot)
    store.purge_source("kilde", reason="owner-delete")
    generation = store.privacy_generation("u1")

    def boom():
        raise OSError("disk fuld midt i restore")

    store._restore_hook = boom
    with pytest.raises(OSError):
        store.restore_snapshot(snapshot)
    assert store.observations() == []                       # intet slettet kom tilbage
    assert store.privacy_generation("u1") == generation      # intet halvt skrevet
    assert not (tmp_path / "c.db.restore-tmp").exists()      # den halve kopi er ryddet


def test_en_fejl_EFTER_kopien_er_lavet_rydder_den_halve_kopi_og_efterlader_live_uaendret(store, tmp_path, monkeypatch):
    _seed(store, 20)
    snapshot = tmp_path / "snap.db"
    store.export_snapshot(snapshot)
    store.purge_source("kilde", reason="owner-delete")

    def boom(*a, **k):
        assert (tmp_path / "c.db.restore-tmp").exists()  # kopien ER lavet, når fejlen kommer
        raise sqlite3.DatabaseError("overlejringen fejlede")

    monkeypatch.setattr(store, "_overlay_and_verify", boom)
    with pytest.raises(sqlite3.DatabaseError):
        store.restore_snapshot(snapshot)
    assert not (tmp_path / "c.db.restore-tmp").exists() and store.observations() == []


def test_verifikationen_afviser_en_kopi_med_en_tombstonet_observation(store, tmp_path):
    _seed(store, 3)
    victim = store.observations()[0][1]
    with sqlite3.connect(store.path) as conn:  # en tombstone der IKKE har fjernet sin række
        conn.execute("INSERT INTO tombstones (obs_id, source, reason, at) VALUES (?,?,?,?)",
                     (victim.obs_id, "kilde", "x", "2026-12-28T13:00:00Z"))
    with pytest.raises(sqlite3.DatabaseError, match="tombstonet"):
        ContinuityStore._verify_copy(store.path)


def test_en_ny_skrivning_efter_restore_virker_og_filen_er_hel(store, tmp_path):
    _seed(store, 5)
    snapshot = tmp_path / "snap.db"
    store.export_snapshot(snapshot)
    store.restore_snapshot(snapshot)
    assert store.add_observation(O(99)) == "added"
    with sqlite3.connect(store.path) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_vedligeholdelse_der_ikke_kan_faas_giver_store_busy_frem_for_at_haenge(tmp_path):
    store = ContinuityStore(tmp_path / "c.db", clock=_clock, maintenance_timeout_s=0.3)
    snapshot = tmp_path / "snap.db"
    store.export_snapshot(snapshot)
    release = threading.Event()
    held = threading.Event()

    def long_reader():
        with store.reader():  # holder den delte lås
            held.set()
            release.wait(5)

    t = threading.Thread(target=long_reader)
    t.start()
    held.wait(2)
    started = time.monotonic()
    with pytest.raises(StoreBusy):
        store.restore_snapshot(snapshot)
    assert time.monotonic() - started < 3
    release.set()
    t.join()


def test_en_holdt_skrivning_giver_store_busy_efter_timeout_og_indtagelsen_gaar_i_koe(tmp_path):
    store = ContinuityStore(tmp_path / "c.db", clock=_clock, busy_timeout_s=0.2)
    registry = SourceRegistry()
    registry.register(SourceSpec(name="kilde", scope="shared"))
    ing = Ingestor(store, registry, clock=_clock)
    blocker = sqlite3.connect(tmp_path / "c.db", isolation_level=None)
    blocker.execute("BEGIN IMMEDIATE")  # en anden proces holder skrivelåsen
    try:
        with pytest.raises(StoreBusy):
            store.add_observation(O(1))
        result = ing.ingest({"source": "kilde", "dedupe_key": "x", "kind": "link.down", "subject": "s",
                            "occurred_at": "2026-12-28T08:00:00Z", "fields": {}})
        assert result == "unconfirmed" and ing.pending_count == 1 and ing.degraded is True
    finally:
        blocker.execute("ROLLBACK")
        blocker.close()
    assert ing.drain() == 1  # låsen er frigivet: køen tømmes
