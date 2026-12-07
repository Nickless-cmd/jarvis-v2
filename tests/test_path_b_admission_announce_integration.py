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
    run_id = "visible-integrationtest"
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


def test_kun_admittede_kald_sendes_som_tool_call(monkeypatch):
    registrerede = _med_mocks(monkeypatch)
    events = _kør(_kald(8))

    tool_calls = [e for e in events if e.get("type") == "tool_call"]
    assert len(tool_calls) == 5, (
        f"8 kald blev bestilt, kun 5 er admittede — men {len(tool_calls)} "
        f"blev annonceret som eksekverbare: {[e.get('call_id') for e in tool_calls]}"
    )
    assert [e["call_id"] for e in tool_calls] == [f"call_{i}" for i in range(5)]
    assert registrerede == [f"call_{i}" for i in range(5)]


def test_overskydende_kald_vises_som_deferred(monkeypatch):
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
