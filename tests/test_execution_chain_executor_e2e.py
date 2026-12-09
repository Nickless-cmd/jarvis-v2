"""E2E: EXECUTOREN afregner klientens udfald — testen rører ikke ledgeren.

GPT's afgrænsning (8/12-2026): ``tests/test_execution_chain_e2e.py`` beviser
ruten → broker → ledger, men den kalder selv ``execution_budget.noter_ukendt_udfald``.
Det beviser at ledgeren *kan* bære tilstanden — ikke at produktionens executor
gør det. Forskellen er hele pointen: en mekanisme der findes men aldrig kaldes
er teater.

Her køres den faktiske ``run_tool_batch`` (Path B, ``run.local_tool_exec``), og
klienten svarer gennem den faktiske rute ``chat_tool_results`` — præcis som en
klient gør. Testen kalder ALDRI ``execution_budget`` for at skrive. Alt der står
i ``execution_budget_calls`` er skrevet af executoren selv.

Kæden der måles::

    run_tool_batch → annoncér (broker.register) → klienten svarer på ruten
    → broker.resolve(kind) → _execute_local_tool_calls (outcome_state)
    → visible_tool_exec.noter_ukendt_udfald → ledger-rækken

To udfald måles, fordi de har hver sin årsag:

* ``unknown_outcome`` — klienten svarede, men kunne ikke afgøre virkningen.
* ``disconnected``    — klienten forsvandt efter dispatch (``cancel_session``).

Ingen af dem må afregnes som «fejlede»: begge betyder at en mutation KAN være
udført, og et automatisk retry ville lægge en mulig mutation oven på en anden.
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

TOOL = "write_file"
CALL_ID = "call_mut_1"


@pytest.fixture(autouse=True)
def _ren_broker():
    """Brokerens ventende kald er proces-globale — ryd dem, så naboer ikke lækker ind."""
    broker._pending.clear()
    yield
    broker._pending.clear()


class _Kørsel:
    """Minimumsformen som ``run_tool_batch`` læser — samme felter som produktionen."""

    def __init__(self, uid: str) -> None:
        self.run_id = f"visible-exec-e2e-{uid}"
        self.session_id = f"sess-exec-e2e-{uid}"
        self.user_id = "bjorn"
        self.origin = "interactive"
        self.autonomous = False
        self.local_tool_exec = True
        self.trust_all = True
        self.user_message = ""


def _ledger_raekke(run_id: str, call_id: str) -> dict[str, object]:
    """Læs rækken direkte. ``operation_tilstand`` udleder — denne måler.

    ``operation_key`` læses med, fordi retry-blokeringen er nøglet på den: en
    test der selv opdigter nøglen måler sin egen antagelse, ikke kontrakten.
    """
    from core.runtime import db_core

    conn = db_core.connect()
    try:
        row = conn.execute(
            "SELECT dispatched, settled, outcome_state, effect_class, operation_key "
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
    }


def _kør_executoren(monkeypatch, *, svar: str) -> tuple[_Kørsel, str, dict]:
    """Start den rigtige executor og lad klienten svare mens den venter.

    ``svar`` er enten en ``kind`` klienten rapporterer, eller ``"afbryd"`` for et
    disconnect. Executoren kører i en tråd, fordi den blokerer på brokeren —
    ligesom den gør i produktionen mens klienten arbejder.
    """
    from core.services import visible_tool_exec as vte

    uid = uuid.uuid4().hex[:8]
    run = _Kørsel(uid)
    rk = f"{run.run_id}:round:0"

    g = eb.Graenser(max_dispatched=10, max_concurrent=5, max_attempts=3, max_seconds=0.0)
    monkeypatch.setattr(eb, "haarde_graenser", lambda: g)
    monkeypatch.setattr(vte, "_bruger_til_stede", lambda _run: True)

    eb.aabn_runde(run.run_id, rk, bestilt=1)

    calls = [{
        "id": CALL_ID,
        "function": {"name": TOOL, "arguments": {"path": "/tmp/e2e-ukendt-udfald", "nonce": uid}},
    }]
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
        except BaseException as exc:  # noqa: BLE001 — rapporteres som fejl nedenfor
            fejl.append(exc)

    tråd = threading.Thread(target=_løb, daemon=True)
    tråd.start()

    # Klienten venter til kaldet FAKTISK er annonceret — ellers svarer vi på
    # noget der ikke er sendt, og testen måler ingenting.
    frist = time.monotonic() + 20.0
    while time.monotonic() < frist and not broker.pending_call_ids(run.session_id):
        time.sleep(0.01)
    ventende = broker.pending_call_ids(run.session_id)
    assert ventende == [CALL_ID], f"executoren annoncerede ikke kaldet: {ventende!r}"

    if svar == "afbryd":
        assert broker.cancel_session(run.session_id) == 1
    else:
        svar_body = asyncio.run(chat_tool_results(_ToolResultsBody(
            session_id=run.session_id,
            results=[_ToolResultItem(
                call_id=CALL_ID, content="", is_error=False, kind=svar,
            )],
        )))
        assert svar_body["resolved"] == 1, "ruten afviste klientens svar"

    tråd.join(timeout=30.0)
    assert not tråd.is_alive(), "executoren blev hængende efter klientens svar"
    assert not fejl, f"executoren kastede: {fejl!r}"
    return run, rk, out


def test_executoren_goer_klientens_unknown_outcome_durabelt(monkeypatch):
    """Klienten kunne ikke afgøre virkningen — executoren fører det til ledgeren.

    Testen kalder kun ruten. At ``outcome_state`` står som ``unknown_outcome``
    og ``settled`` som 0 er derfor executorens eget værk.
    """
    run, rk, out = _kør_executoren(monkeypatch, svar="unknown_outcome")

    eff = eb.effektklasse(TOOL, {"path": "/tmp/e2e-ukendt-udfald"})
    assert not eb.er_laesende(eff), f"forudsætning: {TOOL} skal være en mutation, fik {eff!r}"

    raekke = _ledger_raekke(run.run_id, CALL_ID)
    assert (raekke["dispatched"], raekke["settled"]) == (1, 0), (
        "et ukendt udfald skal stå som dispatched=1, settled=0 — ikke afregnet"
    )
    assert raekke["outcome_state"] == "unknown_outcome"
    assert raekke["effect_class"] == eff

    plan = out.get("exec_plan") or {}
    assert plan["disposition"][CALL_ID]["status"] == "unknown_outcome"

    # Resultatet modellen ser må ikke påstå at intet skete.
    resultat = [r for r in out["results"] if r.get("call_id") == CALL_ID][0]
    assert resultat["status"] == "unknown_outcome"
    assert resultat["result"]["retry_safe"] is False

    # Og den durable tilstand blokerer et nyt kald på samme operation — målt
    # mod den nøgle executoren selv skrev, ikke en testen finder på.
    assert raekke["operation_key"], "executoren skal have skrevet en operation_key"
    assert eb.reserver(
        run.run_id, rk, "call_mut_2",
        operation_key=str(raekke["operation_key"]), effect_class=eff,
    ) is False, "en uafklaret mutation må ikke gen-dispatches automatisk"


def test_executoren_goer_disconnect_til_ukendt_udfald_ikke_fejl(monkeypatch):
    """Klienten forsvandt efter dispatch — det er uvidenhed, ikke en fejl.

    Uden skelnen ville et afbrudt mutationskald blive læst som «fejlede» og
    invitere til et retry oven på en mulig sideeffekt.
    """
    run, _rk, out = _kør_executoren(monkeypatch, svar="afbryd")

    raekke = _ledger_raekke(run.run_id, CALL_ID)
    assert (raekke["dispatched"], raekke["settled"]) == (1, 0)
    assert raekke["outcome_state"] == "unknown_outcome", (
        "et disconnect er ikke et klient-rapporteret udfald — det må ikke afregnes"
    )

    resultat = [r for r in out["results"] if r.get("call_id") == CALL_ID][0]
    assert resultat["status"] == "unknown_outcome"
    assert "disconnect" in str(resultat["result"]["error"]).lower()
    assert resultat["result"]["retry_safe"] is False
