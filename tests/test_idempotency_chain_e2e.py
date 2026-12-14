"""E2E: idempotens-kæden gennem den FAKTISKE executor — ikke gennem ledger-kald.

GPT's afgrænsning (8/12-2026): `reserver()` tager `idempotency_key`, og
idem-grenen kræver den sammen med et værktøj der beviseligt håndhæver den — men
ingen af de to produktionskald sendte den. Grenen var død kode i drift.

Denne fil måler den autoritative kæde::

    værktøjsargumenter["idempotency_key"]
      → _operations_kontekst (læser den fra det kald tjenesten modtager)
        → run_tool_batch → reserver(idempotency_key=…, tool_name=…)
          → execution_budget_calls.idempotency_key

Tre ting måles, fordi de har hver sin fejlform:

* Nøglen fra argumenterne når faktisk rækken — ikke en testen digter.
* En gentagelse med samme nøgle på et værktøj der håndhæver den SLIPPER igennem.
* En gentagelse uden dokumenteret værktøjsidentitet AFVISES — et nyt navn må
  ikke give en gammel række tillid.
"""
from __future__ import annotations

import asyncio
import threading
import time
import uuid

import pytest

from apps.api.jarvis_api.routes.chat_stream_v2 import (
    _ToolResultItem,
    _ToolResultsBody,
    chat_tool_results,
)
from core.services import execution_budget as eb
from core.services import local_tool_broker as broker

#: Et værktøj der beviseligt håndhæver nøglen i sin egen tjeneste.
HAANDHÆVET = "nexus_post"
#: En mutation uden nogen håndhævelse i den anden ende.
IKKE_HAANDHÆVET = "write_file"


@pytest.fixture(autouse=True)
def _ren_broker():
    broker._pending.clear()
    yield
    broker._pending.clear()


class _Kørsel:
    def __init__(self, uid: str) -> None:
        self.run_id = f"visible-idem-e2e-{uid}"
        self.session_id = f"sess-idem-e2e-{uid}"
        self.user_id = "bjorn"
        self.origin = "interactive"
        self.autonomous = False
        self.local_tool_exec = True
        self.trust_all = True
        self.user_message = ""


def _raekke(run_id: str, call_id: str) -> dict[str, object]:
    from core.runtime import db_core

    conn = db_core.connect()
    try:
        row = conn.execute(
            "SELECT dispatched, settled, outcome_state, effect_class, "
            "       operation_key, idempotency_key, tool_name "
            "FROM execution_budget_calls WHERE run_id = ? AND call_id = ?",
            (run_id, call_id),
        ).fetchone()
    finally:
        conn.close()
    assert row is not None, f"executoren skrev ingen ledger-række for {call_id}"
    return {
        "dispatched": int(row[0]),
        "settled": int(row[1]),
        "outcome_state": str(row[2]),
        "effect_class": str(row[3]),
        "operation_key": str(row[4]),
        "idempotency_key": str(row[5]),
        "tool_name": str(row[6]),
    }


def _kør(monkeypatch, *, tool: str, args: dict, call_id: str, run: _Kørsel, rk: str) -> dict:
    """Kør ÉT kald gennem den rigtige executor; klienten svarer ``unknown_outcome``.

    Executoren kører i en tråd, fordi den blokerer på brokeren — ligesom i
    produktionen mens klienten arbejder.
    """
    from core.services import visible_tool_exec as vte

    calls = [{"id": call_id, "function": {"name": tool, "arguments": args}}]
    out: dict = {}
    fejl: list[BaseException] = []

    def _løb() -> None:
        async def _main() -> None:
            async for _frame in vte.run_tool_batch(
                calls, run=run, loop=asyncio.get_running_loop(), tool_scope="",
                step_counter=0, heartbeat_interval_s=0.05,
                heartbeat_phase="agentic_tools", out=out,
                er_afbrudt=None, round_key=rk,
            ):
                pass

        try:
            asyncio.run(_main())
        except BaseException as exc:  # noqa: BLE001
            fejl.append(exc)

    tråd = threading.Thread(target=_løb, daemon=True)
    tråd.start()

    frist = time.monotonic() + 20.0
    while time.monotonic() < frist and not broker.pending_call_ids(run.session_id):
        time.sleep(0.01)
    ventende = broker.pending_call_ids(run.session_id)
    assert ventende == [call_id], f"executoren annoncerede ikke kaldet: {ventende!r}"

    svar_body = asyncio.run(chat_tool_results(_ToolResultsBody(
        session_id=run.session_id,
        results=[_ToolResultItem(
            call_id=call_id, content="", is_error=False, kind="unknown_outcome",
        )],
    )))
    assert svar_body["resolved"] == 1, "ruten afviste klientens svar"

    tråd.join(timeout=30.0)
    assert not tråd.is_alive(), "executoren blev hængende efter klientens svar"
    assert not fejl, f"executoren kastede: {fejl!r}"
    return out


def _opsæt(monkeypatch) -> tuple[_Kørsel, str]:
    from core.services import visible_tool_exec as vte

    uid = uuid.uuid4().hex[:8]
    run = _Kørsel(uid)
    rk = f"{run.run_id}:round:0"
    g = eb.Graenser(max_dispatched=10, max_concurrent=5, max_attempts=3, max_seconds=0.0)
    monkeypatch.setattr(eb, "haarde_graenser", lambda: g)
    monkeypatch.setattr(vte, "_bruger_til_stede", lambda _run: True)
    eb.aabn_runde(run.run_id, rk, bestilt=1)
    return run, rk


def test_noeglen_fra_argumenterne_naar_ledger_raekken(monkeypatch):
    """Kæden: argumentet → konteksten → reservationen → rækken.

    Uden denne ville idem-grenen aldrig se en nøgle fra produktionen, og en
    gentagelse ville altid blive blokeret — også når tjenesten selv håndhæver den.
    """
    run, rk = _opsæt(monkeypatch)
    noegle = f"idem-{uuid.uuid4().hex[:8]}"

    _kør(
        monkeypatch, tool=HAANDHÆVET,
        args={"text": "e2e idempotens", "idempotency_key": noegle},
        call_id="call_idem_1", run=run, rk=rk,
    )

    raekke = _raekke(run.run_id, "call_idem_1")
    assert raekke["idempotency_key"] == noegle, (
        "nøglen fra værktøjsargumenterne nåede ikke ledger-rækken — "
        "idem-grenen ville være død kode i drift"
    )
    assert raekke["tool_name"] == HAANDHÆVET
    assert raekke["outcome_state"] == "unknown_outcome"


def test_gentagelse_med_haandhaevet_noegle_slipper_igennem(monkeypatch):
    """Samme nøgle + et værktøj der selv håndhæver den = en tilladt gentagelse.

    Målt gennem executoren: det andet kald skal faktisk nå brokeren, ikke bare
    passere et ledger-kald i testen.
    """
    run, rk = _opsæt(monkeypatch)
    noegle = f"idem-{uuid.uuid4().hex[:8]}"
    args = {"text": "e2e idempotens", "idempotency_key": noegle}

    _kør(monkeypatch, tool=HAANDHÆVET, args=args, call_id="call_idem_1", run=run, rk=rk)
    første = _raekke(run.run_id, "call_idem_1")
    assert første["outcome_state"] == "unknown_outcome"

    # Nyt call_id, samme logiske operation og samme nøgle — tjenesten håndhæver den.
    eb.aabn_runde(run.run_id, f"{run.run_id}:round:1", bestilt=1)
    _kør(
        monkeypatch, tool=HAANDHÆVET, args=args, call_id="call_idem_2",
        run=run, rk=f"{run.run_id}:round:1",
    )

    anden = _raekke(run.run_id, "call_idem_2")
    assert anden["operation_key"] == første["operation_key"], (
        "de to kald skal være samme logiske operation for at gentagelsen er meningsfuld"
    )
    assert anden["idempotency_key"] == noegle
    assert anden["dispatched"] == 1, (
        "en gentagelse med en beviseligt håndhævet nøgle skal slippe igennem — "
        "ellers er idem-grenen stadig død kode"
    )


def test_gentagelse_uden_haandhaevet_vaerktoej_afvises(monkeypatch):
    """Samme nøgle på et værktøj uden håndhævelse er IKKE et bevis.

    En filskrivning har ingen UNIQUE-nøgle i den anden ende: et retry ville
    udføre mutationen igen med nøglen som undskyldning.
    """
    run, rk = _opsæt(monkeypatch)
    noegle = f"idem-{uuid.uuid4().hex[:8]}"
    args = {"path": "/tmp/e2e-idem-afvist", "content": "x", "idempotency_key": noegle}

    _kør(monkeypatch, tool=IKKE_HAANDHÆVET, args=args, call_id="call_mut_1", run=run, rk=rk)
    første = _raekke(run.run_id, "call_mut_1")
    assert første["outcome_state"] == "unknown_outcome"
    assert første["idempotency_key"] == noegle

    eb.aabn_runde(run.run_id, f"{run.run_id}:round:1", bestilt=1)

    # Blokeringen sker i reservationen — FØR annoncering. Derfor må kaldet
    # aldrig nå brokeren, og executoren skal selv rapportere afvisningen.
    from core.services import visible_tool_exec as vte

    calls = [{"id": "call_mut_2", "function": {"name": IKKE_HAANDHÆVET, "arguments": args}}]
    out: dict = {}

    async def _main() -> None:
        async for _frame in vte.run_tool_batch(
            calls, run=run, loop=asyncio.get_running_loop(), tool_scope="",
            step_counter=0, heartbeat_interval_s=0.05,
            heartbeat_phase="agentic_tools", out=out,
            er_afbrudt=None, round_key=f"{run.run_id}:round:1",
        ):
            pass

    asyncio.run(_main())

    assert not broker.pending_call_ids(run.session_id), (
        "en afvist gentagelse må ikke annonceres til klienten"
    )
    resultat = [r for r in out.get("results", []) if r.get("call_id") == "call_mut_2"]
    assert resultat, "executoren skal rapportere det afviste kald"
    assert resultat[0]["status"] != "ok", "et afvist kald må ikke se succesfuldt ud"


def test_gammel_raekke_uden_vaerktoejsidentitet_faar_ikke_tillid(monkeypatch):
    """En række uden dokumenteret værktøjsnavn må ikke låne tillid fra et nyt navn.

    ``tidligere_navn`` er tom → bevisbyrden kan ikke løftes, uanset hvad det nye
    kald hedder. Det er den konservative side, og den er tilsigtet.
    """
    run, rk = _opsæt(monkeypatch)
    noegle = f"idem-{uuid.uuid4().hex[:8]}"

    # Skriv rækken som en ÆLDRE version ville have gjort: uden tool_name.
    from core.runtime import db_core

    op, scope = eb.byg_operationsnoegle(
        HAANDHÆVET, {"text": "gammel", "idempotency_key": noegle},
        owner="bjorn", workspace="", target="local:interactive",
        session_id=run.session_id, mandate=run.run_id, tool_scope="",
    )
    assert eb.reserver(
        run.run_id, rk, "call_gammel",
        operation_key=op, effect_class="non_idempotent_write",
        operation_scope=scope, idempotency_key=noegle, tool_name="",
    ) is True
    assert eb.noter_dispatch(run.run_id, rk, "call_gammel") is True
    assert eb.noter_ukendt_udfald(run.run_id, rk, "call_gammel", grund="timeout") is True

    # Nu kommer et NYT kald med samme nøgle og et navn der håndhæver den.
    eb.aabn_runde(run.run_id, f"{run.run_id}:round:1", bestilt=1)
    assert eb.reserver(
        run.run_id, f"{run.run_id}:round:1", "call_ny",
        operation_key=op, effect_class="non_idempotent_write",
        operation_scope=scope, idempotency_key=noegle, tool_name=HAANDHÆVET,
    ) is False, (
        "en tidligere række uden dokumenteret værktøjsidentitet må ikke "
        "automatisk få tillid gennem et nyt værktøjsnavn"
    )
