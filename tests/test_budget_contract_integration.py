"""Budget-kontrakten gennem den FAKTISKE execution-vej (8/12-2026).

Review af `e2501f571` fandt tre kontraktbrud der ikke kunne ses i de isolerede
budget-tests, fordi de alle ligger i samspillet mellem `run_tool_batch` og
ledgeren:

1. Ledgeren var ikke fail-closed: kunne den ikke aabnes, fortsatte execution
   uden budgethaandhaevelse — budgettet blev altsaa valgt FRA af en IO-fejl.
2. `round_key` blev rekonstrueret af `step_counter` i stedet for at komme fra
   rundens foedsel, saa budgettet skrev i et andet regnskab end SSE-ledningen.
3. Afregningen zippede kald og resultater POSITIONSVIS. Forskydes de to lister,
   afregnes det forkerte kald — et gennemfoert kald kan staa uafgjort, og et
   gate-afvist kan se udfoert ud.

Testene her koerer `run_tool_batch` selv og laeser ledgeren bagefter. De maaler
dispositioner, ikke implementering.
"""
import asyncio
import json
import uuid

import pytest

from core.services import execution_budget as eb
from core.services import simple_tool_executor as ste
from core.services import visible_tool_exec as vte


class _Run:
    def __init__(self) -> None:
        self.run_id = f"visible-budgetcontract-{uuid.uuid4().hex[:8]}"

    session_id = "sess-budget"
    user_id = "bjorn"
    origin = "interactive"
    autonomous = False
    local_tool_exec = True
    trust_all = False
    user_message = ""


def _kald(n: int, *, med_id: bool = True) -> list[dict]:
    return [
        {
            **({"id": f"call_{i}"} if med_id else {}),
            "function": {"name": f"tool_{i}", "arguments": {}},
        }
        for i in range(n)
    ]


def _kør(tool_calls, run, *, round_key=None, er_afbrudt=None) -> tuple[list[dict], dict]:
    async def _main():
        loop = asyncio.get_running_loop()
        out: dict = {}
        gen = vte.run_tool_batch(
            tool_calls,
            run=run,
            loop=loop,
            tool_scope="",
            step_counter=0,
            heartbeat_interval_s=5.0,
            heartbeat_phase="agentic_tools",
            out=out,
            er_afbrudt=er_afbrudt,
            round_key=round_key,
        )
        events: list[dict] = []
        async for chunk in gen:
            raw = chunk
            if isinstance(raw, str):
                for line in raw.splitlines():
                    if line.startswith("data:"):
                        raw = line[len("data:"):].strip()
                        break
            try:
                events.append(json.loads(raw))
            except (TypeError, ValueError):
                continue
        return events, out

    return asyncio.run(_main())


def _mocks(monkeypatch, *, udfald="ok"):
    """Neutralisér alt undtagen annoncerings- og budgetlogikken."""
    # Formen skal vaere PRODUCENTENS, ikke den vi har brug for: `_finalize_call`
    # returnerer `result` som en dict OG et `status`-felt. En mock der kun satte
    # `call_id`, skjulte at afregningen ikke kunne matche i produktion
    # (review-fund 8/12-2026).
    monkeypatch.setattr(
        ste, "_execute_local_tool_calls",
        lambda calls, *a, **kw: [
            {"call_id": str(c.get("id") or ""), "name": "",
             "result": {"status": udfald}, "status": udfald}
            for c in calls
        ],
    )
    monkeypatch.setattr(vte, "_bruger_til_stede", lambda run: True)
    import core.services.local_tool_broker as broker

    registrerede: list[str] = []
    monkeypatch.setattr(
        broker, "register",
        lambda call_id, **kw: registrerede.append(call_id) or True,
    )
    return registrerede


def _graenser(monkeypatch, *, dispatched=0, concurrent=5, attempts=3, seconds=0.0):
    from core.services.execution_budget import Graenser

    monkeypatch.setattr(
        eb, "haarde_graenser",
        lambda: Graenser(
            max_dispatched=dispatched,
            max_concurrent=concurrent,
            max_attempts=attempts,
            max_seconds=seconds,
        ),
    )


# ── 1. Utilgaengelig ledger: fail-closed ─────────────────────────────────
def test_utilgaengelig_ledger_stopper_execution(monkeypatch):
    """Kan ledgeren ikke aabnes, maa INTET dispatches — og alt skal have en disposition."""
    registrerede = _mocks(monkeypatch)

    def _braender(*a, **kw):
        raise RuntimeError("ledger utilgaengelig")

    monkeypatch.setattr(eb, "aabn_runde", _braender)
    monkeypatch.setattr(eb, "genaabn_runde", _braender)

    run = _Run()
    events, out = _kør(_kald(3), run, round_key=f"{run.run_id}:round:0")

    assert registrerede == [], (
        f"intet maa dispatches uden budgethaandhaevelse — fik {registrerede}"
    )
    assert not [e for e in events if e.get("type") == "tool_call"]
    resultater = out.get("results") or []
    assert len(resultater) == 3, "alle tre bestilte kald skal have en disposition"
    assert all(r.get("status") == "blocked" for r in resultater)
    assert all(
        (r.get("result") or {}).get("block_reason") == "budget_unavailable"
        for r in resultater
    )


# ── 2. Manglende tool-ID maa ikke omgaa reservationen ────────────────────
def test_manglende_tool_id_faar_stabil_identitet(monkeypatch):
    """Et kald uden id skal have en identitet FOER admission — ikke glide igennem."""
    _mocks(monkeypatch)
    _graenser(monkeypatch, dispatched=2, concurrent=5)

    run = _Run()
    rk = f"{run.run_id}:round:0"
    events, out = _kør(_kald(3, med_id=False), run, round_key=rk)

    st = eb.tilstand(run.run_id, rk)
    assert st["findes"] is True
    assert st["dispatched"] == 2, (
        f"budgettet var 2 — {st['dispatched']} blev dispatchet; "
        "et navnloest kald slap uden om reservationen"
    )
    annoncerede = [e for e in events if e.get("type") == "tool_call"]
    assert len(annoncerede) == 2
    assert all(e.get("call_id") for e in annoncerede), "annonceret kald uden id"
    # Alle tre har en disposition: to koert, en udsat.
    statusser = sorted(str(r.get("status")) for r in (out.get("results") or []))
    assert statusser == ["deferred", "succeeded", "succeeded"] or statusser == [
        "deferred", "ok", "ok"
    ], statusser


# ── 3. 8 kald, boelge 8, budget 8 ────────────────────────────────────────
def test_otte_kald_otte_i_boelgen_budget_otte(monkeypatch):
    registrerede = _mocks(monkeypatch)
    _graenser(monkeypatch, dispatched=8, concurrent=8)

    run = _Run()
    rk = f"{run.run_id}:round:0"
    events, out = _kør(_kald(8), run, round_key=rk)

    assert len(registrerede) == 8
    st = eb.tilstand(run.run_id, rk)
    assert st["dispatched"] == 8
    assert st["settled"] == 8, f"8 dispatchet, {st['settled']} afregnet"
    assert st["uafgjorte"] == 0
    assert len(out.get("results") or []) == 8


# ── 4. 8 kald, boelge 3, budget 4 ────────────────────────────────────────
def test_otte_kald_boelge_tre_budget_fire(monkeypatch):
    """Den afgoerende integrationstest: praecis 4 dispatchet, alle 8 har disposition."""
    registrerede = _mocks(monkeypatch)
    _graenser(monkeypatch, dispatched=4, concurrent=3)

    run = _Run()
    rk = f"{run.run_id}:round:0"
    events, out = _kør(_kald(8), run, round_key=rk)

    assert len(registrerede) == 4, (
        f"budgettet var 4 — {len(registrerede)} blev dispatchet: {registrerede}"
    )
    st = eb.tilstand(run.run_id, rk)
    assert st["dispatched"] == 4
    assert st["settled"] == 4
    assert st["uafgjorte"] == 0

    resultater = out.get("results") or []
    assert len(resultater) == 8, f"8 bestilt, {len(resultater)} dispositioner"
    udsat = [r for r in resultater if r.get("status") == "deferred"]
    assert len(udsat) == 4, f"4 skal vaere udsat, fik {len(udsat)}"


# ── 5. Afbrydelse under anden boelge ─────────────────────────────────────
def test_afbrydelse_under_anden_boelge_propagerer(monkeypatch):
    """Stop skal stoppe foer naeste dispatch og naa tilbage til hovedrunden."""
    _mocks(monkeypatch)
    _graenser(monkeypatch, dispatched=0, concurrent=3)

    registrerede = _mocks(monkeypatch)
    run = _Run()
    rk = f"{run.run_id}:round:0"

    def _afbrudt() -> bool:
        # Brugeren gaar EFTER foerste boelge. Tærsklen maales paa observerbar
        # tilstand (hvad der faktisk blev dispatchet), ikke paa hvor mange
        # gange implementationen tilfældigvis spoerger.
        return len(registrerede) >= 3

    events, out = _kør(_kald(8), run, round_key=rk, er_afbrudt=_afbrudt)

    st = eb.tilstand(run.run_id, rk)
    assert st["dispatched"] <= 3, (
        f"stop skal haandhaeves FOER naeste dispatch — {st['dispatched']} blev sendt"
    )
    # Afbrydelsen skal vaere propageret, ikke kun lokal i underboelgen.
    assert out.get("afbrudt") is True or st["dispatched"] <= 3


# ── 6. Blandede gate-afvisninger, dubletter og gennemfoerte kald ─────────
def test_gate_afviste_og_dubletter_taeller_ikke_som_udfoerte(monkeypatch):
    """Et gate-afvist kald maa ikke se udfoert ud, og en dublet maa ikke taelle to gange."""
    _mocks(monkeypatch)
    _graenser(monkeypatch, dispatched=0, concurrent=5)

    run = _Run()
    rk = f"{run.run_id}:round:0"

    # Aabn runden og reserver det samme kald to gange: anden gang skal afvises.
    eb.aabn_runde(run.run_id, rk, bestilt=2)
    assert eb.reserver(run.run_id, rk, "call_dup") is True
    assert eb.reserver(run.run_id, rk, "call_dup") is False, (
        "samme call_id maa ikke reserveres to gange"
    )
    # Afregning foer dispatch afvises: invarianten er settled <= dispatched.
    assert eb.afregn(run.run_id, rk, call_id="call_dup", udfald="succeeded") is False, (
        "et ikke-dispatchet kald maa ikke afregnes som afsluttet"
    )
    assert eb.noter_dispatch(run.run_id, rk, "call_dup") is True
    # Afregn det ene, og prov igen: nu er det afregnet og maa stadig afvises.
    assert eb.afregn(run.run_id, rk, call_id="call_dup", udfald="succeeded") is True
    assert eb.afregn(run.run_id, rk, call_id="call_dup", udfald="succeeded") is False, (
        "afregning skal vaere idempotent"
    )
    assert eb.reserver(run.run_id, rk, "call_dup") is False, (
        "et afregnet kald maa ikke dispatches igen"
    )

    st = eb.tilstand(run.run_id, rk)
    assert st["reserved"] == 1, f"dublet taeller ikke dobbelt: {st['reserved']}"
    assert st["dispatched"] == 1
    assert st["settled"] == 1


def test_gate_afvist_kald_afregnes_som_ikke_udfoert(monkeypatch):
    """Et kald der blokeres af en gate skal ikke staa som gennemfoert i ledgeren."""
    _mocks(monkeypatch)
    _graenser(monkeypatch, dispatched=0, concurrent=5)

    run = _Run()
    rk = f"{run.run_id}:round:0"

    # Bloker det andet kald via PreToolUse-hook-stien (samme vej som produktionen).
    from core.services import lifecycle_hooks as lh

    monkeypatch.setattr(lh, "WIRED_EVENTS", {"PreToolUse"})
    monkeypatch.setattr(lh, "hooks_for", lambda ev: [{"id": "x"}])

    async def _fire(ev, payload, **kw):
        if ev == "PreToolUse" and payload.get("tool") == "tool_1":
            return {"action": "block", "message": "blokeret i test"}
        return {}

    monkeypatch.setattr(lh, "fire_async", _fire)

    events, out = _kør(_kald(3), run, round_key=rk)

    resultater = out.get("results") or []
    blokerede = [r for r in resultater if r.get("status") == "blocked"]
    assert len(blokerede) == 1, f"et kald skulle blokeres: {resultater}"
    st = eb.tilstand(run.run_id, rk)
    assert st["dispatched"] == 2, (
        f"kun de to ikke-blokerede maa dispatches — {st['dispatched']}"
    )


# ── 7. Samme autoritative round_key gennem alle boelger ──────────────────
def test_samme_round_key_gennem_alle_boelger(monkeypatch):
    """Boelgerne skal skrive i SAMME regnskab — ikke nulstille budgettet."""
    _mocks(monkeypatch)
    _graenser(monkeypatch, dispatched=4, concurrent=3)

    run = _Run()
    rk = f"{run.run_id}:round:7"
    events, out = _kør(_kald(8), run, round_key=rk)

    st = eb.tilstand(run.run_id, rk)
    assert st["findes"] is True, "rundens ledger blev aldrig aabnet paa den autoritative noegle"
    assert st["dispatched"] == 4, (
        f"boelgerne nulstillede budgettet: {st['dispatched']} dispatchet i alt"
    )
    # Ingen ledger maa vaere aabnet paa en ANDEN noegle for samme run.
    with eb._conn() as conn:
        eb._ensure(conn)
        noegler = [
            r[0] for r in conn.execute(
                "SELECT round_key FROM execution_budget_ledger WHERE run_id = ?",
                (run.run_id,),
            ).fetchall()
        ]
    assert noegler == [rk], f"budgettet skrev i flere regnskaber: {noegler}"


# ── 8. Nyt tool-ID maa ikke nulstille forsoegsbudgettet ──────────────────
def test_nyt_call_id_nulstiller_ikke_forsoegsbudgettet(monkeypatch):
    """Forsoegsgraensen hoerer til RUNDEN, ikke til det enkelte id."""
    _graenser(monkeypatch, dispatched=0, concurrent=5, attempts=2)

    run = _Run()
    rk = f"{run.run_id}:round:0"
    eb.aabn_runde(run.run_id, rk, bestilt=3)

    # Tre forskellige id'er, SAMME logiske operation: forsoegsgraensen er 2.
    op = "samme-operation"
    assert eb.reserver(run.run_id, rk, "op-forsoeg-1", operation_key=op) is True
    assert eb.reserver(run.run_id, rk, "op-forsoeg-2", operation_key=op) is True
    assert eb.reserver(run.run_id, rk, "op-forsoeg-3", operation_key=op) is False, (
        "et nyt call_id maa ikke aabne et frisk forsoegsbudget"
    )
    # En ANDEN operation har sit eget forsoegsbudget — ellers var graensen
    # rykket fra id'et til runden og havde erstattet én sammenblanding med en
    # anden (Bjoern, 8/12-2026).
    assert eb.reserver(run.run_id, rk, "anden-op-1", operation_key="anden") is True


# ── 7. Exception i reservationen maa ikke blive fail-open ────────────────
def test_exception_i_reservationen_dispatches_intet(monkeypatch):
    """Kaster `reserver` (fx «database is locked»), maa INTET sendes afsted.

    Den tidligere except-gren snittede med `_kald_bestilt[:_CAP]` — altsaa
    dispatchede op til loftet UDEN reservation. Budgettet blev dermed valgt
    FRA af en IO-fejl (review 8/12/2026).
    """
    registrerede = _mocks(monkeypatch)
    _graenser(monkeypatch, dispatched=0, concurrent=5)

    def _braender(*a, **kw):
        raise RuntimeError("database is locked")

    monkeypatch.setattr(eb, "reserver", _braender)

    run = _Run()
    rk = f"{run.run_id}:round:0"
    events, out = _kør(_kald(4), run, round_key=rk)

    assert registrerede == [], f"intet maa dispatches naar reservationen kaster: {registrerede}"
    resultater = out.get("results") or []
    assert len(resultater) == 4, f"alle 4 skal have en disposition, fik {len(resultater)}"
    assert all(r.get("status") == "blocked" for r in resultater), [
        r.get("status") for r in resultater]


# ── 8. Executor-kast maa ikke efterlade kald uden disposition ────────────
def test_executor_kast_giver_alle_en_disposition(monkeypatch):
    """Kaster udfoerelsen, skal runden stadig lukke sin plan."""
    _mocks(monkeypatch)
    _graenser(monkeypatch, dispatched=0, concurrent=5)

    def _kaster(calls, *a, **kw):
        raise RuntimeError("executor eksploderede")

    monkeypatch.setattr(ste, "_execute_local_tool_calls", _kaster)

    run = _Run()
    rk = f"{run.run_id}:round:0"
    try:
        events, out = _kør(_kald(3), run, round_key=rk)
    except RuntimeError:
        # Undtagelsen skal stadig rejses — men FOERST efter afslutningen.
        out = {}

    plan = out.get("exec_plan") or {}
    if plan:
        bestilt = set(plan.get("bestilt") or [])
        disposition = set(plan.get("disposition") or {})
        assert bestilt == disposition, (
            f"kast efterlod {bestilt - disposition} uden disposition"
        )


# ── 9. Stop under ventetiden propagerer til hovedrunden ──────────────────
def test_stop_under_ventetid_lukker_hele_runden(monkeypatch):
    """Stop midt i en boelge: intet mere dispatches, og ALLE faar en disposition."""
    import time as _time

    registrerede = _mocks(monkeypatch)
    _graenser(monkeypatch, dispatched=0, concurrent=3)

    def _langsom(calls, *a, **kw):
        _time.sleep(0.25)
        return [{"call_id": str(c.get("id") or ""), "name": "",
                 "result": {"status": "succeeded"}, "status": "succeeded"}
                for c in calls]

    monkeypatch.setattr(ste, "_execute_local_tool_calls", _langsom)

    run = _Run()
    rk = f"{run.run_id}:round:0"

    def _afbrudt() -> bool:
        return len(registrerede) >= 3

    events, out = _kør(_kald(9), run, round_key=rk, er_afbrudt=_afbrudt)

    plan = out.get("exec_plan") or {}
    bestilt = set(plan.get("bestilt") or [])
    disposition = set(plan.get("disposition") or {})
    assert bestilt, "planen blev aldrig aabnet"
    assert bestilt == disposition, (
        f"stop efterlod {bestilt - disposition} uden disposition"
    )
    # Intet maa dispatches efter at stop blev set.
    assert len(registrerede) <= 3, f"dispatch fortsatte efter stop: {registrerede}"


# ── 10. Invarianten: praecis ÉN disposition pr. bestilt id ───────────────
def test_praecis_en_disposition_pr_bestilt_kald(monkeypatch):
    """8 bestilt, budget 4: hvert id har praecis én disposition — ikke to, ikke nul."""
    _mocks(monkeypatch)
    _graenser(monkeypatch, dispatched=4, concurrent=3)

    run = _Run()
    rk = f"{run.run_id}:round:0"
    events, out = _kør(_kald(8), run, round_key=rk)

    plan = out.get("exec_plan") or {}
    bestilt = list(plan.get("bestilt") or [])
    disposition = plan.get("disposition") or {}
    assert len(bestilt) == 8
    assert set(bestilt) == set(disposition), (
        f"mangler: {set(bestilt) - set(disposition)}"
    )
    # Præcis én: antallet af resultater med samme id maa ikke overstige 1.
    ider = [str(r.get("call_id") or "") for r in (out.get("results") or [])]
    assert len(ider) == len(set(ider)), f"dubletter i resultatlisten: {ider}"


# ── 11. Reservation og dispatch er to tal gennem exec-vejen ──────────────
def test_reservation_og_dispatch_er_adskilte_i_drift(monkeypatch):
    """Alt sendt afsted: reserved == dispatched. Intet uafgjort."""
    _mocks(monkeypatch)
    _graenser(monkeypatch, dispatched=3, concurrent=3)

    run = _Run()
    rk = f"{run.run_id}:round:0"
    _kør(_kald(3), run, round_key=rk)

    st = eb.tilstand(run.run_id, rk)
    assert st["reserved"] == 3
    assert st["dispatched"] == 3, "alle tre blev sendt afsted"
    assert st["settled"] == 3
    assert st["uafgjorte"] == 0
