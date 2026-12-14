"""E2E: klientens udfald gennem den faktiske rute til en durable ledger-tilstand.

MN-EIU §12 markerer to ting som «code-verified, not exercised live»: cancellation
og et klient-rapporteret ``unknown_outcome``/``partial`` gennem den kørende
endpoint. Denne fil lukker det hul.

Kæden der måles, i den rækkefølge produktionen bruger den::

    reserver → noter_dispatch → (klienten kører) → POST /chat/tool_results
    → broker.resolve(kind) → noter_ukendt_udfald → operation_tilstand
    → næste reserver af samme operation afvises

Intet led er mocket: ruten er ``chat_tool_results``, brokeren er den rigtige
``local_tool_broker``, og ledgeren skriver til den isolerede test-DB som resten
af suiten (conftest's prod-DB-shield). Det er forskellen mellem «koden ser rigtig
ud» og «kæden gør det».
"""
from __future__ import annotations

import asyncio
import uuid

import pytest

from apps.api.jarvis_api.routes.chat_stream_v2 import (
    _ToolResultItem,
    _ToolResultsBody,
    chat_tool_results,
)
from core.services import execution_budget as eb
from core.services import local_tool_broker as broker


@pytest.fixture(autouse=True)
def _ren_broker():
    """Brokerens ventende kald er proces-globale — ryd dem, så naboer ikke lækker ind."""
    broker._pending.clear()
    yield
    broker._pending.clear()


@pytest.fixture()
def kæde(monkeypatch):
    """En frisk kørsel med egen run_id, session og åben budget-runde.

    ``run_id`` er unikt pr. instans: ledgeren er nøglet på ``(run_id, round_key)``,
    så et fast id ville arve en anden tests forbrug.
    """
    uid = uuid.uuid4().hex[:8]
    run_id = f"visible-e2e-{uid}"
    sid = f"sess-e2e-{uid}"
    rk = f"{run_id}:round:0"
    g = eb.Graenser(max_dispatched=10, max_concurrent=5, max_attempts=3, max_seconds=0.0)
    monkeypatch.setattr(eb, "haarde_graenser", lambda: g)
    eb.aabn_runde(run_id, rk, bestilt=2)
    return {"run_id": run_id, "sid": sid, "rk": rk}


def _annoncer(kæde: dict, cid: str, *, operation_key: str, effect_class: str) -> None:
    """Reservér, notér dispatch og annoncér til klienten — produktionens rækkefølge."""
    assert eb.reserver(
        kæde["run_id"], kæde["rk"], cid,
        operation_key=operation_key, effect_class=effect_class,
    ) is True
    assert eb.noter_dispatch(kæde["run_id"], kæde["rk"], cid) is True
    broker.register(cid, session_id=kæde["sid"], name=operation_key)


def _raekke(run_id: str, cid: str) -> tuple[int, int, str]:
    """Læs ledger-rækken direkte: ``operation_tilstand`` udleder, denne måler."""
    from core.runtime import db_core

    conn = db_core.connect()
    try:
        row = conn.execute(
            "SELECT dispatched, settled, outcome_state FROM execution_budget_calls "
            "WHERE run_id = ? AND call_id = ?",
            (run_id, cid),
        ).fetchone()
    finally:
        conn.close()
    assert row is not None, f"ledger-rækken for {cid} findes ikke"
    return int(row[0]), int(row[1]), str(row[2])


def test_klientens_unknown_outcome_bliver_durabel_og_blokerer_retry(kæde):
    """Klienten rapporterer et ukendt udfald gennem ruten — og retry stoppes.

    Det er den vigtigste af de fire tilstande: en mutation hvis virkning vi ikke
    kender må ikke automatisk gentages oven på en mulig sideeffekt.
    """
    run_id, sid, rk = kæde["run_id"], kæde["sid"], kæde["rk"]
    cid, op = "call_edit_1", "op:edit:/tmp/fil"
    eff = eb.effektklasse("edit", {"path": "/tmp/fil"})
    assert not eb.er_laesende(eff), f"forudsætning: edit skal være en mutation, fik {eff!r}"

    _annoncer(kæde, cid, operation_key=op, effect_class=eff)

    # Klienten svarer gennem den faktiske rute — ikke et direkte broker-kald.
    ud = asyncio.run(chat_tool_results(_ToolResultsBody(
        session_id=sid,
        results=[_ToolResultItem(call_id=cid, content="", is_error=False,
                                 kind="unknown_outcome")],
    )))
    assert ud["resolved"] == 1
    assert ud["total"] == 1

    _, _, kind = broker.wait(cid, timeout=0.5)
    assert kind == "unknown_outcome", "brokeren skal bære klientens kind videre"

    assert eb.noter_ukendt_udfald(
        run_id, rk, cid,
        grund="klienten kunne ikke afgøre om mutationen blev gennemført",
        tilstand="unknown_outcome",
    ) is True

    t = eb.operation_tilstand(run_id, operation_key=op)
    assert t["outcome_state"] == "unknown_outcome"
    assert t["uafklaret_ukendt"] is True
    assert t["uafklaret_call_id"] == cid
    assert _raekke(run_id, cid) == (1, 0, "unknown_outcome"), (
        "et ukendt udfald skal stå som dispatched=1, settled=0 — ikke afregnet"
    )

    # Retry på samme logiske operation med et NYT call_id må ikke slippe igennem.
    assert eb.reserver(
        run_id, rk, "call_edit_2", operation_key=op, effect_class=eff,
    ) is False, "en uafklaret mutation må ikke gen-dispatches automatisk"

    # Kontrakten er ikke «ny effektklasse redder retry»: den OPRINDELIGE række
    # afgør. En mutation der stod som ukendt kan ikke omdøbes til læsning.
    assert eb.reserver(
        run_id, rk, "call_read_1", operation_key=op, effect_class="read_only",
    ) is False, "en ukendt mutation må ikke omdøbes til læsning for at slippe igennem"

    # Men en operation der ORIGINALT var beviseligt read_only må gentages:
    # begge rækker er læsende, så der er ingen mulig sideeffekt at gentage over.
    op_read = "op:read:/tmp/fil"
    assert eb.reserver(run_id, rk, "call_read_2", operation_key=op_read,
                       effect_class="read_only") is True
    assert eb.noter_dispatch(run_id, rk, "call_read_2") is True
    assert eb.noter_ukendt_udfald(run_id, rk, "call_read_2", grund="timeout",
                                  tilstand="unknown_outcome") is True
    assert eb.reserver(run_id, rk, "call_read_3", operation_key=op_read,
                       effect_class="read_only") is True, \
        "en beviseligt sideeffektfri læsning må gentages"

    # En idempotensnøgle er IKKE i sig selv et bevis (8/12-2026). Beviset er at
    # den UDFØRENDE tjeneste selv håndhæver nøglen, så et retry returnerer samme
    # resultat i stedet for at udføre virkningen igen. En filskrivning håndhæver
    # intet: samme nøgle må derfor IKKE åbne den.
    op_idem = "op:edit:/tmp/fil2"
    assert eb.reserver(run_id, rk, "call_edit_3", operation_key=op_idem,
                       effect_class="write", idempotency_key="idem-1") is True
    assert eb.noter_dispatch(run_id, rk, "call_edit_3") is True
    assert eb.noter_ukendt_udfald(run_id, rk, "call_edit_3", grund="ukendt",
                                  tilstand="unknown_outcome") is True
    assert eb.reserver(run_id, rk, "call_edit_4", operation_key=op_idem,
                       effect_class="write", idempotency_key="idem-1",
                       tool_name="write_file") is False, \
        "en filskrivning håndhæver ingen nøgle — nøglen alene er ikke bevis"

    # Den dokumenterede vej findes stadig: et værktøj hvis tjeneste beviseligt
    # håndhæver nøglen (her `nexus_post`) må gentages med SAMME nøgle.
    op_bevist = "op:post:nexus"
    assert eb.reserver(run_id, rk, "call_post_1", operation_key=op_bevist,
                       effect_class="write", idempotency_key="idem-2",
                       tool_name="nexus_post") is True
    assert eb.noter_dispatch(run_id, rk, "call_post_1") is True
    assert eb.noter_ukendt_udfald(run_id, rk, "call_post_1", grund="ukendt",
                                  tilstand="unknown_outcome") is True
    assert eb.reserver(run_id, rk, "call_post_2", operation_key=op_bevist,
                       effect_class="write", idempotency_key="idem-2",
                       tool_name="nexus_post") is True, \
        "et værktøj der selv håndhæver nøglen må gentages bevidst"
    # ... men kun med samme nøgle. En anden nøgle er en ny mutation.
    assert eb.reserver(run_id, rk, "call_post_3", operation_key=op_bevist,
                       effect_class="write", idempotency_key="idem-3",
                       tool_name="nexus_post") is False


def test_afbrudt_klient_giver_ukendt_udfald_ikke_rapporteret_fejl(kæde):
    """Cancellation: klienten forsvandt. Det er ikke en fejl vi må gentage over.

    ``cancel_session`` sætter ``kind="disconnected"`` med vilje — et disconnect
    er ikke et klient-rapporteret udfald. Uden den skelnen blev et afbrudt
    mutationskald læst som «fejlede» og inviterede til gentagelse.
    """
    run_id, sid, rk = kæde["run_id"], kæde["sid"], kæde["rk"]
    cid, op = "call_write_1", "op:write:/tmp/out"
    eff = eb.effektklasse("write_file", {"path": "/tmp/out"})
    assert not eb.er_laesende(eff)

    _annoncer(kæde, cid, operation_key=op, effect_class=eff)

    assert broker.cancel_session(sid) == 1
    _, is_error, kind = broker.wait(cid, timeout=0.5)
    assert kind == "disconnected"
    assert is_error is True, "klienten svarede ikke — kaldet må ikke se succesfuldt ud"

    assert eb.noter_ukendt_udfald(run_id, rk, cid, grund=kind,
                                  tilstand="unknown_outcome") is True

    t = eb.operation_tilstand(run_id, operation_key=op)
    assert t["outcome_state"] == "unknown_outcome"
    assert t["uafklaret_ukendt"] is True
    assert _raekke(run_id, cid) == (1, 0, "unknown_outcome")
    assert eb.reserver(run_id, rk, "call_write_2", operation_key=op,
                       effect_class=eff) is False


def test_ruten_afviser_svar_fra_en_anden_session(kæde):
    """Autorisation: et kendt call_id er ikke nok — sessionen skal stemme.

    Uden bindingen kunne enhver der kendte et call_id afgøre en anden sessions
    kald og dermed styre hvilket udfald der blev durabelt.
    """
    cid = "call_iso_1"
    broker.register(cid, session_id=kæde["sid"], name="edit")

    ud = asyncio.run(chat_tool_results(_ToolResultsBody(
        session_id="sess-fremmed",
        results=[_ToolResultItem(call_id=cid, content="kapret", is_error=False)],
    )))

    assert ud["resolved"] == 0
    assert broker.pending_call_ids(kæde["sid"]) == [cid], "kaldet skal stadig vente"
