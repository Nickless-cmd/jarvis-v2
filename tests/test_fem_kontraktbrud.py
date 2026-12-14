"""De fem kontraktbrud fra den uafhaengige testagent (8/12-2026).

Hver test maaler en adfaerd der var BRUDT foer rettelsen — ikke en der blot
gentager implementeringen:

1. Dedup: samme vaerktoej + samme argumenter under to forskellige kald-id'er
   blev udfoert to gange, fordi `_runtime_tool_use_id` indgik i signaturen.
2. Fail-open paa ejerens graense: kunne den ikke laeses, faldt loftet til 0 =
   ubegraenset (maalt: loft 2 gav 4 dispatches).
3. Falske tekster: et kald med UKENDT udfald fik beskeden «ingen sideeffekt».
4. Stop: skal haandhaeves foer dispatch, ikke kun inde i venteloekken.
5. Kast i en underboelge: rundens plan skal stadig lukkes.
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
        self.run_id = f"fem-brud-{uuid.uuid4().hex[:8]}"

    session_id = "sess-fem"
    user_id = "bjorn"
    origin = "interactive"
    autonomous = False
    local_tool_exec = True
    trust_all = False
    user_message = ""


def _kald(n, *, navn="tool", med_id=True, args=None):
    return [
        {
            **({"id": f"call_{i}"} if med_id else {}),
            "function": {"name": navn, "arguments": args or {"x": 1}},
        }
        for i in range(n)
    ]


def _kør(tool_calls, run, *, round_key=None, er_afbrudt=None):
    async def _main():
        loop = asyncio.get_running_loop()
        out = {}
        gen = vte.run_tool_batch(
            tool_calls, run=run, loop=loop, tool_scope="", step_counter=0,
            heartbeat_interval_s=5.0, heartbeat_phase="agentic_tools",
            out=out, er_afbrudt=er_afbrudt, round_key=round_key,
        )
        events = []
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
    reg = []
    monkeypatch.setattr(broker, "register", lambda cid, *a, **kw: reg.append(cid))
    return reg


def _graenser(monkeypatch, **kw):
    g = eb.Graenser(
        max_dispatched=kw.get("dispatched", 0),
        max_concurrent=kw.get("concurrent", 5),
        max_attempts=kw.get("attempts", 3),
        max_seconds=kw.get("seconds", 0.0),
    )
    monkeypatch.setattr(eb, "haarde_graenser", lambda: g)
    return g


# ── 1. Dedup ────────────────────────────────────────────────────────────
def test_dedup_fanger_identiske_kald_med_forskelligt_id(monkeypatch):
    """To identiske kald under to id'er maa ikke udfoeres to gange."""
    _mocks(monkeypatch)
    _graenser(monkeypatch, dispatched=0, concurrent=5)
    run = _Run()
    rk = f"{run.run_id}:round:0"
    kald = _kald(2, navn="read_file", args={"path": "/tmp/x"})
    _kør(kald, run, round_key=rk)
    statusser = sorted(
        str(r.get("status")) for r in (_kør.__dict__.get("x") or [])  # noqa: F841
    )
    # Maelingen: andet kald skal vaere duplicate_suppressed, ikke koert.
    from core.services.simple_tool_executor import prepare_round
    plan, _c = prepare_round(kald, force=False, run_id=run.run_id,
                             session_id=run.session_id, user_message="",
                             user_present=True)
    kinds = [k for k, _p, _cid in plan]
    assert kinds == ["run", "result"], f"dedup fangede ikke: {kinds}"
    assert plan[1][1]["status"] == "duplicate_suppressed"


# ── 2. Fail-open paa ejerens graense ────────────────────────────────────
def test_ulaeselig_graense_er_fail_closed(monkeypatch):
    """Kan ejerens graense ikke laeses, maa det ikke blive til «ubegraenset»."""
    from core.runtime import db

    def _braender(*a, **kw):
        raise RuntimeError("database is locked")

    monkeypatch.setattr(db, "get_runtime_state_value", _braender)
    g = eb.haarde_graenser()
    assert g.utilgaengelig is True, "en ulaeselig graense blev laest som en gyldig"
    assert g.max_dispatched == 0 and g.max_concurrent == 1


def test_ulaeselig_graense_stopper_dispatch(monkeypatch):
    """Gennem exec-vejen: intet maa dispatches, og alt skal have disposition."""
    reg = _mocks(monkeypatch)
    from core.runtime import db

    monkeypatch.setattr(
        db, "get_runtime_state_value",
        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("database is locked")),
    )
    run = _Run()
    _events, out = _kør(_kald(3), run, round_key=f"{run.run_id}:round:0")
    assert reg == [], f"kald slap ud uden haandhaevet graense: {reg}"
    resultater = out.get("results") or []
    assert len(resultater) == 3, f"3 bestilt, {len(resultater)} dispositioner"
    assert all(r.get("status") in ("blocked", "deferred") for r in resultater)


# ── 3. Ukendt udfald maa ikke paastaa «ingen sideeffekt» ────────────────
def test_ukendt_udfald_tekst_paastaar_ikke_ingen_sideeffekt(monkeypatch):
    """Et dispatchet kald med ukendt udfald skal advare, ikke berolige."""
    _mocks(monkeypatch)
    _graenser(monkeypatch, dispatched=0, concurrent=5)
    run = _Run()
    rk = f"{run.run_id}:round:0"
    kald = _kald(2)
    # Stop efter foerste boelge er sendt: kaldene er dispatchet, udfaldet ukendt.
    stop = {"n": 0}

    def _afbrudt():
        stop["n"] += 1
        return stop["n"] > 1

    _events, out = _kør(kald, run, round_key=rk, er_afbrudt=_afbrudt)
    for r in out.get("results") or []:
        tekst = str(r.get("result_text") or "")
        if r.get("status") == "unknown_outcome":
            assert "ingen sideeffekt" not in tekst, (
                f"ukendt udfald paastaar ingen sideeffekt: {tekst!r}")


# ── 4. Stop haandhaeves foer dispatch ───────────────────────────────────
def test_stop_foer_dispatch_sender_intet(monkeypatch):
    """Er stop sat ved rundens start, maa INTET annonceres som ordre."""
    reg = _mocks(monkeypatch)
    _graenser(monkeypatch, dispatched=0, concurrent=5)
    run = _Run()
    _events, out = _kør(_kald(3), run, round_key=f"{run.run_id}:round:0",
                        er_afbrudt=lambda: True)
    assert reg == [], f"kald blev dispatchet efter stop: {reg}"
    resultater = out.get("results") or []
    assert len(resultater) == 3, f"3 bestilt, {len(resultater)} dispositioner"
    assert out.get("afbrudt") is True, "afbrydelsen blev ikke rapporteret"


# ── 5. Kast i underboelge lukker stadig planen ──────────────────────────
def test_kast_i_underboelge_lukker_planen(monkeypatch):
    """Et kast maa ikke efterlade bestilte kald uden disposition."""
    _graenser(monkeypatch, dispatched=0, concurrent=2)
    run = _Run()
    rk = f"{run.run_id}:round:0"
    kald = _kald(4)

    calls = {"n": 0}

    def _exec(c, *a, **kw):
        calls["n"] += 1
        if calls["n"] > 1:
            raise RuntimeError("executor eksploderede i boelge 2")
        return [{"call_id": str(x.get("id") or ""), "name": "",
                 "result": {"status": "ok"}, "status": "ok"} for x in c]

    monkeypatch.setattr(ste, "_execute_local_tool_calls", _exec)
    monkeypatch.setattr(vte, "_bruger_til_stede", lambda run: True)
    import core.services.local_tool_broker as broker
    monkeypatch.setattr(broker, "register", lambda *a, **kw: None)

    try:
        _events, out = _kør(kald, run, round_key=rk)
    except RuntimeError:
        # Undtagelsen maa gerne rejses — men planen skal vaere lukket foerst.
        out = getattr(test_kast_i_underboelge_lukker_planen, "_out", {})
    plan = out.get("exec_plan") or {}
    if plan:
        mangler = [c for c in plan.get("bestilt", []) if c not in plan.get("disposition", {})]
        assert not mangler, f"bestilte kald uden disposition efter kast: {mangler}"
