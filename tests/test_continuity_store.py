"""Continuity-v1 inkrement 2, Task 1: lageret.

Én logisk hændelse pr. kildeidentitet; modstridende dubletter markeres frem for at
blive overskrevet; en tombstoned nøgle kan ikke indtages igen (R5).
"""
from __future__ import annotations

from datetime import UTC, datetime

import pytest

from core.services.continuity_records import Observation
from core.services.continuity_store import ContinuityStore


def _clock():
    return datetime(2026, 12, 28, 8, 0, tzinfo=UTC)


@pytest.fixture
def store(tmp_path):
    return ContinuityStore(tmp_path / "continuity.db", clock=_clock)


def _obs(**over):
    base = dict(
        source="watched_link", source_generation=1, seq=1, dedupe_key="e12",
        subject="watched_link", scope="shared", kind="link.down",
        occurred_at="2026-12-28T08:12:00Z", ingested_at="2026-12-28T08:12:01Z", fields={},
    )
    base.update(over)
    return Observation(**base)


def test_samme_noegle_to_gange_er_added_saa_duplicate(store):
    assert store.add_observation(_obs()) == "added"
    assert store.add_observation(_obs()) == "duplicate"
    assert len(store.observations()) == 1


def test_samme_noegle_med_andet_indhold_er_conflict_og_den_foerste_staar(store):
    store.add_observation(_obs(fields={"status": "502"}))
    assert store.add_observation(_obs(fields={"status": "200"})) == "conflict"
    (_, kept), = store.observations()
    assert kept.fields == {"status": "502"}


def test_observationer_returneres_i_indtagelsesraekkefoelge(store):
    for i in (3, 1, 2):
        store.add_observation(_obs(dedupe_key=f"e{i}", seq=i))
    rows = store.observations()
    assert [o.dedupe_key for _, o in rows] == ["e3", "e1", "e2"]
    assert [i for i, _ in rows] == sorted(i for i, _ in rows)
    assert [o.dedupe_key for _, o in store.observations(since_ingest_id=rows[0][0])] == ["e1", "e2"]


def test_tombstoned_noegle_indtages_ikke(store):
    obs = _obs()
    store.tombstone(obs.obs_id, source=obs.source, reason="owner-delete")
    assert store.add_observation(obs) == "tombstoned"
    assert store.observations() == []


def test_roundtrip_bevarer_alle_felter(store):
    obs = _obs(fields={"a": "1"}, evidence_ref="ev:12", retention_class="short", time_uncertain=True)
    store.add_observation(obs)
    (_, back), = store.observations()
    assert back == obs


def test_privacy_generation_starter_paa_nul_og_kan_bumpes(store):
    assert store.privacy_generation("u1") == 0
    store.bump_privacy_generation("u1")
    store.bump_privacy_generation("*")  # global: rammer alle
    assert store.privacy_generation("u1") == 2
    assert store.privacy_generation("u2") == 1


def test_lageret_overlever_genaabning(tmp_path):
    path = tmp_path / "continuity.db"
    ContinuityStore(path, clock=_clock).add_observation(_obs())
    assert len(ContinuityStore(path, clock=_clock).observations()) == 1
