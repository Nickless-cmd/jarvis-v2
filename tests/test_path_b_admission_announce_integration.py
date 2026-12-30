"""Path B P0, integration: kun ADMITTEDE kald må annonceres til klienten.

Review 7/12-2026 fandt at det første P0-fix var kosmetisk: ``admit_round`` blev
kaldt, men annoncerings-loopet i ``visible_tool_exec`` kørte stadig over
``enumerate(tool_calls)`` — den fulde bestilte liste. Kald 6+ fik derfor stadig
``local_tool_broker.register`` og en ``tool_call``-SSE, altså en eksekverbar
ordre til klienten, mens serveren kastede resultatet væk.

De fem tests i ``test_path_b_admission_before_announce.py`` testede kun
``admit_round`` isoleret og kunne derfor ikke se fejlen. Testene her kører
``run_tool_batch`` selv og tæller hvad der faktisk blev sendt på wire'en.
"""
import asyncio
import json

from core.services import simple_tool_executor as ste
from core.services import visible_tool_exec as vte


class _Run:
    """Test-run. ``run_id`` er UNIK pr. instans (8/12-2026).

    Budget-ledgeren er noeglet paa ``(run_id, round_key)``. Med et fast run_id
    arvede den anden test i filen den foerstes forbrug — og annoncerede derfor
    nul kald. Det var korrekt producent-adfaerd (samme runde = samme budget),
    men et kunstigt sammenstoed i testen: produktionen giver hver koersel sit
    eget id.
    """

    def __init__(self) -> None:
        import uuid
        self.run_id = f"visible-integrationtest-{uuid.uuid4().hex[:8]}"

    session_id = "sess-1"
    user_id = "bjorn"
    origin = "interactive"
    autonomous = False
    local_tool_exec = True
    trust_all = False
    user_message = ""


def _kald(n: int) -> list[dict]:
    return [
        {"id": f"call_{i}", "function": {"name": f"tool_{i}", "arguments": {}}}
        for i in range(n)
    ]


def _kør(tool_calls: list[dict]) -> list[dict]:
    """Kør run_tool_batch til ende og returnér de SSE-payloads den sendte."""

    async def _main():
        loop = asyncio.get_running_loop()
        out: dict = {}
        gen = vte.run_tool_batch(
            tool_calls,
            run=_Run(),
            loop=loop,
            tool_scope="",
            step_counter=0,
            heartbeat_interval_s=5.0,
            heartbeat_phase="agentic_tools",
            out=out,
        )
        events: list[dict] = []
        async for chunk in gen:
            # _sse returnerer "event: <navn>\ndata: {json}\n\n" — payloaden er
            # data-linjen, ikke hele strengen.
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
        return events

    return asyncio.run(_main())


def _med_mocks(monkeypatch):
    """Neutralisér alt der ikke er annoncerings-logikken."""
    from core.services import execution_budget
    # Disse scenarier kræver to bølger på 5 + 3. Standardgrænsen er nu 12.
    monkeypatch.setattr(execution_budget, "haarde_graenser",
                        lambda: execution_budget.Graenser(max_concurrent=5))
    monkeypatch.setattr(
        ste, "_execute_local_tool_calls",
        lambda calls, *a, **kw: [
            {"call_id": str(c.get("id") or ""), "name": "", "result": "ok"}
            for c in calls
        ],
    )
    monkeypatch.setattr(vte, "_bruger_til_stede", lambda run: True)
    # Registreringen skal kunne tælles — den er klientens eksekverbare ordre.
    import core.services.local_tool_broker as broker

    registrerede: list[str] = []
    monkeypatch.setattr(
        broker, "register",
        lambda call_id, **kw: registrerede.append(call_id) or True,
    )
    return registrerede


def test_alle_kald_sendes_men_i_boelger(monkeypatch):
    """Fase 5 (7/12-2026): et bestilt kald må ikke forsvinde.

    Indtil i dag blev kald 6+ annonceret som `deferred` og derefter kastet væk —
    modellen havde bestilt dem, klienten fik dem aldrig. Nu afvikles de i en ny
    bølge inden for SAMME arbejdsrunde, så alle otte kald når klienten: fem i
    bølge 1, tre i bølge 2.
    """
    registrerede = _med_mocks(monkeypatch)
    events = _kør(_kald(8))

    tool_calls = [e for e in events if e.get("type") == "tool_call"]
    assert len(tool_calls) == 8, (
        f"8 kald blev bestilt og skal alle afvikles — men kun {len(tool_calls)} "
        f"blev annonceret: {[e.get('call_id') for e in tool_calls]}"
    )
    # Bølge 1 først, så bølge 2 — rækkefølgen er kaldenes egen.
    assert [e["call_id"] for e in tool_calls] == [f"call_{i}" for i in range(8)]
    assert registrerede == [f"call_{i}" for i in range(8)]


def test_ingen_kald_tabes_paa_resultatsiden(monkeypatch):
    """`out["results"]` skal bære ALLE kald — ikke kun bølge 1's.

    Det er den måling der afgør om bølgen er reel: en bølge der annoncerer
    kaldet men ikke samler resultatet ville se rigtig ud på wire'en og alligevel
    tabe kaldet.
    """
    _med_mocks(monkeypatch)

    async def _main():
        loop = asyncio.get_running_loop()
        out: dict = {}
        gen = vte.run_tool_batch(
            _kald(8), run=_Run(), loop=loop, tool_scope="", step_counter=0,
            heartbeat_interval_s=5.0, heartbeat_phase="agentic_tools", out=out,
        )
        async for _chunk in gen:
            pass
        return out

    out = asyncio.run(_main())
    resultater = out.get("results") or []
    assert len(resultater) == 8, (
        f"8 kald bestilt, {len(resultater)} resultater samlet — "
        f"en bølge tabte kald"
    )


def test_overskydende_kald_vises_som_deferred(monkeypatch):
    """De overskydende vises som udskudte i bølge 1 — og kører så i bølge 2."""
    _med_mocks(monkeypatch)
    events = _kør(_kald(8))

    deferred = [e for e in events if e.get("status") == "deferred"]
    assert len(deferred) == 3, "de tre overskydende kald skal være synlige som udskudte"
    assert {e["action"] for e in deferred} == {"tool_5", "tool_6", "tool_7"}


def test_under_loftet_annonceres_alt(monkeypatch):
    registrerede = _med_mocks(monkeypatch)
    events = _kør(_kald(3))

    assert len([e for e in events if e.get("type") == "tool_call"]) == 3
    assert not [e for e in events if e.get("status") == "deferred"]
    assert registrerede == ["call_0", "call_1", "call_2"]
