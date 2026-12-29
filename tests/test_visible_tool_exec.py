"""Hook-parringen er en invariant — Fase 12.

`PreToolUse` fyrer foer vaerktoejet, `PostToolUse` efter. Ventetiden brugte
`asyncio.wait_for(..., timeout=...)` med `except asyncio.TimeoutError` som
ENESTE gren, saa enhver anden undtagelse fra vaerktoejs-opgaven propagerede ud
af funktionen og sprang PostToolUse-blokken over.

En hook-forfatter der aabner noget i `pre` og lukker det i `post` — et span, en
laas, en maaling — ville lække praecis dér.

MAALT: det er ALDRIG sket i produktion (nul kast paa syv dage). Det er altsaa
en strukturel invariant, ikke en observeret fejl — men den koster tre linjer,
og spec'en navngiver den.

Fejlen rejses stadig bagefter, saa kalderen ser praecis det samme som foer.
Det eneste der er aendret er at parringen holder.
"""
from __future__ import annotations

import inspect
import pytest

import core.services.visible_tool_exec as vte


def _kilde() -> str:
    return inspect.getsource(vte.run_tool_batch)


def test_kastet_fanges_saa_PostToolUse_naas():
    k = _kilde()
    i_await = k.index("await _tool_task")
    i_post = k.index("PostToolUse-hook")
    mellem = k[i_await:i_post]
    assert "except BaseException" in mellem, (
        "et kast fra vaerktoejs-opgaven springer stadig PostToolUse over — "
        "parringen brydes")


def test_fejlen_rejses_igen_EFTER_hooken():
    """Vagten maa ikke sluge fejlen. Kalderen skal se praecis det samme som
    foer; det eneste der er aendret er at parringen holder."""
    k = _kilde()
    i_post = k.index("PostToolUse-hook")
    efter = k[i_post:]
    assert "raise _tool_exc" in efter, (
        "undtagelsen bliver slugt — en fejlet tur ville se ud som en gennemfoert")
    assert efter.index("raise _tool_exc") < efter.index('out["results"]'), (
        "fejlen rejses efter at resultatet er skrevet — saa ville et tomt "
        "resultat naa kalderen foerst")


def test_timeout_grenen_er_uroert():
    """Heartbeat-loekken skal stadig kunne taale en TimeoutError uden at
    behandle den som en fejl — den ER det normale ved lange vaerktoejer."""
    k = _kilde()
    assert "except asyncio.TimeoutError:" in k
    i_to = k.index("except asyncio.TimeoutError:")
    i_be = k.index("except BaseException")
    assert i_to < i_be, "timeout-grenen skal komme foerst"


# ── HUL 4 + HUL 3: receipt-stempling pr. kald & autonomt adaptiv-loft ────

import asyncio
import sqlite3
import uuid

from core.services import execution_budget as eb
from core.services import run_autonomy_context as rac


class _DummyRun:
    def __init__(self, *, autonomous: bool = False, uid: str | None = None) -> None:
        tag = uid or uuid.uuid4().hex[:8]
        self.run_id = f"visible-vte-{tag}"
        self.session_id = f"sess-vte-{tag}"
        self.user_id = "bjorn"
        self.origin = "autonomous" if autonomous else "interactive"
        self.autonomous = autonomous
        self.local_tool_exec = False
        self.trust_all = False
        self.user_message = ""


def _isoler_budget_db(tmp_path, monkeypatch, *, max_dispatched: int = 10, max_concurrent: int = 12):
    db_path = tmp_path / f"budget-{uuid.uuid4().hex[:8]}.db"

    def _conn():
        c = sqlite3.connect(str(db_path))
        c.execute("PRAGMA busy_timeout = 5000")
        return c

    monkeypatch.setattr(eb, "_conn", _conn)
    monkeypatch.setattr(
        eb, "haarde_graenser",
        lambda: eb.Graenser(
            max_dispatched=max_dispatched,
            max_concurrent=max_concurrent,
            max_attempts=3,
            max_seconds=0.0,
        ),
    )
    monkeypatch.setattr(vte, "_bruger_til_stede", lambda _run: not bool(getattr(_run, "autonomous", False)))
    return db_path


def _koer_batch(calls: list[dict], *, run: _DummyRun, round_key: str) -> dict:
    out: dict = {}

    async def _main() -> None:
        async for _frame in vte.run_tool_batch(
            calls,
            run=run,
            loop=asyncio.get_running_loop(),
            tool_scope="",
            step_counter=0,
            heartbeat_interval_s=0.05,
            heartbeat_phase="agentic_tools",
            out=out,
            round_key=round_key,
        ):
            pass

    asyncio.run(_main())
    return out


def test_receipt_stempling_bruger_hvert_kalds_eget_prepared_dict_med_short_circuit(tmp_path, monkeypatch):
    """HUL 4: Én bølge med ét autoriseret kald + ét gate-blocked short-circuit.

    Før fixet brugte reservation-løkken stale `_pp` fra den foregående løkke
    (altså det gate-blocked resultat-dict) og stemplede aldrig det autoriserede
    kalds egen prepared-dict.
    """
    from core.services import simple_tool_executor as ste
    from core.tools import simple_tools

    _isoler_budget_db(tmp_path, monkeypatch, max_dispatched=10, max_concurrent=5)
    run = _DummyRun(autonomous=False)
    rk = f"{run.run_id}:round:0"

    tc_auth = {
        "id": "call-auth-1",
        "function": {"name": "read_file", "arguments": {"path": "/tmp/a.txt"}},
    }
    tc_blocked = {
        "id": "call-blocked-2",
        "function": {"name": "write_file", "arguments": {"path": "/tmp/b.txt", "content": "x"}},
    }
    expected_op_1, _scope_1, _eff_1, _navn_1, _idem_1 = vte._operations_kontekst(
        tc_auth, run=run, tool_scope="",
    )

    blocked_payload = {
        "tool_name": "write_file",
        "arguments": {"path": "/tmp/b.txt", "content": "x"},
        "result": {"status": "gate_blocked", "gate_type": "test_gate"},
        "result_text": "[test_gate] blocked",
        "result_text_full": "[test_gate] blocked",
        "status": "gate_blocked",
        "call_id": "call-blocked-2",
    }

    real_prepare_round = ste.prepare_round

    def _prepare_with_gate_block(calls, **kw):
        plan, controller = real_prepare_round([calls[0]], **kw)
        return [plan[0], ("result", blocked_payload, "call-blocked-2")], controller

    monkeypatch.setattr(ste, "prepare_round", _prepare_with_gate_block)

    received: list[tuple[str, dict]] = []

    def _spy_exec(name, arguments, **_kw):
        received.append((name, dict(arguments)))
        return {"status": "ok", "content": "ok"}

    monkeypatch.setattr(simple_tools, "execute_tool", _spy_exec)
    monkeypatch.setattr(simple_tools, "execute_tool_force", _spy_exec)

    _koer_batch([tc_auth, tc_blocked], run=run, round_key=rk)

    assert len(received) == 1
    name, args = received[0]
    assert name == "read_file"
    assert args.get("_runtime_tool_use_id") == "call-auth-1"
    assert args.get("_runtime_operation_key") == expected_op_1
    assert args.get("_runtime_turn_id") == run.run_id
    assert args.get("_runtime_round_key") == rk
    # Det gate-blocked resultat-dict må aldrig blive stemplet med det autoriserede kalds kvittering.
    assert "_runtime_operation_key" not in blocked_payload["arguments"]
    assert "_runtime_tool_use_id" not in blocked_payload["arguments"]


def test_receipt_stempling_adskiller_to_autoriserede_kald_i_samme_boelge(tmp_path, monkeypatch):
    """HUL 4: To autoriserede kald i samme bølge skal hver bære sit eget
    call_id og operation_key — ikke den sidste plans dict for begge."""
    from core.tools import simple_tools

    _isoler_budget_db(tmp_path, monkeypatch, max_dispatched=10, max_concurrent=5)
    run = _DummyRun(autonomous=False)
    rk = f"{run.run_id}:round:0"

    tc1 = {
        "id": "call-first-1",
        "function": {"name": "read_file", "arguments": {"path": "/tmp/first.txt"}},
    }
    tc2 = {
        "id": "call-second-2",
        "function": {"name": "read_file", "arguments": {"path": "/tmp/second.txt"}},
    }
    op1, *_ = vte._operations_kontekst(tc1, run=run, tool_scope="")
    op2, *_ = vte._operations_kontekst(tc2, run=run, tool_scope="")
    assert op1 != op2

    received_by_path: dict[str, dict] = {}

    def _spy_exec(_name, arguments, **_kw):
        received_by_path[str(arguments.get("path") or "")] = dict(arguments)
        return {"status": "ok", "content": "ok"}

    monkeypatch.setattr(simple_tools, "execute_tool", _spy_exec)
    monkeypatch.setattr(simple_tools, "execute_tool_force", _spy_exec)

    _koer_batch([tc1, tc2], run=run, round_key=rk)

    assert set(received_by_path.keys()) == {"/tmp/first.txt", "/tmp/second.txt"}
    assert received_by_path["/tmp/first.txt"].get("_runtime_tool_use_id") == "call-first-1"
    assert received_by_path["/tmp/first.txt"].get("_runtime_operation_key") == op1
    assert received_by_path["/tmp/second.txt"].get("_runtime_tool_use_id") == "call-second-2"
    assert received_by_path["/tmp/second.txt"].get("_runtime_operation_key") == op2


@pytest.mark.parametrize("count", [1, 2, 4])
def test_uafhaengige_laesninger_bevarer_alle_call_ids_og_resultater(tmp_path, monkeypatch, count):
    """One model batch must execute and return every distinct read, even at four calls."""
    from core.tools import simple_tools

    _isoler_budget_db(tmp_path, monkeypatch, max_dispatched=10, max_concurrent=5)
    run = _DummyRun(autonomous=False)
    calls = [{"id": f"read-{i}", "function": {"name": "read_file",
              "arguments": {"path": f"/tmp/read-{i}.txt"}}} for i in range(count)]
    executed = []

    def _read(_name, args, **_kw):
        executed.append((args["_runtime_tool_use_id"], args["path"]))
        return {"status": "ok", "content": args["path"]}

    monkeypatch.setattr(simple_tools, "execute_tool", _read)
    out = _koer_batch(calls, run=run, round_key=f"{run.run_id}:round:0")
    assert executed == [(f"read-{i}", f"/tmp/read-{i}.txt") for i in range(count)]
    assert [r["call_id"] for r in out["results"]] == [f"read-{i}" for i in range(count)]
    assert [r["status"] for r in out["results"]] == ["ok"] * count


def test_autonom_kontekst_saenker_rundens_adaptiv_loft_og_deles_med_ptc(tmp_path, monkeypatch):
    """HUL 3: Autonom kørsel med `set_autonomous_budget(max_tool_calls=2)`
    skal wire `adaptiv=2` ind i `aabn_runde`, sænke loftet under ejerens hårde
    grænse (10), og begrænse både top-level kald og PTC-subkald på samme runde."""
    from core.services import ptc_dispatch as pd
    from core.services.ptc_bridge import Call
    from core.tools import simple_tools

    _isoler_budget_db(tmp_path, monkeypatch, max_dispatched=10, max_concurrent=5)
    run = _DummyRun(autonomous=True)
    rk = f"{run.run_id}:round:0"

    executed: list[str] = []

    def _spy_exec(_name, arguments, **_kw):
        executed.append(str(arguments.get("path") or ""))
        return {"status": "ok", "content": "ok"}

    monkeypatch.setattr(simple_tools, "execute_tool", _spy_exec)
    monkeypatch.setattr(simple_tools, "execute_tool_force", _spy_exec)

    calls = [
        {"id": f"auto-c{i}", "function": {"name": "read_file", "arguments": {"path": f"/tmp/f{i}.txt"}}}
        for i in range(1, 4)
    ]

    tok = rac.set_autonomous(True)
    try:
        rac.set_autonomous_budget(max_tool_calls=2)
        out = _koer_batch(calls, run=run, round_key=rk)
    finally:
        rac.reset_autonomous(tok)

    st = eb.tilstand(run.run_id, rk)
    assert st["adaptiv_loft"] == 2
    assert eb.run_tilstand(run.run_id)["adaptiv_loft"] == 2
    assert len(executed) == 2
    assert out["exec_plan"]["disposition"]["auto-c3"] == {
        "status": "deferred", "reason": "budget_exhausted",
    }

    # Et PTC-subkald på samme runde skal også ramme samme adaptiv_loft (udtømt).
    monkeypatch.setattr("core.tools.tool_scoping.is_tool_allowed", lambda **_: True)
    ctx = pd.for_run(
        run_id=run.run_id, round_key=rk, session_id=run.session_id,
        tool_scope="", role="owner", mandate=run.run_id, target="server:autonomous",
        owner="bjorn", workspace="bjorn", parent_call_id="auto-c1",
    )
    ptc_called: list[str] = []
    dispatch = pd.build_dispatch(ctx, execute=lambda n, a: ptc_called.append(n) or {"status": "ok"})
    ptc_res = dispatch(Call(1, "read_file", {"path": "/tmp/ptc.txt"}))
    assert ptc_res.ok is False
    assert "budgettet" in ptc_res.error
    assert ptc_called == []


def test_adaptiv_loft_haever_aldrig_over_haard_graense(tmp_path, monkeypatch):
    """HUL 3: `med_adaptiv` må kun sænke (min). Når ejerens hårde loft er 2 og
    det autonome budget er 10, må højst 2 kald udføres."""
    from core.tools import simple_tools

    _isoler_budget_db(tmp_path, monkeypatch, max_dispatched=2, max_concurrent=5)
    run = _DummyRun(autonomous=True)
    rk = f"{run.run_id}:round:0"

    executed: list[str] = []
    monkeypatch.setattr(simple_tools, "execute_tool", lambda _n, a, **_k: executed.append(a.get("path")) or {"status": "ok"})
    monkeypatch.setattr(simple_tools, "execute_tool_force", lambda _n, a, **_k: executed.append(a.get("path")) or {"status": "ok"})

    calls = [
        {"id": f"hard-c{i}", "function": {"name": "read_file", "arguments": {"path": f"/tmp/h{i}.txt"}}}
        for i in range(1, 5)
    ]

    tok = rac.set_autonomous(True)
    try:
        rac.set_autonomous_budget(max_tool_calls=10)
        _koer_batch(calls, run=run, round_key=rk)
    finally:
        rac.reset_autonomous(tok)

    assert len(executed) == 2
    assert eb.tilstand(run.run_id, rk)["haard_loft"] == 2
    assert eb.tilstand(run.run_id, rk)["adaptiv_loft"] == 10


def test_ikke_autonom_run_er_uaendret_selv_med_efterladt_autonom_budget(tmp_path, monkeypatch):
    """HUL 3: Ikke-autonome runs må ALDRIG få sat `adaptiv_loft` — heller ikke
    hvis en ContextVar fra en tidligere autonom kørsel ikke blev nulstillet."""
    from core.tools import simple_tools

    _isoler_budget_db(tmp_path, monkeypatch, max_dispatched=10, max_concurrent=5)
    run = _DummyRun(autonomous=False)
    rk = f"{run.run_id}:round:0"

    executed: list[str] = []
    monkeypatch.setattr(simple_tools, "execute_tool", lambda _n, a, **_k: executed.append(a.get("path")) or {"status": "ok"})
    monkeypatch.setattr(simple_tools, "execute_tool_force", lambda _n, a, **_k: executed.append(a.get("path")) or {"status": "ok"})

    calls = [
        {"id": f"user-c{i}", "function": {"name": "read_file", "arguments": {"path": f"/tmp/u{i}.txt"}}}
        for i in range(1, 4)
    ]

    # Simuler et efterladt autonomt budget i konteksten mens selve kørslen er bruger-interaktiv.
    tok = rac.set_autonomous(False)
    try:
        rac.set_autonomous_budget(max_tool_calls=1)
        _koer_batch(calls, run=run, round_key=rk)
    finally:
        rac.reset_autonomous(tok)

    assert eb.tilstand(run.run_id, rk)["adaptiv_loft"] == 0
    assert len(executed) == 3
