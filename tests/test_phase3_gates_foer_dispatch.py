"""Fase 3: gates og mandatkontrol skal være afgjort FØR eksekverbar dispatch.

Målt 7/12-2026: `visible_tool_exec` annoncerede hvert admitted kald til
klienten som en eksekverbar `tool_call`-SSE, og klienten kørte det uden at
spørge serveren igen. `_prepare_call` — med dedup, cache, plan_mode, chat_scope,
autonom-policy, autonom-budget, commit-gate, r2.5 og inbox-gate — blev først
kaldt inde i `_execute_local_tool_calls`, altså EFTER annonceringen. Et kald der
ville blive gate-blokeret server-side kunne derfor være kørt lokalt først.

Testene her kører `run_tool_batch` selv og tæller hvad der faktisk blev sendt på
wire'en. De er skrevet fordi de fem oprindelige `admit_round`-tests kun testede
funktionen isoleret og per konstruktion ikke kunne se lækket.
"""
import asyncio
import json

import pytest

from core.services import simple_tool_executor as ste
from core.services import visible_tool_exec as vte


class _Run:
    run_id = "visible-fase3test"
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
    monkeypatch.setattr(
        ste, "_execute_local_tool_calls",
        lambda calls, *a, **kw: [
            {"call_id": str(c.get("id") or ""), "name": "", "result": "ok"}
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


def _gate_resultat(navn: str, gate: str) -> dict:
    return {
        "tool_name": navn, "arguments": {},
        "result": {"status": "gate_blocked", "gate_type": gate, "message": "blokeret"},
        "result_text": f"[{gate}] blokeret",
        "status": "gate_blocked",
    }


def test_gate_blokeret_kald_annonceres_ikke(monkeypatch):
    """Et kald commit-gaten afviser må ALDRIG nå klienten som eksekverbart."""
    registrerede = _med_mocks(monkeypatch)
    orig = ste._prepare_call

    def _fake(tc, **kw):
        navn = str((tc.get("function") or {}).get("name") or "")
        if navn == "tool_1":
            return ("result", _gate_resultat(navn, "commit_gate"))
        return orig(tc, **kw)

    monkeypatch.setattr(ste, "_prepare_call", _fake)
    events = _kør(_kald(3))

    annoncerede = [e["call_id"] for e in events if e.get("type") == "tool_call"]
    assert annoncerede == ["call_0", "call_2"], (
        "det gate-blokerede kald må ikke annonceres som eksekverbart — "
        f"men disse blev sendt: {annoncerede}"
    )
    assert registrerede == ["call_0", "call_2"]
    afgjorte = [e for e in events if e.get("status") == "settled"]
    assert len(afgjorte) == 1 and afgjorte[0]["action"] == "tool_1"
    assert "commit_gate" in afgjorte[0]["detail"]


def test_cachet_kald_annonceres_ikke(monkeypatch):
    """Et cache-hit er allerede afgjort — klienten skal ikke køre det igen."""
    _med_mocks(monkeypatch)
    orig = ste._prepare_call

    def _fake(tc, **kw):
        navn = str((tc.get("function") or {}).get("name") or "")
        if navn == "tool_0":
            return ("result", {
                "tool_name": navn, "arguments": {},
                "result": {"status": "ok", "cached": True},
                "result_text": "cached", "status": "ok", "cached": True,
            })
        return orig(tc, **kw)

    monkeypatch.setattr(ste, "_prepare_call", _fake)
    events = _kør(_kald(2))

    annoncerede = [e["call_id"] for e in events if e.get("type") == "tool_call"]
    assert annoncerede == ["call_1"]


def test_prepare_fejl_annoncerer_intet(monkeypatch):
    """Kan gates ikke afgøres, må intet annonceres — og intet eksekveres."""
    registrerede = _med_mocks(monkeypatch)
    kørt: list = []
    monkeypatch.setattr(
        ste, "_execute_local_tool_calls",
        lambda calls, *a, **kw: kørt.append(list(calls)) or [],
    )

    def _boom(*a, **kw):
        raise RuntimeError("gate-motor utilgængelig")

    monkeypatch.setattr(ste, "prepare_round", _boom)
    events = _kør(_kald(2))

    assert not [e for e in events if e.get("type") == "tool_call"], (
        "en fejlet prepare må ikke falde tilbage til «kør som før»"
    )
    assert registrerede == []
    assert kørt == [[]], "executoren skal have en tom liste, ikke de bestilte kald"
    afgjorte = [e for e in events if e.get("status") == "settled"]
    assert len(afgjorte) == 2
    assert all("kunne ikke afgøres" in e["detail"] for e in afgjorte)


def test_prepared_bruges_ikke_dobbelt(monkeypatch):
    """Gates afgøres ÉN gang. En anden afgørelse ved eksekvering ville divergere."""
    kald = 0
    orig = ste._prepare_call

    def _tællende(tc, **kw):
        nonlocal kald
        kald += 1
        return orig(tc, **kw)

    monkeypatch.setattr(ste, "_prepare_call", _tællende)
    plan, controller = ste.prepare_round(_kald(2), run_id=None)
    assert kald == 2

    monkeypatch.setattr(
        "core.services.local_tool_broker.collect_results",
        lambda ids: {cid: ("ok", False) for cid in ids},
    )
    ste._execute_local_tool_calls(_kald(2), prepared=(plan, controller))
    assert kald == 2, "prepare må ikke køre igen når planen er givet"


def test_ukendt_udfald_er_ikke_ikke_koert(monkeypatch):
    """Dispatch uden svar er UKENDT udfald — aldrig «ikke kørt»."""
    plan, controller = ste.prepare_round(_kald(1), run_id=None)
    monkeypatch.setattr(
        "core.services.local_tool_broker.collect_results",
        lambda ids: {cid: (None, True) for cid in ids},
    )
    set_raw: list[dict] = []

    def _fang(token, raw, *, controller, exec_fmt):
        set_raw.append(raw)
        return {"tool_name": token["name"], "arguments": token["arguments"],
                "result": raw, "result_text": "", "status": raw.get("status")}

    monkeypatch.setattr(ste, "_finalize_call", _fang)
    ste._execute_local_tool_calls(_kald(1), prepared=(plan, controller))

    assert set_raw, "kaldet skal have et resultat"
    raw = set_raw[0]
    assert raw["status"] == "unknown_outcome"
    assert raw.get("outcome_unknown") is True
    tekst = raw["error"]
    assert "ukendt udfald" in tekst.lower()
    assert "gentag ikke" in tekst.lower()
    assert "not executed" not in tekst.lower()
    assert "timeout" not in tekst.lower()


def test_klient_meldt_fejl_paa_mutation_er_delvis_ikke_kendt(monkeypatch):
    """7/12-2026 (Bjørn): en fejl klienten SELV rapporterer er IKKE bevis for
    ingen virkning. En mutation kan fejle efter delvis gennemførelse.

    Indtil i dag blev den behandlet som et kendt udfald, hvilket inviterer til
    et retry oven på en mulig mutation. Nu bærer resultatet en eksplicit
    udfaldstilstand, og en mutation må ikke meldes retry-sikker uden bevis.
    """
    plan, controller = ste.prepare_round(_kald(1), run_id=None)
    monkeypatch.setattr(
        "core.services.local_tool_broker.collect_results",
        lambda ids: {cid: ("filen findes ikke", True) for cid in ids},
    )
    set_raw: list[dict] = []

    def _fang(token, raw, *, controller, exec_fmt):
        set_raw.append(raw)
        return {"tool_name": token["name"], "arguments": token["arguments"],
                "result": raw, "result_text": "", "status": raw.get("status")}

    monkeypatch.setattr(ste, "_finalize_call", _fang)
    ste._execute_local_tool_calls(_kald(1), prepared=(plan, controller))

    raw = set_raw[0]
    assert raw["status"] == "error"
    assert raw.get("outcome_state") in {"partial", "failed_documented", "unknown_outcome"}, (
        f"klient-meldt fejl skal have en eksplicit udfaldstilstand, "
        f"fik {raw.get('outcome_state')!r}"
    )
    # Rettet 8/12-2026: en fejl efter dispatch UDEN observeret spor er ukendt,
    # ikke «delvist». Vi ved ikke om noget blev efterladt — og en formodning
    # om at værktøjet KAN mutere er ikke et bevis for at det gjorde.
    assert raw.get("outcome_state") == "unknown_outcome", (
        "uden observeret delvis virkning skal dommen være ukendt, ikke delvis"
    )
    assert raw.get("retry_safe") is False, (
        "et værktøj der ikke er beviseligt read_only må ikke meldes retry-sikkert"
    )
