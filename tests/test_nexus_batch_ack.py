"""Tests for atomic batch-kvittering af Nexus-beskeder (`nexus_attention.noter_behandlet_batch`).

Verificerer DEL 1(c) og 1(d):
- Kvittering persisterer til det rigtige `state_store`-lager (`nexus_messages.json`, 0600)
  og ses i `nexus_inbox.status(...)`.
- `response_ref` gemmes i `record["response_refs"]` uden dubletter.
- Tom/ugyldig/ukendt/fremmed/uafsluttet besked-id afvises ATOMISK (nul halvkvittering).
- Skrivefejl i `_save` halvkvitterer ikke og udgiver ingen falske events.
- En allerede `processed` besked er idempotent (urørt timestamp, bevis og `response_refs`).
- Dokumenterer forskellen fra `nexus_ops_inbox.acknowledge` (`inbox.ack`), som kun sætter
  `acknowledged=True` og aldrig rører `processing_status` eller `response_refs`.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from typing import Any

import pytest

from core.runtime import db_inbox, state_store
from core.services import nexus_attention, nexus_inbox, nexus_ops_inbox


@pytest.fixture
def isolated_nexus(monkeypatch, tmp_path, ejeren_er_bjorn):
    """Isoleret SQLite-indbakke + rigtigt `state_store` + isoleret Nexus body-dir."""
    db_path = tmp_path / "test_inbox.db"

    @contextmanager
    def _connect():
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    import core.runtime.db_core as core_db

    monkeypatch.setattr(core_db, "connect", _connect)
    monkeypatch.setattr(db_inbox, "connect", _connect)
    monkeypatch.setattr(db_inbox, "_skema_klar", False)
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(nexus_inbox, "_root", lambda: tmp_path / "nexus" / "inbox")
    return tmp_path


def _mandate(principal_id: str, *caps: str) -> dict[str, Any]:
    return {
        "principal_id": principal_id,
        "role": "external_peer",
        "state": "active",
        "capabilities": frozenset(caps),
    }


def _post_inbound(principal: str, *, key: str, summary: str, mtype: str = "evidence") -> str:
    mandate = _mandate(principal, "message.propose", "collaboration.read")
    out = nexus_inbox.post_to_jarvis(
        mandate,
        message_type=mtype,
        summary=summary,
        body=f"Body for {summary}",
        idempotency_key=key,
        now=1_700_000_000.0,
    )
    assert out["status"] == "ok", out
    return str(out["message_id"])


def test_batch_kvittering_persisterer_og_gemmer_response_ref(isolated_nexus, monkeypatch) -> None:
    """Batch-kvittering sætter `processing_status=processed` og `response_refs` på disk."""
    events: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(nexus_inbox, "_publish", lambda kind, payload: events.append((kind, payload)))

    m1 = _post_inbound("external:codex", key="k1", summary="Worklog 1")
    m2 = _post_inbound("external:codex", key="k2", summary="Worklog 2", mtype="followup")
    m3 = _post_inbound("external:chatgpt", key="k3", summary="Worklog 3")
    events.clear()

    res = nexus_attention.noter_behandlet_batch(
        [m1, m2, m3],
        response_ref="nxm_kvittering_samlet_01",
        bevis="skimmet og samlet kvitteret",
    )

    assert res["status"] == "ok"
    assert res["torr_koersel"] is False
    assert res["response_ref"] == "nxm_kvittering_samlet_01"
    assert res["markeret"] == [m1, m2, m3]
    assert res["allerede_behandlet"] == []

    # Verificér rå fil på disk (0600) + frisk indlæsning via nexus_inbox._load()
    store_file = isolated_nexus / "state" / f"{nexus_inbox.STORE}.json"
    assert store_file.exists()
    assert (store_file.stat().st_mode & 0o777) == 0o600

    reloaded = nexus_inbox._load()
    for mid in (m1, m2, m3):
        row = reloaded[mid]
        assert row["processing_status"] == "processed"
        assert row["processed_at"]
        assert row["processed_evidence"] == "skimmet og samlet kvitteret"
        assert row["response_refs"] == ["nxm_kvittering_samlet_01"]
        assert nexus_attention.er_opmaerksomhedskraevende(row) is False

    # Afsenderens egen nexus_inbox.status() ser både processed og response_refs
    codex_status = nexus_inbox.status(_mandate("external:codex", "collaboration.read"), m1)
    assert codex_status["status"] == "ok"
    assert codex_status["processing_status"] == "processed"
    assert codex_status["response_refs"] == ["nxm_kvittering_samlet_01"]

    # Præcis ét event pr. markeret besked med response_ref
    assert len(events) == 3
    assert [p["message_id"] for k, p in events if k == "nexus.message_processed"] == [m1, m2, m3]
    assert all(p["response_ref"] == "nxm_kvittering_samlet_01" for _, p in events)


@pytest.mark.parametrize(
    ("bad_ids", "expected_code"),
    [
        ([], "empty_batch"),
        ("nxm_single_str", "invalid_input"),
        (None, "invalid_input"),
        ([""], "invalid_message_id"),
        (["   "], "invalid_message_id"),
        (["../etc/passwd"], "invalid_message_id"),
        (["nxm bad space"], "invalid_message_id"),
        ([123], "invalid_message_id"),
        ([None], "invalid_message_id"),
    ],
)
def test_tom_eller_ugyldig_besked_id_afvises(isolated_nexus, bad_ids, expected_code) -> None:
    """Tomme, ikke-strenge eller syntaktisk ugyldige besked-id'er afvises uden skrivning."""
    m1 = _post_inbound("external:codex", key="k-valid", summary="Gyldig besked")

    res = nexus_attention.noter_behandlet_batch(bad_ids, response_ref="nxm_ref")
    assert res["status"] == "error"
    assert res["code"] == expected_code
    assert res["markeret"] == []

    # Den gyldige besked er helt urørt
    assert nexus_inbox._load()[m1]["processing_status"] == "pending"
    assert nexus_inbox._load()[m1]["response_refs"] == []


@pytest.mark.parametrize("bad_ref", ["", "   ", None, 42, "ref\x00nul", "x" * 201])
def test_tom_eller_ugyldig_response_ref_afvises(isolated_nexus, bad_ref) -> None:
    """En batch-kvittering uden gyldig `response_ref` afvises før skrivning."""
    m1 = _post_inbound("external:codex", key="k-ref", summary="Kræver ref")

    res = nexus_attention.noter_behandlet_batch([m1], response_ref=bad_ref)
    assert res["status"] == "error"
    assert res["code"] == "invalid_response_ref"
    assert nexus_inbox._load()[m1]["processing_status"] == "pending"


def test_blandet_batch_med_ukendt_id_afvises_atomisk(isolated_nexus, monkeypatch) -> None:
    """Hvis bare ét id i batchen ikke findes, må INGEN af de gyldige halvkvitteres."""
    events: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(nexus_inbox, "_publish", lambda kind, payload: events.append((kind, payload)))

    m1 = _post_inbound("external:codex", key="k-ok-1", summary="Gyldig 1")
    m2 = _post_inbound("external:codex", key="k-ok-2", summary="Gyldig 2")
    events.clear()

    res = nexus_attention.noter_behandlet_batch(
        [m1, "nxm_findes_ikke_999", m2],
        response_ref="nxm_ref_atomisk",
    )

    assert res["status"] == "error"
    assert res["code"] == "invalid_batch"
    assert res["ukendte"] == ["nxm_findes_ikke_999"]
    assert res["markeret"] == []
    assert events == []

    data = nexus_inbox._load()
    assert data[m1]["processing_status"] == "pending"
    assert data[m1]["response_refs"] == []
    assert data[m2]["processing_status"] == "pending"
    assert data[m2]["response_refs"] == []


def test_blandet_batch_med_tom_streng_afvises_atomisk(isolated_nexus) -> None:
    """Et tomt id midt i en batch med gyldige id'er afviser hele batchen uden halvkvittering."""
    m1 = _post_inbound("external:codex", key="k-mix-empty", summary="Gyldig")

    res = nexus_attention.noter_behandlet_batch([m1, ""], response_ref="nxm_ref")
    assert res["status"] == "error"
    assert res["code"] == "invalid_message_id"
    assert res["ugyldige"] == [""]
    assert nexus_inbox._load()[m1]["processing_status"] == "pending"


def test_fremmed_eller_uafsluttet_besked_afvises_atomisk(isolated_nexus) -> None:
    """Peer-to-peer / Jarvis-afsendte og UNFINISHED poster afviser hele batchen atomisk."""
    m1 = _post_inbound("external:codex", key="k-jarvis-1", summary="Til Jarvis")
    out_sent = nexus_inbox.post_to_principal(
        recipient="external:codex",
        message_type="answer",
        summary="Fra Jarvis til Codex",
        body="svar",
        idempotency_key="k-out-1",
    )
    assert out_sent["status"] == "ok"
    m_foreign = out_sent["message_id"]

    res_foreign = nexus_attention.noter_behandlet_batch([m1, m_foreign], response_ref="nxm_ref")
    assert res_foreign["status"] == "error"
    assert res_foreign["code"] == "invalid_batch"
    assert res_foreign["ikke_til_jarvis"] == [m_foreign]
    assert nexus_inbox._load()[m1]["processing_status"] == "pending"

    # Indsæt en `registering` post direkte i test-lageret
    data = nexus_inbox._load()
    data["nxm_unfinished"] = {
        "message_id": "nxm_unfinished",
        "sender_principal": "external:codex",
        "recipient_principal": "jarvis",
        "recipient_principals": ["jarvis"],
        "processing_status": "registering",
        "response_refs": [],
    }
    nexus_inbox._save(data)

    res_unf = nexus_attention.noter_behandlet_batch([m1, "nxm_unfinished"], response_ref="nxm_ref")
    assert res_unf["status"] == "error"
    assert res_unf["code"] == "invalid_batch"
    assert res_unf["uafsluttede"] == ["nxm_unfinished"]
    assert nexus_inbox._load()[m1]["processing_status"] == "pending"


def test_skrivefejl_halvkvitterer_ikke(isolated_nexus, monkeypatch) -> None:
    """Fejler `nexus_inbox._save`, forbliver disken uændret og intet event udgives."""
    events: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(nexus_inbox, "_publish", lambda kind, payload: events.append((kind, payload)))

    m1 = _post_inbound("external:codex", key="k-disk-1", summary="Besked 1")
    m2 = _post_inbound("external:codex", key="k-disk-2", summary="Besked 2")
    events.clear()

    def _boom(_data: dict[str, Any]) -> None:
        raise state_store.PrivateStoreError("simuleret diskfejl")

    monkeypatch.setattr(nexus_inbox, "_save", _boom)

    res = nexus_attention.noter_behandlet_batch([m1, m2], response_ref="nxm_ref_fejl")
    assert res["status"] == "error"
    assert res["code"] == "persist_failed"
    assert res["markeret"] == []
    assert events == []

    # Disktilstanden er 100 % urørt
    reloaded = nexus_inbox._load()
    assert reloaded[m1]["processing_status"] == "pending"
    assert reloaded[m1]["response_refs"] == []
    assert reloaded[m2]["processing_status"] == "pending"
    assert reloaded[m2]["response_refs"] == []


def test_allerede_processed_besked_er_idempotent(isolated_nexus, monkeypatch) -> None:
    """Gentagen kørsel på allerede behandlede poster ændrer intet og duplikerer intet."""
    events: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(nexus_inbox, "_publish", lambda kind, payload: events.append((kind, payload)))

    m1 = _post_inbound("external:codex", key="k-idem-1", summary="Idempotent 1")
    m2 = _post_inbound("external:codex", key="k-idem-2", summary="Idempotent 2")
    events.clear()

    # 1. kørsel (inkl. duplikeret id i samme kald)
    first = nexus_attention.noter_behandlet_batch([m1, m1], response_ref="nxm_ref_1", bevis="første kørsel")
    assert first["status"] == "ok"
    assert first["markeret"] == [m1]
    assert first["allerede_behandlet"] == []
    assert len(events) == 1

    snapshot_m1 = dict(nexus_inbox._load()[m1])
    assert snapshot_m1["processing_status"] == "processed"
    assert snapshot_m1["response_refs"] == ["nxm_ref_1"]

    # 2. kørsel på præcis samme besked: rent idempotent, ingen skrivning, intet nyt event
    save_calls = 0
    real_save = nexus_inbox._save

    def _counting_save(d: dict[str, Any]) -> None:
        nonlocal save_calls
        save_calls += 1
        real_save(d)

    monkeypatch.setattr(nexus_inbox, "_save", _counting_save)
    events.clear()

    second = nexus_attention.noter_behandlet_batch([m1], response_ref="nxm_ref_1")
    assert second["status"] == "ok"
    assert second["markeret"] == []
    assert second["allerede_behandlet"] == [m1]
    assert save_calls == 0
    assert events == []
    assert nexus_inbox._load()[m1] == snapshot_m1

    # 3. blandet batch: m1 allerede processed (urørt!), m2 stadig pending (markeres med ny ref)
    third = nexus_attention.noter_behandlet_batch([m1, m2], response_ref="nxm_ref_2")
    assert third["status"] == "ok"
    assert third["markeret"] == [m2]
    assert third["allerede_behandlet"] == [m1]
    assert save_calls == 1
    assert [p["message_id"] for _, p in events] == [m2]

    reloaded = nexus_inbox._load()
    assert reloaded[m1] == snapshot_m1  # original processed_at, bevis og response_refs bevaret
    assert reloaded[m2]["processing_status"] == "processed"
    assert reloaded[m2]["response_refs"] == ["nxm_ref_2"]


def test_torr_koersel_validerer_og_skriver_intet(isolated_nexus) -> None:
    """`torr_koersel=True` forudsiger batchen uden at mutere lageret."""
    m1 = _post_inbound("external:codex", key="k-dry-1", summary="Dry 1")
    m2 = _post_inbound("external:codex", key="k-dry-2", summary="Dry 2")
    assert nexus_attention.noter_behandlet(m1, bevis="lukket før", response_ref="nxm_old") is True

    store_file = isolated_nexus / "state" / f"{nexus_inbox.STORE}.json"
    before = store_file.read_text(encoding="utf-8")

    dry = nexus_attention.noter_behandlet_batch([m1, m2], response_ref="nxm_dry", torr_koersel=True)
    assert dry["status"] == "ok"
    assert dry["torr_koersel"] is True
    assert dry["markeret"] == []
    assert dry["vil_markere"] == [m2]
    assert dry["allerede_behandlet"] == [m1]
    assert store_file.read_text(encoding="utf-8") == before


def test_rum_besked_til_jarvis_kan_batch_kvitteres(isolated_nexus) -> None:
    """Rum-beskeder med `jarvis` i `recipient_principals` kan også batch-kvitteres."""
    data = nexus_inbox._load()
    data["nxm_room_1"] = {
        "message_id": "nxm_room_1",
        "sender_principal": "external:codex",
        "recipient_principal": "room:rm_test",
        "recipient_principals": ["jarvis", "external:chatgpt"],
        "room_id": "rm_test",
        "processing_status": "pending",
        "response_refs": [],
    }
    nexus_inbox._save(data)

    res = nexus_attention.noter_behandlet_batch(["nxm_room_1"], response_ref="nxm_room_reply")
    assert res["status"] == "ok"
    assert res["markeret"] == ["nxm_room_1"]
    row = nexus_inbox._load()["nxm_room_1"]
    assert row["processing_status"] == "processed"
    assert row["response_refs"] == ["nxm_room_reply"]


def test_inbox_ack_saetter_ikke_processing_status_eller_response_refs(isolated_nexus) -> None:
    """Verificerer DEL 1(b): `nexus_ops_inbox.acknowledge` (`inbox.ack`) ændrer IKKE `processing_status`."""
    m1 = _post_inbound("external:codex", key="k-ack-diff", summary="Kun ack vs processed")
    jarvis_mandate = _mandate("jarvis", "nexus.inbox.ack")

    ack = nexus_ops_inbox.acknowledge(jarvis_mandate, {"message_id": m1, "note": "set"})
    assert ack["status"] == "ok"
    assert ack["acknowledged"] is True

    row = nexus_inbox._load()[m1]
    assert row["acknowledged"] is True
    assert row["processing_status"] == "pending"
    assert row["response_refs"] == []
