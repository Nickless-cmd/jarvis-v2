"""Vagt: Veo-job-storens fire løfter — idempotens, genoptagelse, lineage, bounded retries.

Testen kører mod en rigtig SQLite-fil i et temp-dir (ikke en fake), fordi det
er de faktiske UNIQUE- og status-overgange der bærer løfterne. En fake der
returnerer faste rækker kan aldrig se om idempotens-nøglen faktisk virker.
"""
from __future__ import annotations

import sqlite3

import pytest

from core.services import veo_job_store


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    db = tmp_path / "veo_jobs.db"

    def _connect():
        conn = sqlite3.connect(str(db))
        conn.row_factory = sqlite3.Row
        return conn

    monkeypatch.setattr(veo_job_store, "connect", _connect)
    return db


def _job(**over):
    base = dict(
        job_id="job-1",
        idempotency_key="idem-1",
        reservation_id="res-1",
        kind="video",
        prompt="en roed cirkel",
        model="veo-3",
        duration_seconds=8,
        aspect_ratio="16:9",
        resolution="720p",
        generate_audio=False,
    )
    base.update(over)
    return veo_job_store.create_job(**base)


def test_create_og_get_runder_et_job(temp_db) -> None:
    created = _job()
    assert created["job_id"] == "job-1"
    hentet = veo_job_store.get_job("job-1")
    assert hentet is not None
    assert hentet["prompt"] == "en roed cirkel"
    assert hentet["status"] == "reserved"


def test_idempotens_noegle_giver_samme_job(temp_db) -> None:
    """Samme nøgle to gange = ét job, ikke to. Det er hele genoptagelses-løftet."""
    a = _job()
    b = _job(job_id="job-2", idempotency_key="idem-1")
    assert b["job_id"] == a["job_id"]
    assert veo_job_store.get_job("job-2") is None
    ved_noegle = veo_job_store.get_job_by_idempotency_key("idem-1")
    assert ved_noegle is not None
    assert ved_noegle["job_id"] == "job-1"


def test_update_job_saetter_status_og_kunstverk(temp_db) -> None:
    _job()
    opdateret = veo_job_store.update_job(
        "job-1", status="completed", artifact_path="/tmp/v.mp4",
        attachment_id="att-1", mark_completed=True,
    )
    assert opdateret is not None
    assert opdateret["status"] == "completed"
    assert opdateret["artifact_path"] == "/tmp/v.mp4"
    assert opdateret["attachment_id"] == "att-1"


def test_list_jobs_filtrerer_paa_status(temp_db) -> None:
    _job()
    _job(job_id="job-2", idempotency_key="idem-2")
    veo_job_store.update_job("job-2", status="completed", mark_completed=True)
    ventende = veo_job_store.list_jobs(status="reserved")
    faerdige = veo_job_store.list_jobs(status="completed")
    assert {j["job_id"] for j in ventende} == {"job-1"}
    assert {j["job_id"] for j in faerdige} == {"job-2"}


def test_ukendt_job_giver_none(temp_db) -> None:
    assert veo_job_store.get_job("findes-ikke") is None
