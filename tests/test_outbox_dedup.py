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


def test_pending_til_accepter_uden_besked_giver_aldrig_replay(dedup_db):
    # Codex-modproeve: direkte pending -> accepter(run_id=r3) uden
    # registrer_besked gav replay med tomt message_id.
    outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [])
    assert outbox_dedup.accepter("bjorn", "outbox-1", run_id="r3") is False
    r = outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [])
    assert r["status"] == "pending" and r["message_id"] == ""
    # Besked-id atomisk med overgangen er derimod komplet bevis.
    assert outbox_dedup.accepter(
        "bjorn", "outbox-1", run_id="r3", message_id="msg-1") is True
    replay = outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [])
    assert replay["status"] == "replay" and replay["message_id"] == "msg-1"
    assert replay["run_id"] == "r3" and replay["outcome"] == "started"


def test_inkonsistente_accepterede_og_terminale_er_ukendt(dedup_db):
    # Kun komplet konsistente kombinationer maa overgaa.
    outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [])
    outbox_dedup.registrer_besked("bjorn", "outbox-1", "msg-1")
    for run_id, outcome in [
        ("", "started"), ("", "attached"), ("skipped", "started"),
        ("run-1", "legacy_stream_started"), ("run-1", "ukendt"),
        ("", ""), (" run-1", "started"),
    ]:
        assert outbox_dedup.accepter(
            "bjorn", "outbox-1", run_id=run_id, outcome=outcome) is False
    for outcome in ["started", "reply_skipped:", "ukendt", ""]:
        assert outbox_dedup.terminal_uden_run(
            "bjorn", "outbox-1", outcome) is False
    r = outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [])
    assert r["status"] == "ukendt" and r["state"] == "appended"


def test_inkonsistent_raekke_i_db_genudstedes_ikke_som_replay(dedup_db):
    # Gammel/beskadiget raekke: accepted uden gyldigt bevis (fx den gamle
    # legacy_stream_started-accept ved iterator-oprettelse).
    outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [])
    outbox_dedup.registrer_besked("bjorn", "outbox-1", "msg-1")
    with db_core.connect() as conn:
        conn.execute(
            "UPDATE client_message_dedup SET state='accepted', run_id='',"
            " outcome='legacy_stream_started' WHERE client_message_id='outbox-1'")
    db_core.close_pooled_connection()
    r = outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [])
    assert r["status"] == "ukendt" and r["retryable"]


def test_legacy_accept_foerst_ved_foerste_frame(dedup_db):
    import asyncio

    outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [])
    outbox_dedup.registrer_besked("bjorn", "outbox-1", "msg-1")

    async def kilde():
        yield ('event: run\ndata: {"type": "run", "run_id": "run-1",'
               ' "status": "started"}\n\n')
        yield "frame-2"

    async def koer():
        # Iteratoren er oprettet, men ikke itereret: intet arbejde bevist.
        it = outbox_dedup.accepter_ved_foerste_frame(
            kilde(), "bjorn", "outbox-1", message_id="msg-1")
        db_core.close_pooled_connection()
        r = outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [])
        assert r["status"] == "ukendt" and r["state"] == "appended"
        frames = [f async for f in it]
        assert frames[0].startswith("event: run") and frames[1] == "frame-2"

    asyncio.run(koer())
    db_core.close_pooled_connection()
    replay = outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [])
    assert replay["status"] == "replay" and replay["state"] == "accepted"
    assert replay["outcome"] == "legacy_first_frame"
    assert replay["message_id"] == "msg-1" and replay["run_id"] == ""


def test_legacy_tom_eller_fejlende_iterator_accepterer_aldrig(dedup_db):
    import asyncio

    async def tom():
        if False:
            yield "aldrig"

    async def fejl():
        raise RuntimeError("doede foer foerste frame")
        yield "aldrig"  # pragma: no cover

    for navn, fabrik in [("tom", tom), ("fejl", fejl)]:
        outbox_dedup.reserver("bjorn", navn, "s1", "hej", [])
        outbox_dedup.registrer_besked("bjorn", navn, "msg-1")

        async def koer(fabrik=fabrik, navn=navn):
            it = outbox_dedup.accepter_ved_foerste_frame(
                fabrik(), "bjorn", navn, message_id="msg-1")
            try:
                return [f async for f in it]
            except RuntimeError:
                return []

        assert asyncio.run(koer()) == []
        r = outbox_dedup.reserver("bjorn", navn, "s1", "hej", [])
        assert r["status"] == "ukendt" and r["state"] == "appended"


def test_legacy_error_done_failed_foer_start_accepterer_aldrig(dedup_db):
    # Codex-modproeve PR #66 abe6ba966: modelafvisning foer noget run
    # giver error -> done/failed. Det er ikke arbejdsstart, saa posten
    # forbliver ukendt — ingen replay, ingen mobilkvittering.
    import asyncio

    async def afvist():
        yield ('event: error\ndata: {"type": "error",'
               ' "error": "ukendt model"}\n\n')
        yield 'event: done\ndata: {"type": "done", "status": "failed"}\n\n'

    outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [])
    outbox_dedup.registrer_besked("bjorn", "outbox-1", "msg-1")
    frames = asyncio.run(_saml(outbox_dedup.accepter_ved_foerste_frame(
        afvist(), "bjorn", "outbox-1", message_id="msg-1")))
    assert len(frames) == 2
    db_core.close_pooled_connection()
    r = outbox_dedup.reserver("bjorn", "outbox-1", "s1", "hej", [])
    assert r["status"] == "ukendt" and r["state"] == "appended"
    assert r["outcome"] == "" and r["run_id"] == ""


def test_legacy_positivt_startbevis_varianter(dedup_db):
    # Positiv kontrol: research_started accepterer; run/started med
    # forkert run-id mod verificeret binding accepterer ikke, men den
    # rigtige frame bagefter goer.
    import asyncio

    async def research():
        yield ('event: research_started\ndata: '
               '{"research_run_id": "res-1", "tier": "inline"}\n\n')

    async def forkert_saa_rigtig():
        yield ('event: run\ndata: {"type": "run", "run_id": "anden",'
               ' "status": "started"}\n\n')
        yield ('event: run\ndata: {"type": "run", "run_id": "run-9",'
               ' "status": "started"}\n\n')

    outbox_dedup.reserver("bjorn", "res", "s1", "hej", [])
    outbox_dedup.registrer_besked("bjorn", "res", "msg-1")
    asyncio.run(_saml(outbox_dedup.accepter_ved_foerste_frame(
        research(), "bjorn", "res", message_id="msg-1")))
    r = outbox_dedup.reserver("bjorn", "res", "s1", "hej", [])
    assert r["status"] == "replay" and r["outcome"] == "legacy_first_frame"

    outbox_dedup.reserver("bjorn", "bind", "s1", "hej", [])
    outbox_dedup.registrer_besked("bjorn", "bind", "msg-2")
    asyncio.run(_saml(outbox_dedup.accepter_ved_foerste_frame(
        forkert_saa_rigtig(), "bjorn", "bind",
        run_id="run-9", message_id="msg-2")))
    r = outbox_dedup.reserver("bjorn", "bind", "s1", "hej", [])
    assert r["status"] == "replay" and r["run_id"] == "run-9"


def test_reply_skipped_grund_er_ascii_som_mobilen(dedup_db):
    outbox_dedup.reserver("bjorn", "outbox-1", "s1", "tak", [])
    outbox_dedup.registrer_besked("bjorn", "outbox-1", "msg-1")
    assert outbox_dedup.terminal_uden_run(
        "bjorn", "outbox-1", "reply_skipped:tak\u00f8") is False
    r = outbox_dedup.reserver("bjorn", "outbox-1", "s1", "tak", [])
    assert r["status"] == "ukendt"


async def _saml(iterator):
    return [f async for f in iterator]
