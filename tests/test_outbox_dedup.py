"""Server-dedup for offline-koeen: reservation, replay, konflikt, karantaene.

Codex-review PR #66: append alene er ikke en kvittering. Replay kraever
accepteret arbejde (run-kobling) eller proven terminal uden run; appended
uden arbejde er et ukendt, retryable udfald — aldrig replay, aldrig
geneksekvering. Bilag er ordnede, controls indgaar i den versionerede hash.
"""
from datetime import UTC, datetime, timedelta

import pytest

from core.runtime import db_core
from core.services import outbox_dedup


@pytest.fixture()
def dedup_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db_core, "DB_PATH", tmp_path / "dedup.db")
    db_core.close_pooled_connection()
    yield
    db_core.close_pooled_connection()


def test_ny_pending_ukendt_og_replay_foerst_efter_accepteret_arbejde(dedup_db):
    a = outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [])
    assert a["status"] == "ny"
    # Samme id mens foerste ikke er fuldfoert: ingen geneksekvering.
    p = outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [])
    assert p["status"] == "pending" and p["code"] == "dedup_pending" and p["retryable"]
    # Append alene kvitterer IKKE (crash mellem append og run-bestilling).
    outbox_dedup.registrer_besked("bjorn", "outbox-1", "msg-1")
    u = outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [])
    assert u["status"] == "ukendt" and u["code"] == "dedup_unknown_outcome" and u["retryable"]
    assert u["message_id"] == "msg-1"
    # Holdbar run-kobling: nu er replay den oprindelige kvittering.
    outbox_dedup.accepter("bjorn", "outbox-1", run_id="run-1", outcome="started")
    replay = outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [])
    assert replay["status"] == "replay" and replay["message_id"] == "msg-1"
    assert replay["run_id"] == "run-1" and replay["state"] == "accepted"
    assert not replay["retryable"]


def test_terminal_uden_run_er_replay(dedup_db):
    outbox_dedup.reserver("bjorn", "outbox-1", "s1", "tak", [])
    outbox_dedup.registrer_besked("bjorn", "outbox-1", "msg-1")
    outbox_dedup.terminal_uden_run("bjorn", "outbox-1", "reply_skipped:ack")
    replay = outbox_dedup.reserver("bjorn", "outbox-1", "s1", "tak", [])
    assert replay["status"] == "replay" and replay["state"] == "terminal"
    assert replay["outcome"] == "reply_skipped:ack" and replay["run_id"] == ""


def test_genaabnet_db_bevarer_tilstand(dedup_db):
    # SQLite genaaabnet efter reservation/append: tilstanden overlever,
    # og appended bliver ikke til replay af sig selv.
    outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [])
    outbox_dedup.registrer_besked("bjorn", "outbox-1", "msg-1")
    db_core.close_pooled_connection()
    r = outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [])
    assert r["status"] == "ukendt"
    outbox_dedup.accepter("bjorn", "outbox-1", run_id="run-1")
    db_core.close_pooled_connection()
    assert outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [])["status"] == "replay"


def test_andet_indhold_eller_session_er_konflikt(dedup_db):
    outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [])
    k = outbox_dedup.reserver("bjorn", "outbox-1", "s1", "andet", [])
    assert k["status"] == "konflikt" and k["code"] == "dedup_conflict" and not k["retryable"]
    assert outbox_dedup.reserver("bjorn", "outbox-1", "s2", "hej", [])["status"] == "konflikt"
    # Anden principal, samme id: isoleret.
    assert outbox_dedup.reserver("michelle", "outbox-1", "s1", "hej", [])["status"] == "ny"


def test_ombyttede_bilag_og_andre_controls_er_konflikt(dedup_db):
    outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", ["a", "b"],
                          controls={"mode": "chat", "approval_mode": "ask"})
    # [a,b] -> [b,a] gav replay foer; ordnede bilag goer det til konflikt.
    assert outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", ["b", "a"],
                                 controls={"mode": "chat", "approval_mode": "ask"})["status"] == "konflikt"
    # Samme tekst, anden semantisk control: konflikt, ikke replay.
    assert outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", ["a", "b"],
                                 controls={"mode": "code", "approval_mode": "ask"})["status"] == "konflikt"
    assert outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", ["a", "b"],
                                 controls={"mode": "chat", "approval_mode": "trust"})["status"] == "konflikt"
    # Praecis samme handling: stadig pending (ikke ny, ikke konflikt).
    assert outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", ["a", "b"],
                                 controls={"mode": "chat", "approval_mode": "ask"})["status"] == "pending"


def test_udloebet_vindue_er_karantaene_ikke_geneksekvering(dedup_db):
    start = datetime(2026, 12, 1, tzinfo=UTC)
    outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [], nu=start)
    outbox_dedup.registrer_besked("bjorn", "outbox-1", "msg-1")
    outbox_dedup.accepter("bjorn", "outbox-1", run_id="run-1")
    senere = start + timedelta(days=outbox_dedup.VINDUE_DAGE + 1)
    r = outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [], nu=senere)
    assert r["status"] == "karantaene" and r["code"] == "dedup_expired" and not r["retryable"]
