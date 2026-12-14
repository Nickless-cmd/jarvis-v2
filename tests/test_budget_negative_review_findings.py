"""Negative kontrakttests for reviewerfundene mod budget- og eksekveringsvejen.

Hver test afspejler et konkret reviewerfund og fungerer som kontrakt:
den skal fejle paa nuvaerende kode hvor fundet er aabent, og bestaa naar
fundet er lukket — uden at binde sig til interne implementeringsdetaljer.

Genbruger Harness-moenstret fra acceptfilen `test_budget_contract_execution_path.py`
(`run_tool_batch`, `Harness.disposition`, aegte executor paa baade server- og
lokal-vejen; kun klient og vaerktoej simuleres). Hver test bruger sit eget
unikke `run_id` (`neg-<testnavn>-<hex>`), saa ledger-raekker aldrig laekker.
"""
from __future__ import annotations

import asyncio
import inspect
import json
import uuid

import pytest

from tests.test_budget_contract_execution_path import (
    PATHS,
    Harness,
    _assert_blocked_unavailable,
    _first_attempt_unknown,
    _gate_blocks,
    _locked,
)


class NegHarness(Harness):
    """Harness fra acceptfilen med unikt per-test `run_id` samt `tool_scope`/`round_key`."""

    def __init__(self, monkeypatch, path: str, test_name: str) -> None:
        super().__init__(monkeypatch, path)
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in test_name)[:36]
        self.run.run_id = f"neg-{safe}-{self.uid}"
        self.rk = f"{self.run.run_id}:round:0"

    def go_with(
        self,
        calls: list[dict],
        *,
        tool_scope: str = "",
        round_key: str | None = None,
        er_afbrudt=None,
    ) -> dict:
        self.out = {}
        rk = round_key if round_key is not None else self.rk

        async def _main():
            async for frame in self.vte.run_tool_batch(
                calls,
                run=self.run,
                loop=asyncio.get_running_loop(),
                tool_scope=tool_scope,
                step_counter=0,
                heartbeat_interval_s=0.05,
                heartbeat_phase="agentic_tools",
                out=self.out,
                er_afbrudt=er_afbrudt,
                round_key=rk,
            ):
                for line in frame.splitlines():
                    if line.startswith("data:"):
                        self.events.append(json.loads(line[5:].strip()))

        asyncio.run(_main())
        return self.out


@pytest.fixture(params=PATHS)
def h(request, isolated_runtime, monkeypatch) -> NegHarness:
    return NegHarness(monkeypatch, request.param, request.node.name)


@pytest.fixture
def server(request, isolated_runtime, monkeypatch) -> NegHarness:
    return NegHarness(monkeypatch, "server", request.node.name)


# ── Fund 1: Reservation foer gates ───────────────────────────────────────
def test_f1_gate_rejected_call_does_not_consume_reserved_or_attempts(h):
    """Fund 1 (reservation foer gates): gate-afvist kald maa ikke forbruge reserved eller forsoeg."""
    h.limits(dispatched=3, concurrent=5)
    _gate_blocks(h, "tool_1")
    calls = h.calls(3)
    h.go(calls)
    assert h.sent == ["call_0", "call_2"]
    st = h.state()
    assert st["reserved"] == 2, f"gate-afvist kald forbrugte reserved: {st}"
    assert st["forsog"] == 2, f"gate-afvist kald forbrugte forsoeg: {st}"
    assert st["dispatched"] == 2, st


def test_f1_gate_rejection_does_not_starve_later_admitted_call(h):
    """Fund 1 (reservation foer gates): gate-afvist kald maa ikke spise dispatch-budget fra lovlige kald."""
    h.limits(dispatched=2, concurrent=5)
    _gate_blocks(h, "tool_0")
    calls = h.calls(3)
    h.go(calls)
    assert h.sent == ["call_1", "call_2"], (
        f"gate-afvist tool_0 spiste plads fra tool_2: sent={h.sent}, state={h.state()}"
    )
    st = h.state()
    assert (st["reserved"], st["dispatched"], st["forsog"]) == (2, 2, 2), st


def test_f1_dedup_and_cache_rejections_do_not_consume_budget(h):
    """Fund 1 (reservation foer gates): dedup-dublet og cache-hit maa ikke forbruge reserved eller forsoeg."""
    from core.services import agentic_tool_cache as cache

    h.limits(dispatched=5, concurrent=5)
    h.mp.setattr(
        cache,
        "get_cached_result",
        lambda name, args: (
            {"result_text": "cached output", "stored_at": "2026-12-08T00:00:00Z"}
            if name == "tool_cached"
            else None
        ),
    )
    c0 = {"id": "call_0", "function": {"name": "tool_0", "arguments": {"nonce": h.uid}}}
    c_dup = {"id": "call_dup", "function": {"name": "tool_0", "arguments": {"nonce": h.uid}}}
    c_cache = {"id": "call_cached", "function": {"name": "tool_cached", "arguments": {"nonce": h.uid}}}
    h.go([c0, c_dup, c_cache])
    assert h.sent == ["call_0"]
    st = h.state()
    assert st["reserved"] == 1, f"dedup/cache forbrugte reserved: {st}"
    assert st["forsog"] == 1, f"dedup/cache forbrugte forsoeg: {st}"
    assert st["dispatched"] == 1, st


# ── Fund 2: Afregning uden dispatch ──────────────────────────────────────
def test_f2_ledger_refuses_settlement_without_dispatch(isolated_runtime, monkeypatch):
    """Fund 2 (afregning uden dispatch): ledgeren maa ikke afregne et kald der aldrig blev dispatchet."""
    from core.services import execution_budget as eb

    run_id = f"neg-f2-ledger-{uuid.uuid4().hex[:8]}"
    rk = f"{run_id}:round:0"
    g = eb.Graenser(max_dispatched=5, max_concurrent=5, max_attempts=3, max_seconds=0.0)
    monkeypatch.setattr(eb, "haarde_graenser", lambda: g)

    eb.aabn_runde(run_id, rk, bestilt=1)
    assert eb.reserver(run_id, rk, "call_never_sent", operation_key="op_never") is True
    settled = eb.afregn(run_id, rk, call_id="call_never_sent", udfald="succeeded")
    st = eb.tilstand(run_id, rk)
    assert settled is False, f"afregn accepterede et ikke-dispatchet kald: {st}"
    assert st["settled"] <= st["dispatched"], f"settled > dispatched: {st}"
    assert (st["dispatched"], st["settled"]) == (0, 0), st
    with eb._conn() as conn:
        row = conn.execute(
            "SELECT dispatched, settled FROM execution_budget_calls "
            "WHERE run_id = ? AND round_key = ? AND call_id = ?",
            (run_id, rk, "call_never_sent"),
        ).fetchone()
    assert row is not None and tuple(row) == (0, 0), (
        f"ikke-dispatchet kald stod som afregnet i DB: {tuple(row) if row is not None else None}"
    )


def test_f2_execution_path_never_settles_undispatched_call(h):
    """Fund 2 (afregning uden dispatch): settled <= dispatched gennem hele forloebet og gate-afvist kald afregnes ikke."""
    h.limits(dispatched=5, concurrent=5)
    _gate_blocks(h, "tool_1")
    snapshots: list[tuple[int, int]] = []
    real_afregn = h.eb.afregn

    def _spy_afregn(*a, **kw):
        res = real_afregn(*a, **kw)
        st_now = h.state()
        snapshots.append((int(st_now["settled"]), int(st_now["dispatched"])))
        return res

    h.mp.setattr(h.eb, "afregn", _spy_afregn)
    h.go(h.calls(3))

    st = h.state()
    assert all(s <= d for s, d in snapshots), f"settled oversteg dispatched undervejs: {snapshots}"
    assert st["settled"] <= st["dispatched"], f"settled > dispatched ved slut: {st}"
    assert (st["dispatched"], st["settled"]) == (2, 2), st
    with h.eb._conn() as conn:
        row = conn.execute(
            "SELECT dispatched, settled FROM execution_budget_calls "
            "WHERE run_id = ? AND round_key = ? AND call_id = ?",
            (h.run.run_id, h.rk, "call_1"),
        ).fetchone()
    assert row is None or tuple(row) == (0, 0), (
        f"ikke-dispatchet call_1 stod som afregnet: {tuple(row) if row is not None else None}"
    )


# ── Fund 3: Dispatch-bogfoering der sluger fejl ──────────────────────────
def test_f3_noter_dispatch_failure_is_fail_closed(h):
    """Fund 3 (dispatch-bogfoering der sluger fejl): hvis noter_dispatch kaster, maa intet kald sendes og hvert kald faar disposition."""
    h.limits(dispatched=5, concurrent=5)
    h.mp.setattr(h.eb, "noter_dispatch", _locked)
    calls = h.calls(2)
    h.go(calls)
    assert h.sent == [], f"vaerktoej blev kaldt/sendt trods fejl i noter_dispatch: {h.sent}"
    assert not [e for e in h.events if e.get("type") == "tool_call"]
    h.assert_one_each(calls)
    for c in calls:
        disp = h.disposition(c["id"])
        assert disp.get("status") == "blocked", f"uventet disposition for {c['id']}: {disp}"


# ── Fund 4: Ugyldige ejergraenser ────────────────────────────────────────
@pytest.mark.parametrize(
    "malformed",
    [
        pytest.param({"max_dispatched": "ikke-et-tal"}, id="string_limit"),
        pytest.param({"max_dispatched": -2}, id="negative_limit"),
        pytest.param("korrupt-payload", id="non_dict_payload"),
        pytest.param({"max_concurrent": "fem"}, id="string_concurrent"),
    ],
)
def test_f4_malformed_owner_limits_fail_closed(h, malformed):
    """Fund 4 (ugyldige ejergraenser): malformed/ulaeselig graensevaerdi skal vaere fail-closed med blocked/budget_unavailable."""
    import core.runtime.db as db

    h.mp.setattr(db, "get_runtime_state_value", lambda *a, **kw: malformed)
    calls = h.calls(3)
    h.go(calls)
    _assert_blocked_unavailable(h, calls)


# ── Fund 5: call_loaded_tool i operationsnoeglen ─────────────────────────
def test_f5_two_different_wrapped_tools_get_distinct_operation_keys():
    """Fund 5 (call_loaded_tool i operationsnoeglen): to forskellige indpakkede vaerktoejer med samme ydre navn maa ikke faa samme operationsnoegle."""
    from core.services.visible_tool_exec import _logisk_operation

    # Standard OpenAI function-form
    fn_read = {
        "id": "c1",
        "function": {
            "name": "call_loaded_tool",
            "arguments": {"navn": "read_file", "argumenter": {"path": "/tmp/a"}},
        },
    }
    fn_delete = {
        "id": "c2",
        "function": {
            "name": "call_loaded_tool",
            "arguments": {"navn": "delete_file", "argumenter": {"path": "/tmp/a"}},
        },
    }
    assert _logisk_operation(fn_read) != _logisk_operation(fn_delete)

    # Flad kald-form (samme `tc.get("name")` fallback som _logisk_operation understoetter)
    flat_read = {
        "id": "c3",
        "name": "call_loaded_tool",
        "arguments": {"navn": "read_file", "argumenter": {"path": "/tmp/a"}},
    }
    flat_delete = {
        "id": "c4",
        "name": "call_loaded_tool",
        "arguments": {"navn": "delete_file", "argumenter": {"path": "/tmp/a"}},
    }
    assert _logisk_operation(flat_read) != _logisk_operation(flat_delete), (
        "to forskellige indpakkede vaerktoejer under call_loaded_tool fik samme operationsnoegle"
    )


def test_f5_call_loaded_tool_unwraps_to_same_operation_key_as_direct_call():
    """Fund 5 (call_loaded_tool i operationsnoeglen): indpakket call_loaded_tool skal udpakkes til samme operationsnoegle som direkte kald."""
    from core.services.visible_tool_exec import _logisk_operation

    direct = {
        "id": "c1",
        "function": {"name": "write_file", "arguments": {"path": "/tmp/a", "content": "x"}},
    }
    wrapped_dict = {
        "id": "c2",
        "function": {
            "name": "call_loaded_tool",
            "arguments": {"navn": "write_file", "argumenter": {"path": "/tmp/a", "content": "x"}},
        },
    }
    wrapped_json = {
        "id": "c3",
        "function": {
            "name": "call_loaded_tool",
            "arguments": {
                "navn": "write_file",
                "argumenter": json.dumps({"path": "/tmp/a", "content": "x"}),
            },
        },
    }
    wrapped_sibling = {
        "id": "c4",
        "function": {
            "name": "call_loaded_tool",
            "arguments": {"navn": "write_file", "path": "/tmp/a", "content": "x"},
        },
    }
    other = {
        "id": "c5",
        "function": {
            "name": "call_loaded_tool",
            "arguments": {"navn": "delete_file", "argumenter": {"path": "/tmp/a", "content": "x"}},
        },
    }
    k_direct = _logisk_operation(direct)
    assert _logisk_operation(wrapped_dict) == k_direct
    assert _logisk_operation(wrapped_json) == k_direct
    assert _logisk_operation(wrapped_sibling) == k_direct
    assert _logisk_operation(other) != k_direct


# ── Fund 6: ContextVar/scope foer prepare_round ──────────────────────────
def test_f6_tool_scope_contextvar_is_set_when_prepare_round_runs(h):
    """Fund 6 (ContextVar/scope foer prepare_round): tool_scope og session_id skal vaere etableret i ContextVar naar prepare_round kaldes."""
    from core.identity.workspace_context import current_session_id, set_session_id
    from core.tools.tool_scoping import current_tool_scope, reset_tool_scope, set_tool_scope

    h.limits(dispatched=5, concurrent=5)
    observed: list[tuple[str, str]] = []
    real_prepare = h.ste.prepare_round

    def _spy_prepare(*a, **kw):
        observed.append((str(current_tool_scope() or ""), str(current_session_id() or "")))
        return real_prepare(*a, **kw)

    h.mp.setattr(h.ste, "prepare_round", _spy_prepare)
    tok_scope = set_tool_scope("")
    tok_sid = set_session_id("")
    try:
        h.go_with(
            [{"id": "call_0", "function": {"name": "git_status", "arguments": {"nonce": h.uid}}}],
            tool_scope="chat",
        )
    finally:
        reset_tool_scope(tok_scope)
        tok_sid.var.reset(tok_sid)

    assert observed, "prepare_round blev aldrig kaldt"
    assert observed[0][0] == "chat", f"tool_scope var ikke sat foer prepare_round: {observed}"
    assert observed[0][1] == h.run.session_id, (
        f"session_id var ikke sat foer prepare_round: {observed}"
    )


def test_f6_chat_scope_gate_blocks_forbidden_tool_before_dispatch(h):
    """Fund 6 (ContextVar/scope foer prepare_round): chat-scope skal blokere forbudt vaerktoej i prepare_round foer dispatch."""
    from core.tools.tool_scoping import reset_tool_scope, set_tool_scope

    h.limits(dispatched=5, concurrent=5)
    tok_scope = set_tool_scope("")
    try:
        h.go_with(
            [{"id": "call_bash", "function": {"name": "bash", "arguments": {"command": "echo hi"}}}],
            tool_scope="chat",
        )
    finally:
        reset_tool_scope(tok_scope)

    assert h.sent == [], f"chat-forbudt vaerktoej slap forbi prepare_round: {h.sent}"
    assert not [e for e in h.events if e.get("type") == "tool_call"]
    st = h.state()
    assert st["dispatched"] == 0, f"chat-forbudt vaerktoej blev bogfoert som dispatchet: {st}"
    res = h.results("call_bash")
    assert res and res[0]["status"] == "gate_blocked", res


# ── Fund 7: Reconciliation kraever evidens ───────────────────────────────
def test_f7_afregn_rejects_arbitrary_nonempty_string_as_outcome(isolated_runtime, monkeypatch):
    """Fund 7 (reconciliation kraever evidens): en vilkaarlig ikke-tom streng maa ikke godkendes som udfald ved afregning."""
    from core.services import execution_budget as eb

    run_id = f"neg-f7-afregn-{uuid.uuid4().hex[:8]}"
    rk = f"{run_id}:round:0"
    g = eb.Graenser(max_dispatched=5, max_concurrent=5, max_attempts=3, max_seconds=0.0)
    monkeypatch.setattr(eb, "haarde_graenser", lambda: g)

    eb.aabn_runde(run_id, rk, bestilt=1)
    assert eb.reserver(run_id, rk, "call_0", operation_key="op_0") is True
    assert eb.noter_dispatch(run_id, rk, "call_0") is True

    rejected = False
    try:
        ok = eb.afregn(run_id, rk, call_id="call_0", udfald="det gik vist fint")
        rejected = ok is False
    except (ValueError, TypeError):
        rejected = True

    st = eb.tilstand(run_id, rk)
    assert rejected is True, f"vilkaarlig ikke-tom streng blev godkendt i afregn: {st}"
    assert st["settled"] == 0 and st["uafgjorte"] == 1, st


def test_f7_reconciliation_rejects_arbitrary_nonempty_string_as_evidence(isolated_runtime, monkeypatch):
    """Fund 7 (reconciliation kraever evidens): reconciliation af ukendt udfald maa ikke godkende en vilkaarlig ikke-tom streng som bevis."""
    from core.services import execution_budget as eb

    run_id = f"neg-f7-reconcile-{uuid.uuid4().hex[:8]}"
    rk = f"{run_id}:round:0"
    g = eb.Graenser(max_dispatched=5, max_concurrent=5, max_attempts=3, max_seconds=0.0)
    monkeypatch.setattr(eb, "haarde_graenser", lambda: g)

    eb.aabn_runde(run_id, rk, bestilt=1)
    assert eb.reserver(run_id, rk, "call_0", operation_key="op_mut") is True
    assert eb.noter_dispatch(run_id, rk, "call_0") is True

    reconcile_fns = [
        getattr(eb, name)
        for name in dir(eb)
        if callable(getattr(eb, name))
        and any(tok in name.lower() for tok in ("reconcil", "afklar", "afstem"))
    ]
    assert reconcile_fns, (
        "execution_budget mangler en eksplicit reconciliation-kontrakt med evidenskrav"
    )

    fn = reconcile_fns[0]
    sig = inspect.signature(fn)
    pool = {
        "run_id": run_id,
        "round_key": rk,
        "call_id": "call_0",
        "operation_key": "op_mut",
        "udfald": "succeeded",
        "outcome": "succeeded",
        "status": "succeeded",
        "tilstand": "succeeded",
        "bevis": "vilkaarlig streng uden verificeret bevis",
        "evidens": "vilkaarlig streng uden verificeret bevis",
        "evidence": "vilkaarlig streng uden verificeret bevis",
        "reason": "vilkaarlig streng uden verificeret bevis",
    }
    kwargs = {k: pool[k] for k in sig.parameters if k in pool}
    rejected = False
    try:
        res = fn(**kwargs)
        rejected = res is False or (isinstance(res, dict) and not res.get("ok"))
    except (ValueError, TypeError):
        rejected = True

    assert rejected is True, (
        f"reconciliation ({fn.__name__}) godkendte vilkaarlig ikke-tom streng som bevis"
    )
    st = eb.tilstand(run_id, rk)
    assert st["settled"] == 0 and st["uafgjorte"] == 1, st


# ── Fund 8: partial og unknown_outcome bevares ───────────────────────────
def test_f8_unknown_outcome_is_not_settled_and_blocks_later_round(h):
    """Fund 8 (partial og unknown_outcome bevares): unknown_outcome maa ikke afregnes som afsluttet og maa ikke genbestilles frit i naeste runde."""
    from core.tools import simple_tools

    h.limits(dispatched=10, concurrent=5, attempts=3)
    op_call_r0 = {
        "id": "call_r0",
        "function": {"name": "tool_mut", "arguments": {"target": f"/tmp/{h.uid}"}},
    }

    if h.run.local_tool_exec:
        h.client_answers = False
        real_collect = h.broker.collect_results
        h.mp.setattr(
            h.broker,
            "collect_results",
            lambda ids, *a, **kw: {cid: (None, True, "timeout") for cid in ids},
        )
    else:
        real_exec = simple_tools.execute_tool

        def _unknown_tool(name, arguments, **kw):
            h.sent.append(str(arguments.get("_runtime_tool_use_id") or ""))
            return {
                "status": "unknown_outcome",
                "outcome_unknown": True,
                "error": "forbindelsen roeg efter afsendelse",
            }

        h.mp.setattr(simple_tools, "execute_tool", _unknown_tool)
        h.mp.setattr(simple_tools, "execute_tool_force", _unknown_tool)

    h.go_with([op_call_r0], round_key=f"{h.run.run_id}:round:0")
    assert h.sent == ["call_r0"]
    assert h.disposition("call_r0").get("status") == "unknown_outcome", h.disposition("call_r0")
    st0 = h.eb.tilstand(h.run.run_id, f"{h.run.run_id}:round:0")
    assert st0["settled"] == 0 and st0["uafgjorte"] == 1, (
        f"unknown_outcome blev afregnet i stedet for at forblive uafgjort: {st0}"
    )

    # Runde 1: gendan normalt svar — samme operation under nyt id maa IKKE dispatches igen.
    if h.run.local_tool_exec:
        h.client_answers = True
        h.mp.setattr(h.broker, "collect_results", real_collect)
    else:
        h.mp.setattr(simple_tools, "execute_tool", real_exec)
        h.mp.setattr(simple_tools, "execute_tool_force", real_exec)

    op_call_r1 = {
        "id": "call_r1",
        "function": {"name": "tool_mut", "arguments": {"target": f"/tmp/{h.uid}"}},
    }
    h.go_with([op_call_r1], round_key=f"{h.run.run_id}:round:1")
    assert h.sent == ["call_r0"], (
        f"operation med unknown_outcome blev genbestilt frit i runde 1: {h.sent}"
    )
    assert h.disposition("call_r1").get("status") != "ok", h.disposition("call_r1")


def test_f8_partial_outcome_is_preserved_and_blocks_later_round(h):
    """Fund 8 (partial og unknown_outcome bevares): partial-udfald maa ikke afregnes som ren fejl og maa ikke genbestilles frit i naeste runde."""
    from core.services import execution_outcome as eo
    from core.tools import simple_tools

    h.limits(dispatched=10, concurrent=5, attempts=3)
    settled_udfald: list[str] = []
    real_afregn = h.eb.afregn

    def _spy_afregn(*a, **kw):
        settled_udfald.append(str(kw.get("udfald") or ""))
        return real_afregn(*a, **kw)

    h.mp.setattr(h.eb, "afregn", _spy_afregn)

    op_call_r0 = {
        "id": "call_r0",
        "function": {"name": "tool_mut", "arguments": {"target": f"/tmp/partial-{h.uid}"}},
    }
    if h.run.local_tool_exec:
        h.client_answers = False
        real_collect = h.broker.collect_results
        h.mp.setattr(
            h.broker,
            "collect_results",
            lambda ids, *a, **kw: {cid: ("skrev 3 af 5 raekker", True, "error") for cid in ids},
        )
        real_klassificer = eo.klassificér
        h.mp.setattr(
            eo,
            "klassificér",
            lambda **kw: eo.Udfald(
                eo.PARTIAL,
                "delvis skrivning observeret (3 af 5)",
                "non_idempotent_write",
                False,
                True,
            ),
        )
    else:
        real_exec = simple_tools.execute_tool

        def _partial_tool(name, arguments, **kw):
            h.sent.append(str(arguments.get("_runtime_tool_use_id") or ""))
            return {
                "status": "partial",
                "outcome_state": "partial",
                "partial_effect_confirmed": True,
                "error": "skrev 3 af 5 raekker foer fejl",
            }

        h.mp.setattr(simple_tools, "execute_tool", _partial_tool)
        h.mp.setattr(simple_tools, "execute_tool_force", _partial_tool)

    h.go_with([op_call_r0], round_key=f"{h.run.run_id}:round:0")
    assert h.sent == ["call_r0"]
    disp0 = h.disposition("call_r0")
    assert disp0.get("status") == "partial", (
        f"partial blev ikke bevaret i disposition (fik ren fejl/andet): {disp0}"
    )
    assert "error" not in settled_udfald and "failed" not in settled_udfald, (
        f"partial blev afregnet som ren fejl: {settled_udfald}"
    )

    # Runde 1: gendan normalt svar — samme operation maa IKKE genbestilles frit.
    if h.run.local_tool_exec:
        h.client_answers = True
        h.mp.setattr(h.broker, "collect_results", real_collect)
        h.mp.setattr(eo, "klassificér", real_klassificer)
    else:
        h.mp.setattr(simple_tools, "execute_tool", real_exec)
        h.mp.setattr(simple_tools, "execute_tool_force", real_exec)

    op_call_r1 = {
        "id": "call_r1",
        "function": {"name": "tool_mut", "arguments": {"target": f"/tmp/partial-{h.uid}"}},
    }
    h.go_with([op_call_r1], round_key=f"{h.run.run_id}:round:1")
    assert h.sent == ["call_r0"], (
        f"operation med partial-udfald blev genbestilt frit i runde 1: {h.sent}"
    )
    assert h.disposition("call_r1").get("status") != "ok", h.disposition("call_r1")


def test_f8_unknown_outcome_from_exception_blocks_later_round(h):
    """Fund 8 (partial og unknown_outcome bevares): ukendt udfald efter executor-undtagelse maa ikke genbestilles frit i naeste runde."""
    from core.tools import simple_tools

    real_collect = h.broker.collect_results
    real_exec = simple_tools.execute_tool

    calls = _first_attempt_unknown(h)

    # Gendan normal transport/vaerktoej i naeste runde
    h.mp.setattr(h.broker, "collect_results", real_collect)
    h.mp.setattr(simple_tools, "execute_tool", real_exec)
    h.mp.setattr(simple_tools, "execute_tool_force", real_exec)

    again = {"id": "call_next_round", "function": dict(calls[0]["function"])}
    h.go_with([again], round_key=f"{h.run.run_id}:round:1")
    assert h.sent == ["call_0"], (
        f"mutation med ukendt udfald blev dispatchet igen i naeste runde: {h.sent}"
    )


# ── Fund 9: Gentagne laesninger ──────────────────────────────────────────
def test_f9_repeated_read_only_calls_not_blocked_after_three_within_round(h):
    """Fund 9 (gentagne laesninger): gentagne read_only-laesninger inden for budgettet maa ikke blokeres efter 3 kald."""
    h.limits(dispatched=10, concurrent=5, attempts=3)
    for i in range(5):
        call = {
            "id": f"read_{i}",
            "function": {"name": "git_status", "arguments": {"repo": f"/tmp/{h.uid}"}},
        }
        h.go_with([call], round_key=h.rk)
    assert h.sent == [f"read_{i}" for i in range(5)], (
        f"read_only-laesninger blev blokeret efter {len(h.sent)} kald: {h.sent}"
    )
    st = h.state()
    assert (st["dispatched"], st["settled"]) == (5, 5), st


def test_f9_repeated_read_only_calls_across_rounds_not_blocked_after_three(h):
    """Fund 9 (gentagne laesninger): gentagne read_only-laesninger paa tvaers af runder maa ikke blokeres efter 3 kald."""
    h.limits(dispatched=10, concurrent=5, attempts=3)
    for i in range(5):
        call = {
            "id": f"read_r{i}",
            "function": {"name": "git_status", "arguments": {"repo": f"/tmp/{h.uid}"}},
        }
        h.go_with([call], round_key=f"{h.run.run_id}:round:{i}")
    assert h.sent == [f"read_r{i}" for i in range(5)], (
        f"read_only-laesninger paa tvaers af runder blev blokeret: {h.sent}"
    )


# ── Fund 10: blocked fra execute_tool ────────────────────────────────────
def test_f10_blocked_from_execute_tool_leaves_no_unsettled_rows_and_has_disposition(server):
    """Fund 10 (blocked fra execute_tool): et blocked-svar fra execute_tool maa ikke efterlade permanent uafgjorte ledger-raekker og skal give disposition."""
    from core.tools import simple_tools

    h = server
    h.limits(dispatched=5, concurrent=5)

    def _blocked_tool(name, arguments, **kw):
        h.sent.append(str(arguments.get("_runtime_tool_use_id") or ""))
        return {"status": "blocked", "error": "blokeret af vaerktoejspolitik"}

    h.mp.setattr(simple_tools, "execute_tool", _blocked_tool)
    h.mp.setattr(simple_tools, "execute_tool_force", _blocked_tool)

    calls = h.calls(1)
    h.go(calls)
    h.assert_one_each(calls)

    st = h.state()
    assert st["uafgjorte"] == 0, f"blocked fra execute_tool efterlod uafgjorte raekker: {st}"
    assert st["settled"] <= st["dispatched"], st
    with h.eb._conn() as conn:
        open_rows = conn.execute(
            "SELECT COUNT(*) FROM execution_budget_calls "
            "WHERE run_id = ? AND round_key = ? AND dispatched = 1 AND settled = 0",
            (h.run.run_id, h.rk),
        ).fetchone()[0]
    assert open_rows == 0, f"permanent uafgjort raekke i execution_budget_calls: {open_rows}"

    disp = h.disposition("call_0")
    assert disp.get("status") == "blocked", (
        f"forventede kanonisk disposition 'blocked', fik: {disp}"
    )
