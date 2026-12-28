"""Server-dedup for offline-koeen: reservation, replay, konflikt, karantaene."""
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


def test_ny_replay_og_pending(dedup_db):
    a = outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [])
    assert a["status"] == "ny"
    # Samme id mens foerste ikke er fuldfoert: ingen geneksekvering.
    assert outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [])["status"] == "pending"
    outbox_dedup.fuldfoer("bjorn", "outbox-1", "msg-1")
    replay = outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [])
    assert replay == {"status": "replay", "message_id": "msg-1"}


def test_andet_indhold_eller_session_er_konflikt(dedup_db):
    outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [])
    assert outbox_dedup.reserver("bjorn", "outbox-1", "s1", "andet", [])["status"] == "konflikt"
    assert outbox_dedup.reserver("bjorn", "outbox-1", "s2", "hej", [])["status"] == "konflikt"
    # Anden principal, samme id: isoleret.
    assert outbox_dedup.reserver("michelle", "outbox-1", "s1", "hej", [])["status"] == "ny"


def test_udloebet_vindue_er_karantaene_ikke_geneksekvering(dedup_db):
    start = datetime(2026, 12, 1, tzinfo=UTC)
    outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [], nu=start)
    outbox_dedup.fuldfoer("bjorn", "outbox-1", "msg-1")
    senere = start + timedelta(days=outbox_dedup.VINDUE_DAGE + 1)
    r = outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [], nu=senere)
    assert r["status"] == "karantaene"
