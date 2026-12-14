"""Execution-budgettets kontrakt gennem den FAKTISKE `run_tool_batch`-vej.

Executorerne mockes IKKE. `_execute_local_tool_calls` og
`_execute_simple_tool_calls` koerer, som de staar i produktion. Kun de to ydre
graenser simuleres:

* lokal vej (`run.local_tool_exec`): KLIENTEN. Kaldet registreres i den rigtige
  broker, og svaret leveres med den rigtige `local_tool_broker.resolve` — det
  samme kald `/chat/tool_results` laver.
* server-vej (default): VAERKTOEJET (`simple_tools.execute_tool`).

Resultatformen er dermed producentens. Til reference, `_finalize_call` i
`core/services/simple_tool_executor.py`:

    return {"tool_name": name, "arguments": arguments, "result": raw_result,
            "result_text": result_text, "result_text_full": result_text_full,
            "status": raw_result.get("status", "ok"),
            "call_id": str(token.get("call_id") or "")}

og `_execute_local_tool_calls` samler dem saadan:

    for kind, payload, call_id in plan:
        if kind == "skip":   continue
        if kind == "result": results.append(payload); continue   # gate/dublet
        ...
        results.append(_finalize_call(payload, raw, ...))

Den ene test der aendrer formen, FJERNER et felt (`call_id`); ingen tilfoejer et.
"""
import asyncio
import json
import sqlite3
import threading
import uuid

import pytest

PATHS = ["server", "local"]


class Harness:
    """En koersel + observerbar tilstand: hvad der faktisk forlod serveren."""

    def __init__(self, monkeypatch, path: str) -> None:
        from core.services import execution_budget as eb
        from core.services import local_tool_broker as broker
        from core.services import simple_tool_executor as ste
        from core.services import visible_tool_exec as vte
        from core.tools import simple_tools

        self.mp, self.eb, self.vte, self.ste, self.broker = monkeypatch, eb, vte, ste, broker
        uid = uuid.uuid4().hex[:8]
        self.uid = uid

        class _Run:
            run_id = f"visible-contract-{uid}"
            session_id = f"sess-{uid}"
            user_id = "bjorn"
            origin = "interactive"
            autonomous = False
            local_tool_exec = path == "local"
            trust_all = False
            user_message = ""

        self.run = _Run()
        self.rk = f"{self.run.run_id}:round:0"
        self.sent: list[str] = []          # call_id'er der naaede ud
        self.tool_arguments: list[dict] = []
        self.client_answers = True
        self.events: list[dict] = []
        self.out: dict = {}
        monkeypatch.setattr(vte, "_bruger_til_stede", lambda run: True)

        real_register = broker.register

        def _register(call_id, **kw):
            pending = real_register(call_id, **kw)
            self.sent.append(call_id)
            if self.client_answers:
                broker.resolve(call_id, f"output {call_id}", session_id=kw["session_id"])
            return pending

        monkeypatch.setattr(broker, "register", _register)

        def _tool(name, arguments, **kw):
            self.sent.append(str(arguments.get("_runtime_tool_use_id") or ""))
            self.tool_arguments.append(dict(arguments))
            return {"status": "ok", "text": f"output {name}"}

        monkeypatch.setattr(simple_tools, "execute_tool", _tool)
        monkeypatch.setattr(simple_tools, "execute_tool_force", _tool)

    def calls(self, n: int) -> list[dict]:
        return [
            {"id": f"call_{i}",
             "function": {"name": f"tool_{i}", "arguments": {"nonce": f"{self.uid}-{i}"}}}
            for i in range(n)
        ]

    def limits(self, *, dispatched=0, concurrent=5, attempts=3) -> None:
        g = self.eb.Graenser(max_dispatched=dispatched, max_concurrent=concurrent,
                             max_attempts=attempts, max_seconds=0.0)
        self.mp.setattr(self.eb, "haarde_graenser", lambda: g)

    def go(self, calls, *, er_afbrudt=None) -> dict:
        self.out = {}

        async def _main():
            async for frame in self.vte.run_tool_batch(
                calls, run=self.run, loop=asyncio.get_running_loop(), tool_scope="",
                step_counter=0, heartbeat_interval_s=0.05,
                heartbeat_phase="agentic_tools", out=self.out,
                er_afbrudt=er_afbrudt, round_key=self.rk,
            ):
                for line in frame.splitlines():
                    if line.startswith("data:"):
                        self.events.append(json.loads(line[5:].strip()))

        asyncio.run(_main())
        return self.out

    def state(self) -> dict:
        return self.eb.tilstand(self.run.run_id, self.rk)

    def results(self, call_id: str) -> list[dict]:
        return [r for r in self.out.get("results") or [] if r.get("call_id") == call_id]

    def disposition(self, call_id: str) -> dict:
        return (self.out.get("exec_plan") or {}).get("disposition", {}).get(call_id) or {}

    def assert_one_each(self, calls) -> None:
        """Praecis ét resultat og én disposition pr. bestilt id."""
        results = self.out.get("results") or []
        ids = sorted(str(r.get("call_id") or "") for r in results)
        wanted = sorted({c["id"] for c in calls})
        assert ids == wanted, [(r.get("call_id"), r.get("status")) for r in results]
        assert sorted(self.out["exec_plan"]["disposition"]) == wanted


@pytest.fixture(params=PATHS)
def h(request, isolated_runtime, monkeypatch):
    return Harness(monkeypatch, request.param)


@pytest.fixture
def local(isolated_runtime, monkeypatch):
    return Harness(monkeypatch, "local")


def _locked(*a, **kw):
    raise sqlite3.OperationalError("database is locked")


def _assert_blocked_unavailable(h, calls):
    assert h.sent == [], f"dispatchet uden budgethaandhaevelse: {h.sent}"
    assert not [e for e in h.events if e.get("type") == "tool_call"]
    h.assert_one_each(calls)
    got = [(h.disposition(c["id"]).get("status"), h.disposition(c["id"]).get("reason"))
           for c in calls]
    assert got == [("blocked", "budget_unavailable")] * len(calls), got


def test_servervejen_stempler_receipt_binding_foer_gatewayen(
    isolated_runtime, monkeypatch,
):
    """Mutation: fjern metadata-stemplingen mellem reservation og gateway."""
    h = Harness(monkeypatch, "server")
    h.limits(dispatched=1)
    call = h.calls(1)[0]

    h.go([call])

    assert len(h.tool_arguments) == 1
    args = h.tool_arguments[0]
    op_key, scope, _eff, _name, _idem = h.vte._operations_kontekst(
        call, run=h.run, tool_scope="",
    )
    assert args["_runtime_tool_use_id"] == "call_0"
    assert args["_runtime_operation_key"] == op_key
    assert args["_runtime_owner"] == scope["owner"]
    assert args["_runtime_workspace"] == scope["workspace"]
    assert args["_runtime_execution_target"] == scope["target"]
    assert args["_runtime_mandate"] == scope["mandate"]
    assert args["_runtime_turn_id"] == h.run.run_id
    assert args["_runtime_round_key"] == h.rk


# ── 1. Databasefejl ──────────────────────────────────────────────────────
def test_db_ledger_cannot_be_opened(h):
    h.mp.setattr(h.eb, "aabn_runde", _locked)
    h.mp.setattr(h.eb, "genaabn_runde", _locked)
    calls = h.calls(3)
    h.go(calls)
    _assert_blocked_unavailable(h, calls)


def test_db_only_open_fails_is_reported_as_unavailable_not_exhausted(h):
    """Forbigaaende laas paa `aabn_runde` alene: `genaabn_runde` er en UPDATE der
    rammer nul raekker uden at kaste. Ledgeren findes ikke."""
    h.mp.setattr(h.eb, "aabn_runde", _locked)
    calls = h.calls(3)
    h.go(calls)
    _assert_blocked_unavailable(h, calls)


def test_db_reserve_raises(h):
    h.limits()
    h.mp.setattr(h.eb, "reserver", _locked)
    calls = h.calls(4)
    h.go(calls)
    _assert_blocked_unavailable(h, calls)


def test_db_reserve_raises_after_a_refusal_gives_one_result_each(h):
    h.limits()
    answers = iter([False])

    def _reserve(*a, **kw):
        for answer in answers:
            return answer
        _locked()

    h.mp.setattr(h.eb, "reserver", _reserve)
    calls = h.calls(3)
    h.go(calls)
    assert h.sent == []
    h.assert_one_each(calls)


def test_db_owner_limits_unreadable_does_not_lift_the_limit(h):
    """Ejeren har autoriseret 2. Laesningen af graensen rammer en laast DB."""
    import core.runtime.db as db

    h.mp.setattr(db, "get_runtime_state_value", lambda *a, **kw: {"max_dispatched": 2})
    assert h.eb.haarde_graenser().max_dispatched == 2   # opsaetningen virker
    h.mp.setattr(db, "get_runtime_state_value", _locked)
    h.go(h.calls(4))
    assert len(h.sent) <= 2, f"IO-fejl ophaevede ejerens loft paa 2: {h.sent}"


# ── 2. Budgetudtoemning ──────────────────────────────────────────────────
def test_budget_8_ordered_wave_3_budget_4(h):
    h.limits(dispatched=4, concurrent=3)
    calls = h.calls(8)
    h.go(calls)
    assert h.sent == ["call_0", "call_1", "call_2", "call_3"]
    st = h.state()
    assert (st["reserved"], st["dispatched"], st["settled"], st["uafgjorte"]) == (4, 4, 4, 0)
    h.assert_one_each(calls)
    assert [h.disposition(c["id"])["status"] for c in calls] == ["ok"] * 4 + ["deferred"] * 4


def test_budget_no_recursion_once_exhausted(h):
    h.limits(dispatched=4, concurrent=3)
    real = h.vte.run_tool_batch
    left_at_entry: list[int] = []

    def _spy(*a, **kw):
        left_at_entry.append(h.eb.resterende(h.run.run_id, h.rk))
        return real(*a, **kw)

    h.mp.setattr(h.vte, "run_tool_batch", _spy)
    h.go(h.calls(8))
    # Foerste indgang er hovedrunden (ingen ledger endnu: -1).
    assert 0 not in left_at_entry, f"ny boelge efter udtoemning: {left_at_entry}"


# ── 3. Cancellation ──────────────────────────────────────────────────────
def test_cancel_before_next_dispatch_inside_a_wave(h):
    """Stop trykkes mens kald 1 er sendt/koerer. Kald 2 maa ikke sendes."""
    h.limits(concurrent=3)
    h.go(h.calls(3), er_afbrudt=lambda: len(h.sent) >= 1)
    assert h.sent == ["call_0"], f"dispatch fortsatte efter stop: {h.sent}"


def test_cancel_at_wave_boundary_dispatches_no_more(h):
    h.limits(concurrent=3)
    calls = h.calls(8)
    h.go(calls, er_afbrudt=lambda: len(h.sent) >= 3)
    assert h.sent == ["call_0", "call_1", "call_2"]
    assert h.state()["dispatched"] == 3
    h.assert_one_each(calls)
    assert {h.disposition(c["id"])["status"] for c in calls[3:]} == {"cancelled"}


def test_cancel_at_wave_boundary_is_reported_to_the_caller(h):
    """`visible_runs` bryder kun agentic-loekken paa `out["afbrudt"]`."""
    h.limits(concurrent=3)
    h.go(h.calls(8), er_afbrudt=lambda: len(h.sent) >= 3)
    assert h.out.get("afbrudt") is True


def test_cancel_before_first_dispatch_cancels_every_ordered_call(h):
    h.limits(concurrent=3)
    calls = h.calls(8)
    h.go(calls, er_afbrudt=lambda: True)
    assert h.sent == []
    h.assert_one_each(calls)
    got = [h.disposition(c["id"])["status"] for c in calls]
    assert got == ["cancelled"] * 8, got


def test_cancel_before_first_dispatch_is_reported_to_the_caller(h):
    h.go(h.calls(2), er_afbrudt=lambda: True)
    assert h.out.get("afbrudt") is True


def test_cancel_while_waiting_closes_the_whole_round(local):
    h = local
    h.limits(concurrent=3)
    h.client_answers = False
    release = threading.Timer(1.5, h.broker.cancel_session, args=(h.run.session_id,))
    release.start()
    try:
        calls = h.calls(8)
        h.go(calls, er_afbrudt=lambda: len(h.sent) >= 3)
    finally:
        release.cancel()
    assert h.out.get("afbrudt") is True
    assert len(h.sent) == 3
    h.assert_one_each(calls)
    got = [h.disposition(c["id"])["status"] for c in calls]
    assert got == ["unknown_outcome"] * 3 + ["cancelled"] * 5, got


# ── 4. Dubletter og gate-afvisninger ─────────────────────────────────────
def _twice(h) -> list[dict]:
    one = h.calls(1)[0]
    return [one, {**one, "function": dict(one["function"])}]


def test_duplicate_call_id_is_reserved_and_dispatched_once(h):
    h.limits()
    h.go(_twice(h))
    assert h.sent == ["call_0"]
    st = h.state()
    assert (st["reserved"], st["dispatched"], st["settled"]) == (1, 1, 1)


def test_duplicate_call_id_does_not_overwrite_the_executed_outcome(h):
    h.limits()
    settled_as: list[str] = []
    real = h.eb.afregn

    def _spy(*a, **kw):
        settled_as.append(kw["udfald"])
        return real(*a, **kw)

    h.mp.setattr(h.eb, "afregn", _spy)
    h.go(_twice(h))
    assert h.sent == ["call_0"]
    assert h.disposition("call_0").get("status") == "ok", h.disposition("call_0")
    assert settled_as == ["ok"], settled_as


def test_duplicate_operation_does_not_count_as_executed(h):
    """Samme arbejde under to id'er: dedup-gaten afviser nr. 2."""
    h.limits()
    a = h.calls(1)[0]
    b = {"id": "call_again", "function": dict(a["function"])}
    h.go([a, b])
    assert h.sent == ["call_0"]
    assert h.results("call_again")[0]["status"] == "duplicate_suppressed"
    st = h.state()
    assert st["settled"] == st["dispatched"] == 1, st


def _gate_blocks(h, tool: str) -> None:
    """Rigtig `_prepare_call`; kun commit-gatens dom styres."""
    from core.services import commit_gate_arbiter as arbiter

    real = arbiter.evaluate_commit_gates

    class _Verdict:
        blocked, reason, gate_type, soft_warn = True, "nej (test)", "decision_gate", ""

    h.mp.setattr(arbiter, "evaluate_commit_gates",
                 lambda **kw: _Verdict() if kw["name"] == tool else real(**kw))


def test_gate_rejected_result_does_not_look_successful(h):
    h.limits()
    _gate_blocks(h, "tool_1")
    calls = h.calls(3)
    h.go(calls)
    assert h.sent == ["call_0", "call_2"]
    h.assert_one_each(calls)
    result = h.results("call_1")[0]
    assert result["status"] == "gate_blocked"
    assert result["result"]["status"] == "gate_blocked"
    assert h.disposition("call_1")["status"] != "ok"


def test_gate_rejected_call_does_not_count_as_executed_in_ledger(h):
    h.limits()
    _gate_blocks(h, "tool_1")
    h.go(h.calls(3))
    st = h.state()
    assert st["dispatched"] == 2
    assert st["settled"] == 2, f"settled={st['settled']} > dispatched={st['dispatched']}"


def test_hook_blocked_call_gets_exactly_one_blocked_result(h):
    h.limits()
    from core.services import lifecycle_hooks as lh

    h.mp.setattr(lh, "WIRED_EVENTS", {"PreToolUse"})
    h.mp.setattr(lh, "hooks_for", lambda ev: [{"id": "x"}])

    async def _fire(ev, payload, **kw):
        return {"action": "block", "message": "nej"} if payload.get("tool") == "tool_1" else {}

    h.mp.setattr(lh, "fire_async", _fire)
    calls = h.calls(3)
    h.go(calls)
    assert h.sent == ["call_0", "call_2"]
    h.assert_one_each(calls)
    assert h.disposition("call_1")["status"] == "blocked"


# ── 5. Identitetsbaseret settlement ──────────────────────────────────────
def test_settlement_through_real_producer(h):
    h.limits()
    h.go(h.calls(1))
    assert h.results("call_0")[0]["status"] == "ok"
    st = h.state()
    assert (st["dispatched"], st["settled"], st["uafgjorte"]) == (1, 1, 0)


def test_settlement_hits_the_right_call_when_results_are_reordered(h):
    """Resultaterne vendes om; afregningen skal foelge id, ikke position."""
    h.limits()
    name = "_execute_local_tool_calls" if h.run.local_tool_exec else "_execute_simple_tool_calls"
    real = getattr(h.ste, name)
    h.mp.setattr(h.ste, name, lambda *a, **kw: list(reversed(real(*a, **kw)))[:1])
    h.go(h.calls(2))      # kun call_1's resultat overlever
    with h.eb._conn() as conn:
        rows = dict(conn.execute(
            "SELECT call_id, settled FROM execution_budget_calls WHERE run_id = ?",
            (h.run.run_id,)).fetchall())
    assert rows == {"call_0": 0, "call_1": 1}


def _strip_call_id(h) -> None:
    """Genskab den gamle producentfejl: samme resultat, uden `call_id`."""
    name = "_execute_local_tool_calls" if h.run.local_tool_exec else "_execute_simple_tool_calls"
    real = getattr(h.ste, name)
    h.mp.setattr(h.ste, name, lambda *a, **kw: [
        {k: v for k, v in r.items() if k != "call_id"} for r in real(*a, **kw)])


def test_result_without_call_id_cannot_be_settled(h):
    h.limits()
    _strip_call_id(h)
    h.go(h.calls(1))
    st = h.state()
    assert (st["dispatched"], st["settled"], st["uafgjorte"]) == (1, 0, 1)
    assert h.disposition("call_0") == {"status": "unknown_outcome", "reason": "no_result"}


def test_dispatched_call_without_result_is_never_described_as_not_dispatched(h):
    h.limits()
    _strip_call_id(h)
    h.go(h.calls(1))
    assert h.sent == ["call_0"]
    texts = [r["result_text"] for r in h.results("call_0")]
    assert texts and not any(
        "ikke dispatchet" in t or "ingen sideeffekt" in t for t in texts), texts


# ── 6. Ukendt udfald ─────────────────────────────────────────────────────
def _executor_dies_after_dispatch(h) -> None:
    """Kast ved den ydre graense, EFTER at kaldet er sendt."""
    def _boom(*a, **kw):
        raise RuntimeError("forbindelsen doede")

    if h.run.local_tool_exec:
        h.mp.setattr(h.broker, "collect_results", _boom)
        return
    from core.tools import simple_tools
    inner = simple_tools.execute_tool

    def _tool(name, arguments, **kw):
        inner(name, arguments)
        _boom()

    h.mp.setattr(simple_tools, "execute_tool", _tool)
    h.mp.setattr(simple_tools, "execute_tool_force", _tool)


def _first_attempt_unknown(h) -> list[dict]:
    h.limits()
    _executor_dies_after_dispatch(h)
    calls = h.calls(1)
    with pytest.raises(RuntimeError, match="doede"):
        h.go(calls)
    assert h.sent == ["call_0"]
    assert h.disposition("call_0")["status"] == "unknown_outcome"
    st = h.state()
    assert (st["dispatched"], st["settled"], st["uafgjorte"]) == (1, 0, 1)
    return calls


def test_unknown_outcome_same_call_id_is_not_dispatched_again(h):
    calls = _first_attempt_unknown(h)
    assert h.eb.reserver(h.run.run_id, h.rk, "call_0") is False
    h.go(calls)
    assert h.sent == ["call_0"]


def test_unknown_outcome_replay_is_not_reported_as_without_side_effect(h):
    calls = _first_attempt_unknown(h)
    h.go(calls)
    text = h.results("call_0")[0]["result_text"]
    assert "ingen sideeffekt" not in text and "IKKE dispatchet" not in text, text


def test_unknown_outcome_same_operation_under_new_id_is_not_dispatched(h):
    """FORTOLKNING: «almindelig gentagelse» = samme vaerktoej+argumenter i samme
    runde. `reserver` tillader det i dag op til `max_attempts`."""
    calls = _first_attempt_unknown(h)
    again = {"id": "call_new", "function": dict(calls[0]["function"])}
    try:
        h.go([again])
    except RuntimeError:
        pass
    assert h.sent == ["call_0"], f"mutationen blev sendt igen: {h.sent}"


def test_executor_dies_in_second_wave_still_closes_the_round_plan(h):
    h.limits(concurrent=2)
    name = "_execute_local_tool_calls" if h.run.local_tool_exec else "_execute_simple_tool_calls"
    real = getattr(h.ste, name)
    waves: list[int] = []

    def _second_wave_dies(*a, **kw):
        waves.append(1)
        if len(waves) == 2:
            raise RuntimeError("boelge 2 doede")
        return real(*a, **kw)

    h.mp.setattr(h.ste, name, _second_wave_dies)
    calls = h.calls(6)
    with pytest.raises(RuntimeError, match="boelge 2"):
        h.go(calls)
    plan = h.out.get("exec_plan")
    assert plan, "rundens plan blev aldrig udleveret: hovedrunden blev sprunget over"
    assert sorted(plan["disposition"]) == [c["id"] for c in calls]
