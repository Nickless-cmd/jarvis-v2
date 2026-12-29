"""Continuity-v1 inkrement 2: R4 (scope), R5 (sletning og restore), R6 (fejl og forældelse).

R5 (spec §10): «Deleted source and restored older snapshot → Denied content cannot reappear in
memory, raw detail, summaries or new prompts.» Spec §7: «Apply deletion … to the archive,
indexes, summaries, pending handovers, delivery metadata and restore process … Prevent
resurrection through replay.»
"""
from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from core.services.continuity_projector import Projector
from core.services.continuity_records import Audience, Observation
from core.services.continuity_store import ContinuityStore
from core.services.continuity_views import authorized_view_current


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 28, 13, 0, tzinfo=UTC)

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def store(tmp_path, clock):
    return ContinuityStore(tmp_path / "c.db", clock=clock)


def O(kind, hhmm, key, *, source="watched_link", subject="watched_link", fields=None):
    ts = f"2026-12-28T{hhmm}:00Z"
    return Observation(source=source, source_generation=1, seq=None, dedupe_key=key, subject=subject,
                       scope="shared", kind=kind, occurred_at=ts, ingested_at=ts, fields=fields or {})


CHAT = Audience(owner_id="u1", workspace="w", mode="chat", destination="local")


def _seed(store):
    store.add_observation(O("link.down", "12:00", "k1", source="hemmelig-kilde", subject="hemmeligt-emne",
                            fields={"note": "hemmelig tekst"}))
    store.add_observation(O("link.down", "12:01", "k2", subject="aabent-emne"))
    p = Projector(store, clock=store._clock, partition="shared")
    assert p.refresh(holder="w") is not None
    return p


# ── R5: sletning ────────────────────────────────────────────────────────────

def test_sletning_fjerner_observationer_afledt_tilstand_raa_opslag_og_sammendrag(store):
    p = _seed(store)
    before = store.privacy_generation("u1")
    assert store.purge_source("hemmelig-kilde", reason="owner-delete") == 1

    assert [o.source for _, o in store.observations()] == ["watched_link"]            # rå opslag
    assert store.privacy_generation("u1") == before + 1                                  # rettigheder bumpet
    stale = authorized_view_current(store, "shared", CHAT)
    assert stale["status"] == "refresh_pending" and "hemmeligt-emne" not in repr(stale)
    assert store.current_revision("shared").values == {"purged": True}                  # sammendraget blanket

    assert p.refresh(holder="w") is not None                                             # afledt genberegnet
    view = authorized_view_current(store, "shared", CHAT)
    assert view["status"] == "ok" and {e["subject"] for e in view["episodes"]} == {"aabent-emne"}
    assert "hemmelig" not in repr(view)


def test_ogsaa_aeldre_revisioner_blankes(store):
    p = _seed(store)
    store.add_observation(O("link.up", "12:05", "k3", subject="aabent-emne"))
    p.refresh(holder="w")  # revision 2
    store.purge_source("hemmelig-kilde", reason="owner-delete")
    with sqlite3.connect(store.path) as conn:
        rows = conn.execute("SELECT revision, values_json, evidence_json FROM revisions ORDER BY revision").fetchall()
    assert [r[0] for r in rows] == [1, 2]
    assert all(r[1] == '{"purged": true}' and r[2] == "[]" for r in rows)


def test_en_tombstone_gemmer_kun_hash_og_kilde_aldrig_indhold(store):
    _seed(store)
    store.purge_source("hemmelig-kilde", reason="owner-delete")
    with sqlite3.connect(store.path) as conn:
        rows = conn.execute("SELECT * FROM tombstones").fetchall()
    assert len(rows) == 1
    flat = " ".join(str(c) for c in rows[0])
    assert "hemmelig tekst" not in flat and "hemmeligt-emne" not in flat and rows[0][0].startswith("obs_")


# ── R5: restore ─────────────────────────────────────────────────────────────

def test_en_aeldre_snapshot_genopliver_ikke_det_slettede(store, tmp_path):
    p = _seed(store)
    snapshot = tmp_path / "gammel.db"
    store.export_snapshot(snapshot)  # taget FØR sletningen: indeholder den hemmelige kilde
    store.purge_source("hemmelig-kilde", reason="owner-delete")
    assert p.refresh(holder="w") is not None
    generation = store.privacy_generation("u1")

    store.restore_snapshot(snapshot)

    assert [o.source for _, o in store.observations()] == ["watched_link"]               # rå opslag
    assert store.privacy_generation("u1") > generation                                    # aldrig baglæns
    assert authorized_view_current(store, "shared", CHAT)["status"] == "refresh_pending"  # forældet indtil genberegnet
    assert Projector(store, clock=store._clock, partition="shared").refresh(holder="w") is not None
    view = authorized_view_current(store, "shared", CHAT)
    assert "hemmeligt-emne" not in repr(view) and "hemmelig" not in repr(store.current_revision("shared").values)


def test_genafspilning_fra_en_backup_kan_ikke_indtage_de_tombstonede_noegler(store):
    _seed(store)
    victim = store.observations()[0][1]
    store.purge_source("hemmelig-kilde", reason="owner-delete")
    assert store.add_observation(victim) == "tombstoned"
    assert [o.source for _, o in store.observations()] == ["watched_link"]


def test_restore_lader_ikke_en_gammel_lease_eller_generation_genopstaa(store, clock, tmp_path):
    snapshot = tmp_path / "gammel.db"
    assert store.acquire_lease("shared", "a", ttl_s=60) == 1
    store.export_snapshot(snapshot)                   # leasen er generation 1 i snapshotten
    clock.advance(61)
    assert store.acquire_lease("shared", "b", ttl_s=60) == 2
    store.restore_snapshot(snapshot)
    # Den gamle skriver (generation 1) må ikke kunne publicere efter restore:
    from core.services.continuity_records import Revision
    rev = Revision(partition="shared", revision=1, effective_at="x", rule_version="t",
                   source_positions={}, values={}, evidence_ids=(), previous_revision=None)
    assert store.publish(rev, lease_generation=1, holder="a", privacy_owner="ALL",
                         privacy_generation=store.privacy_generation("ALL")) == "stale_writer"
    # Generationstælleren genbruges aldrig: uden bevaret lease-række ville snapshotten (a, g1)
    # give næste holder et GENBRUGT generation 2 i stedet for 3.
    clock.advance(200)
    assert store.acquire_lease("shared", "c", ttl_s=60) == 3


def test_sletning_af_en_ukendt_kilde_er_en_tom_operation_der_stadig_er_sikker(store):
    _seed(store)
    assert store.purge_source("findes-ikke", reason="x") == 0
    assert len(store.observations()) == 2
