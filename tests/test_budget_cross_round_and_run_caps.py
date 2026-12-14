"""Verifikation af Trin 3 (operationstilstand på tværs af runder), Trin 4
(run-niveau budgetlofter + særskilte per-round/ancestor/shared-budgetter) og
Trin 5 (`duplicate_suppressed` skjuler aldrig et andet kalds ukendte udfald).
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
import uuid

import pytest

from core.services import execution_budget as eb
from core.services import visible_tool_exec as vte


@pytest.fixture(autouse=True)
def _isoleret_db(tmp_path, monkeypatch):
    db = tmp_path / "budget_cross_round.db"

    def _conn():
        c = sqlite3.connect(str(db))
        c.execute("PRAGMA busy_timeout = 5000")
        return c

    monkeypatch.setattr(eb, "_conn", _conn)
    yield


def _rid(prefix: str = "run") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


def _completed_receipt(run, rk, call_id, op_key, scope, *, target_call, target_op):
    payload = {
        "tool": "verify_file_contains", "status": "ok", "run_id": run,
        "round_key": rk, "tool_use_id": call_id, "call_id": call_id,
        "operation_key": op_key, "owner": scope.get("owner", ""),
        "workspace": scope.get("workspace", ""),
        "execution_target": scope.get("target", ""),
        "mandate": scope.get("mandate", ""),
        "reconciliation_evidence": {
            "target_call_id": target_call,
            "target_operation_key": target_op,
            "conclusion": "confirmed_absent",
            "detail": "verificeret ikke skrevet",
        },
    }
    with eb._conn() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "kind TEXT NOT NULL, payload_json TEXT NOT NULL, created_at TEXT NOT NULL)"
        )
        conn.execute(
            "INSERT INTO events(kind, payload_json, created_at) VALUES (?,?,?)",
            ("tool.completed", json.dumps(payload), "2026-12-08T12:00:00+00:00"),
        )


# ── Trin 3: Afgrænset operationsnøgle & cross-round unknown_outcome ──────


def test_operationsnoegle_overlever_round_men_binder_scope():
    k1, s1 = eb.byg_operationsnoegle(
        "write_file", {"path": "/a", "_runtime_tool_use_id": "c1"},
        owner="bjorn", workspace="bjorn", target="server:interactive",
        session_id="s1", mandate="run-1", tool_scope="all",
    )
    k2, _ = eb.byg_operationsnoegle(
        "write_file", {"path": "/a", "_runtime_tool_use_id": "c2"},
        owner="bjorn", workspace="bjorn", target="server:interactive",
        session_id="s1", mandate="run-1", tool_scope="all",
    )
    assert k1 == k2, "runtime-stempler må ikke ændre operationsnøglen"
    assert s1["mandate"] == "run-1"

    # Andet mandat (to selvstændige, autoriserede mutationer) giver anden nøgle.
    k_andet_mandat, _ = eb.byg_operationsnoegle(
        "write_file", {"path": "/a"},
        owner="bjorn", workspace="bjorn", target="server:interactive",
        session_id="s1", mandate="run-2", tool_scope="all",
    )
    assert k_andet_mandat != k1

    # Andet target (local vs server) eller anden ejer giver anden nøgle.
    k_lokal, _ = eb.byg_operationsnoegle(
        "write_file", {"path": "/a"},
        owner="bjorn", workspace="bjorn", target="local:interactive",
        session_id="s1", mandate="run-1", tool_scope="all",
    )
    assert k_lokal != k1

    k_anden_ejer, _ = eb.byg_operationsnoegle(
        "write_file", {"path": "/a"},
        owner="michelle", workspace="michelle", target="server:interactive",
        session_id="s1", mandate="run-1", tool_scope="all",
    )
    assert k_anden_ejer != k1


def test_ukendt_udfald_blokerer_genkoersel_paa_tvaers_af_runder_og_nyt_id():
    """Et uafklaret ukendt udfald i runde 0 skal blokere runde 1 + nyt call_id
    for både erklærede writes og ukendte effektklasser — indtil reconciliation."""
    run = _rid()
    rk0, rk1 = f"{run}:round:0", f"{run}:round:1"
    eb.aabn_runde(run, rk0, bestilt=1)
    op, scope = eb.byg_operationsnoegle(
        "custom_unknown_tool", {"x": 1},
        owner="bjorn", workspace="bjorn", target="server", mandate=run,
    )
    eff = eb.effektklasse("custom_unknown_tool", {"x": 1})
    assert eff == "unknown"  # konservativt behandlet som skrivende

    assert eb.reserver(run, rk0, "call_0", operation_key=op,
                       effect_class=eff, operation_scope=scope) is True
    assert eb.noter_dispatch(run, rk0, "call_0") is True
    assert eb.noter_ukendt_udfald(run, rk0, "call_0", grund="timeout") is True

    # Ny agentisk runde + nyt call_id må IKKE give adgang.
    eb.aabn_runde(run, rk1, bestilt=1)
    assert eb.reserver(run, rk1, "call_1", operation_key=op,
                       effect_class=eff, operation_scope=scope) is False
    op_st = eb.operation_tilstand(run, call_id="call_1", operation_key=op)
    assert op_st["uafklaret_ukendt"] is True
    assert op_st["uafklaret_call_id"] == "call_0"

    # Reconciliation uden struktureret evidens (inkl. vilkårlig streng, forkert call_id
    # eller selv-reference) afvises; kun faktisk receipt/identitet frigiver operationen.
    with pytest.raises(ValueError):
        eb.afklar_operation(run, op, evidens="")
    with pytest.raises(ValueError):
        eb.afklar_operation(run, op, evidens="verificeret ikke skrevet")
    with pytest.raises(ValueError):
        eb.afklar_operation(run, op, evidens={"call_id": "call_0", "receipt_id": "call_0", "verified_by": "owner"})
    # En fri streng der ikke findes i ledgeren er ikke bevis.
    # Verifikations-rækken er en SEPARAT, afsluttet operation. Dens completed-
    # event er receipt-kilden; målforbindelsen bæres eksplicit i evidensen.
    assert eb.reserver(run, rk1, "verify-1", operation_key="verify-op",
                       effect_class="read_only", operation_scope=scope) is True
    assert eb.noter_dispatch(run, rk1, "verify-1") is True
    assert eb.afregn(run, rk1, call_id="verify-1", udfald="ok") is True
    _completed_receipt(
        run, rk1, "verify-1", "verify-op", scope,
        target_call="call_0", target_op=op,
    )
    with pytest.raises(ValueError):
        eb.afklar_operation(
            run, op,
            evidens=eb.ReconciliationEvidens(
                call_id="call_0", receipt_id="verify-read-9",
                receipt_operation_key="verify-op", verified_by="bjorn",
                detalje="verificeret ikke skrevet",
            ),
        )

    # Rigtig receipt, forkert call_id → ingen raekke rammes.
    assert eb.afklar_operation(
        run, op,
        evidens=eb.ReconciliationEvidens(
            call_id="forkert_id", receipt_id="verify-1",
            receipt_operation_key="verify-op", verified_by="bjorn",
            detalje="verificeret ikke skrevet",
        ),
    ) == 0
    assert eb.afklar_operation(
        run, op,
        evidens=eb.ReconciliationEvidens(
            call_id="call_0",
            receipt_id="verify-1",
            receipt_operation_key="verify-op",
            verified_by="bjorn",
            konklusion="confirmed_absent",
            detalje="verificeret ikke skrevet",
        ),
    ) == 1
    assert eb.reserver(run, rk1, "call_1", operation_key=op,
                       effect_class=eff, operation_scope=scope) is True


def test_uafklaret_udfald_blokerer_mutation_indtil_reconciliation(monkeypatch):
    """Et uafklaret ukendt udfald blokerer replay af en MUTATION, og kun en
    faktisk kvitteringsraekke aabner for den.

    Rettet ved integrationen 8/12-2026. Testen brugte oprindeligt en
    ``read_file`` og kraevede at replay blev blokeret UBETINGET. Det strider mod
    den kontrakt ledgeren faktisk haandhaever: en beviseligt ``read_only``
    operation (baade den tidligere raekke og det nye kald) maa gentages, fordi
    der ikke kan vaere nogen sideeffekt at gentage over. Den lempelse er daekket
    af ``tests/test_execution_budget.py::test_unknown_outcome_blokerer_mutation_men_ikke_read_only_eller_idempotensnoegle``.
    Sikkerhedsegenskaben her — at en mutation ikke maa gentages automatisk, og
    ikke kan omdoebes til laesning for at slippe igennem — er uaendret.
    """
    monkeypatch.setattr(eb, "haarde_graenser", lambda: eb.Graenser(
        max_dispatched=0, max_concurrent=5, max_attempts=2, max_seconds=0.0,
    ))
    run = _rid()
    rk0, rk1, rk2 = f"{run}:round:0", f"{run}:round:1", f"{run}:round:2"
    op, scope = eb.byg_operationsnoegle(
        "write_file", {"path": "/tmp/foo"},
        owner="bjorn", workspace="bjorn", target="server", mandate=run,
    )
    eff = eb.effektklasse("write_file", {"path": "/tmp/foo"})
    assert not eb.er_laesende(eff), f"forudsaetning: mutation, fik {eff!r}"

    eb.aabn_runde(run, rk0, bestilt=2)
    assert eb.reserver(run, rk0, "c0", operation_key=op,
                       effect_class=eff, operation_scope=scope) is True
    eb.noter_dispatch(run, rk0, "c0")
    eb.noter_ukendt_udfald(run, rk0, "c0", grund="timeout")

    # En mutation hvis udfald vi ikke kender maa ikke gentages automatisk; kun
    # eksplicit reconciliation med en faktisk kvittering aabner for den.
    eb.aabn_runde(run, rk1, bestilt=1)
    assert eb.reserver(run, rk1, "c1", operation_key=op,
                       effect_class=eff, operation_scope=scope) is False

    assert eb.reserver(run, rk1, "verify-1", operation_key="verify-op",
                       effect_class="read_only", operation_scope=scope) is True
    assert eb.noter_dispatch(run, rk1, "verify-1") is True
    assert eb.afregn(run, rk1, call_id="verify-1", udfald="ok") is True
    _completed_receipt(
        run, rk1, "verify-1", "verify-op", scope,
        target_call="c0", target_op=op,
    )

    # Efter reconciliation maa kaldet gentages inden for det autoriserede budget...
    # Beviset skal vaere en FAKTISK raekke i ledgeren — ikke en fri streng, og ikke
    # det fejlede call_id selv.
    with pytest.raises(ValueError):
        eb.afklar_operation(
            run, op,
            evidens=eb.ReconciliationEvidens(
                call_id="c0", receipt_id="c0", receipt_operation_key="verify-op",
                verified_by="bjorn", konklusion="confirmed_absent",
                detalje="timeout, intet skrevet",
            ),
        )  # receipt_id == call_id er selv-reference og afvises
    assert eb.afklar_operation(
        run, op,
        evidens=eb.ReconciliationEvidens(
            call_id="c0", receipt_id="verify-1", receipt_operation_key="verify-op",
            verified_by="bjorn",
            konklusion="confirmed_absent", detalje="timeout, intet skrevet",
        ),
    ) == 1
    # Efter reconciliation maa kaldet gentages — forsoeg 2 af 2.
    assert eb.reserver(run, rk1, "c1", operation_key=op,
                       effect_class=eff, operation_scope=scope) is True
    # ...men IKKE ubegraenset: forsøgsgraensen gaelder stadig paa tvaers af runder.
    eb.aabn_runde(run, rk2, bestilt=1)
    assert eb.reserver(run, rk2, "c2", operation_key=op,
                       effect_class=eff, operation_scope=scope) is False


# ── Trin 4: Budgetloft pr. RUN + særskilte per-round og ancestor/shared ──


def test_max_dispatched_gaelder_pr_run_paa_tvaers_af_runder(monkeypatch):
    """Loft 4 må give højst 4 på tværs af 10 runder — aldrig 40."""
    monkeypatch.setattr(eb, "haarde_graenser", lambda: eb.Graenser(
        max_dispatched=4, max_concurrent=3, max_attempts=3, max_seconds=0.0,
    ))
    run = _rid()
    total = 0
    for r in range(5):
        rk = f"{run}:round:{r}"
        eb.aabn_runde(run, rk, bestilt=3)
        for j in range(3):
            if eb.reserver(run, rk, f"r{r}_c{j}"):
                total += 1
    assert total == 4
    assert eb.run_tilstand(run)["reserved"] == 4
    assert eb.resterende(run, f"{run}:round:4") == 0


def test_max_seconds_gaelder_pr_run_og_nulstilles_ikke_af_ny_runde(monkeypatch):
    monkeypatch.setattr(eb, "haarde_graenser", lambda: eb.Graenser(
        max_dispatched=10, max_concurrent=5, max_attempts=3, max_seconds=60.0,
    ))
    run = _rid()
    rk0, rk1 = f"{run}:round:0", f"{run}:round:1"
    eb.aabn_runde(run, rk0, bestilt=1)
    with eb._conn() as conn:
        eb._ensure(conn)
        conn.execute(
            "UPDATE execution_budget_runs SET aabnet_at = datetime('now', '-120 seconds') "
            "WHERE run_id = ?",
            (run,),
        )
        conn.commit()
    eb.aabn_runde(run, rk1, bestilt=1)
    assert eb.reserver(run, rk1, "c1") is False


def test_saerskilte_per_round_per_run_og_ancestor_budgetter(monkeypatch):
    """Per-round loft 2, per-run loft 5, ancestor loft 3 — alle tre håndhæves adskilt."""
    monkeypatch.setattr(eb, "haarde_graenser", lambda: eb.Graenser(
        max_dispatched=5, max_dispatched_per_round=2,
        max_concurrent=5, max_attempts=3, max_seconds=0.0,
    ))
    parent = _rid("parent")
    eb.aabn_runde(parent, f"{parent}:round:0", bestilt=1, adaptiv=3)
    # Parent bruger 1 af sit loft på 3.
    assert eb.reserver(parent, f"{parent}:round:0", "p0") is True

    child = _rid("child")
    # Runde 0 i child: per-round loft er 2 (mindre end child's run-loft 5).
    eb.aabn_runde(child, f"{child}:round:0", bestilt=3, parent_run_id=parent)
    assert eb.reserver(child, f"{child}:round:0", "c0") is True
    assert eb.reserver(child, f"{child}:round:0", "c1") is True
    assert eb.reserver(child, f"{child}:round:0", "c2") is False  # per-round loft 2 ramt

    # Runde 1 i child: parent har nu brugt 1 + 2 = 3 af 3 → ancestor-loft blokerer!
    eb.aabn_runde(child, f"{child}:round:1", bestilt=1, parent_run_id=parent)
    assert eb.resterende(child, f"{child}:round:1") == 0
    assert eb.reserver(child, f"{child}:round:1", "c3") is False


# ── Trin 5: duplicate_suppressed må aldrig skjule ukendt udfald ──────────


def test_duplicate_suppressed_skjuler_ikke_primaerkaldets_ukendte_udfald(
    isolated_runtime, monkeypatch,
):
    from core.tools import simple_tools

    class _Run:
        run_id = _rid("dup-unk")
        session_id = "sess-dup"
        user_id = "bjorn"
        origin = "interactive"
        autonomous = False
        local_tool_exec = False
        trust_all = False
        user_message = ""

    run = _Run()
    rk = f"{run.run_id}:round:0"
    monkeypatch.setattr(vte, "_bruger_til_stede", lambda _r: True)
    monkeypatch.setattr(eb, "haarde_graenser", lambda: eb.Graenser(
        max_dispatched=0, max_concurrent=5, max_attempts=3, max_seconds=0.0,
    ))

    def _boom(name, arguments, **kw):
        raise RuntimeError("forbindelsen røg")

    monkeypatch.setattr(simple_tools, "execute_tool", _boom)
    monkeypatch.setattr(simple_tools, "execute_tool_force", _boom)

    calls = [
        {"id": "call_0", "function": {"name": "write_file", "arguments": {"path": "/tmp/a"}}},
        {"id": "call_dup", "function": {"name": "write_file", "arguments": {"path": "/tmp/a"}}},
    ]
    out: dict = {}

    async def _go():
        async for _ in vte.run_tool_batch(
            calls, run=run, loop=asyncio.get_running_loop(), tool_scope="",
            step_counter=0, heartbeat_interval_s=0.05,
            heartbeat_phase="agentic_tools", out=out, round_key=rk,
        ):
            pass

    with pytest.raises(RuntimeError, match="forbindelsen"):
        asyncio.run(_go())

    plan = out["exec_plan"]
    assert plan["disposition"]["call_0"]["status"] == "unknown_outcome"
    assert plan["disposition"]["call_dup"] == {
        "status": "duplicate_suppressed",
        "reason": "primary_unknown_outcome",
    }


# ── Bjørns autoritative 7-trins rækkefølge + 5 ekstra fund ──────────────


def _make_run(*, local: bool = False, prefix: str = "contract"):
    class _Run:
        run_id = _rid(prefix)
        session_id = f"sess-{uuid.uuid4().hex[:8]}"
        user_id = "bjorn"
        origin = "interactive"
        autonomous = False
        local_tool_exec = local
        trust_all = False
        user_message = ""

    return _Run()


def test_trin1_contextvar_etableres_foer_prepare_round_blokerer_bash_i_chat_scope(
    isolated_runtime, monkeypatch,
):
    """Punkt 1: `tool_scope='chat'` skal være etableret FØR `prepare_round`, så
    `chat_scope_gate` blokerer `bash` også for owner på server-vejen."""
    from core.tools import simple_tools

    run = _make_run(local=False, prefix="scope-first")
    rk = f"{run.run_id}:round:0"
    monkeypatch.setattr(vte, "_bruger_til_stede", lambda _r: True)
    monkeypatch.setattr(eb, "haarde_graenser", lambda: eb.Graenser(
        max_dispatched=5, max_concurrent=5, max_attempts=3, max_seconds=0.0,
    ))
    executed: list[str] = []
    monkeypatch.setattr(simple_tools, "execute_tool", lambda n, a, **kw: executed.append(n) or {"status": "ok"})
    monkeypatch.setattr(simple_tools, "execute_tool_force", lambda n, a, **kw: executed.append(n) or {"status": "ok"})

    calls = [{"id": "c_bash", "function": {"name": "bash", "arguments": {"command": "ls"}}}]
    out: dict = {}

    async def _go():
        async for _ in vte.run_tool_batch(
            calls, run=run, loop=asyncio.get_running_loop(), tool_scope="chat",
            step_counter=0, heartbeat_interval_s=0.05,
            heartbeat_phase="agentic_tools", out=out, round_key=rk,
        ):
            pass

    asyncio.run(_go())
    assert executed == [], f"bash slap gennem chat-scope: {executed}"
    assert out["results"][0]["status"] == "gate_blocked"
    assert out["results"][0]["result"]["gate_type"] == "chat_scope"
    # Gate-afvist kald må ikke have reserveret plads i ledgeren.
    st = eb.tilstand(run.run_id, rk)
    assert (st["reserved"], st["forsog"], st["dispatched"], st["settled"]) == (0, 0, 0, 0)


def test_trin2_call_loaded_tool_pakkes_ud_i_operationsnoegle_og_effektklasse():
    """Punkt 2: To forskellige indpakkede værktøjer får forskellige nøgler, og
    et indpakket værktøj matcher det direkte kald."""
    k_wrap_write, _ = eb.byg_operationsnoegle(
        "call_loaded_tool",
        {"navn": "write_file", "argumenter": {"path": "/tmp/x"}},
        owner="bjorn", workspace="bjorn", target="server:interactive", mandate="m1",
    )
    k_wrap_delete, _ = eb.byg_operationsnoegle(
        "call_loaded_tool",
        {"navn": "delete_file", "argumenter": {"path": "/tmp/x"}},
        owner="bjorn", workspace="bjorn", target="server:interactive", mandate="m1",
    )
    k_direct_write, _ = eb.byg_operationsnoegle(
        "write_file", {"path": "/tmp/x"},
        owner="bjorn", workspace="bjorn", target="server:interactive", mandate="m1",
    )
    assert k_wrap_write != k_wrap_delete
    assert k_wrap_write == k_direct_write
    assert eb.effektklasse(
        "call_loaded_tool", {"navn": "read_file", "argumenter": {"path": "/tmp/x"}},
    ) == "read_only"
    assert eb.effektklasse(
        "call_loaded_tool", {"navn": "delete_file", "argumenter": {"path": "/tmp/x"}},
    ) != "read_only"


def test_trin3_og_4_gate_afviste_kald_forbruger_ikke_budget_eller_forsog(
    isolated_runtime, monkeypatch,
):
    """Punkt 3 & 4: Gates/dedup/cache kører FØR reservation, så afviste kald
    ikke øger `reserved` eller `forsog` i nogen af de tre ledger-tabeller."""
    from core.services import commit_gate_arbiter as arbiter
    from core.tools import simple_tools

    run = _make_run(local=False, prefix="gate-no-reserve")
    rk = f"{run.run_id}:round:0"
    monkeypatch.setattr(vte, "_bruger_til_stede", lambda _r: True)
    monkeypatch.setattr(eb, "haarde_graenser", lambda: eb.Graenser(
        max_dispatched=2, max_concurrent=3, max_attempts=3, max_seconds=0.0,
    ))
    real_eval = arbiter.evaluate_commit_gates

    class _Block:
        blocked, reason, gate_type, soft_warn = True, "blokeret", "decision_gate", ""

    monkeypatch.setattr(
        arbiter, "evaluate_commit_gates",
        lambda **kw: _Block() if kw["name"] == "tool_blocked" else real_eval(**kw),
    )
    ran: list[str] = []
    monkeypatch.setattr(
        simple_tools, "execute_tool",
        lambda n, a, **kw: ran.append(n) or {"status": "ok", "text": n},
    )
    monkeypatch.setattr(
        simple_tools, "execute_tool_force",
        lambda n, a, **kw: ran.append(n) or {"status": "ok", "text": n},
    )

    calls = [
        {"id": "c0", "function": {"name": "tool_a", "arguments": {"i": 0}}},
        {"id": "c1", "function": {"name": "tool_blocked", "arguments": {"i": 1}}},
        {"id": "c2", "function": {"name": "tool_b", "arguments": {"i": 2}}},
    ]
    out: dict = {}

    async def _go():
        async for _ in vte.run_tool_batch(
            calls, run=run, loop=asyncio.get_running_loop(), tool_scope="",
            step_counter=0, heartbeat_interval_s=0.05,
            heartbeat_phase="agentic_tools", out=out, round_key=rk,
        ):
            pass

    asyncio.run(_go())
    # Budget var 2: både tool_a og tool_b skal køre, fordi tool_blocked ikke brugte plads.
    assert ran == ["tool_a", "tool_b"]
    st = eb.tilstand(run.run_id, rk)
    assert (st["reserved"], st["forsog"], st["dispatched"], st["settled"]) == (2, 2, 2, 2)
    rst = eb.run_tilstand(run.run_id)
    assert (rst["reserved"], rst["dispatched"], rst["settled"]) == (2, 2, 2)
    with eb._conn() as conn:
        ids_in_calls = sorted(
            r[0] for r in conn.execute(
                "SELECT call_id FROM execution_budget_calls WHERE run_id = ?",
                (run.run_id,),
            ).fetchall()
        )
    assert ids_in_calls == ["c0", "c2"], f"gate-afvist kald stod i calls-tabellen: {ids_in_calls}"


@pytest.mark.parametrize("local_mode", [False, True])
def test_trin5_fejlet_dispatch_bogfoering_er_fail_closed(
    isolated_runtime, monkeypatch, local_mode,
):
    """Punkt 5: Kan dispatch ikke registreres i ledgeren, må kaldet IKKE sendes af sted."""
    from core.services import local_tool_broker as broker
    from core.tools import simple_tools

    run = _make_run(local=local_mode, prefix="disp-fail")
    rk = f"{run.run_id}:round:0"
    monkeypatch.setattr(vte, "_bruger_til_stede", lambda _r: True)
    monkeypatch.setattr(eb, "haarde_graenser", lambda: eb.Graenser(
        max_dispatched=5, max_concurrent=5, max_attempts=3, max_seconds=0.0,
    ))
    monkeypatch.setattr(eb, "noter_dispatch", lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("db fejl")))

    sent: list[str] = []
    monkeypatch.setattr(broker, "register", lambda cid, **kw: sent.append(cid) or True)
    monkeypatch.setattr(simple_tools, "execute_tool", lambda n, a, **kw: sent.append(n) or {"status": "ok"})
    monkeypatch.setattr(simple_tools, "execute_tool_force", lambda n, a, **kw: sent.append(n) or {"status": "ok"})

    calls = [{"id": "c_fail", "function": {"name": "write_file", "arguments": {"path": "/tmp/z"}}}]
    out: dict = {}

    async def _go():
        async for _ in vte.run_tool_batch(
            calls, run=run, loop=asyncio.get_running_loop(), tool_scope="",
            step_counter=0, heartbeat_interval_s=0.05,
            heartbeat_phase="agentic_tools", out=out, round_key=rk,
        ):
            pass

    asyncio.run(_go())
    assert sent == [], f"kald blev sendt trods fejlet dispatch-bogføring: {sent}"
    assert out["exec_plan"]["disposition"]["c_fail"] == {
        "status": "blocked",
        "reason": "dispatch_record_failed",
    }
    st = eb.tilstand(run.run_id, rk)
    assert st["dispatched"] == 0 and st["settled"] == 0


def test_trin6_afregn_kraever_dispatched_og_bevarer_partial_og_unknown():
    """Punkt 6: `settled <= dispatched`, og `partial`/`unknown_outcome` afregnes ikke som fejl."""
    run = _rid("settle-inv")
    rk = f"{run}:round:0"
    eb.aabn_runde(run, rk, bestilt=3)

    # Ikke-dispatchet kald må aldrig afregnes.
    assert eb.reserver(run, rk, "c_nodisp") is True
    assert eb.afregn(run, rk, call_id="c_nodisp", udfald="ok") is False
    st = eb.tilstand(run, rk)
    assert st["dispatched"] == 0 and st["settled"] == 0

    # `partial` og `unknown_outcome` bevares som egne uafklarede tilstande (`settled = 0`).
    assert eb.reserver(run, rk, "c_part", operation_key="op_part", effect_class="non_idempotent_write") is True
    assert eb.noter_dispatch(run, rk, "c_part") is True
    assert eb.afregn(run, rk, call_id="c_part", udfald="partial") is False

    assert eb.reserver(run, rk, "c_unk", operation_key="op_unk", effect_class="non_idempotent_write") is True
    assert eb.noter_dispatch(run, rk, "c_unk") is True
    assert eb.afregn(run, rk, call_id="c_unk", udfald="unknown_outcome") is False

    st = eb.tilstand(run, rk)
    assert st["dispatched"] == 2 and st["settled"] == 0 and st["uafgjorte"] == 2
    assert eb.operation_tilstand(run, operation_key="op_part")["outcome_state"] == "partial"
    assert eb.operation_tilstand(run, operation_key="op_unk")["outcome_state"] == "unknown_outcome"


def test_trin7_tidlig_generator_afbrydelse_lukker_rundens_plan(isolated_runtime, monkeypatch):
    """Punkt 7: Lukkes async-generatoren midt i runden (`aclose`/GeneratorExit),
    lukker `finally` stadig planen med disposition for samtlige bestilte kald."""
    from core.tools import simple_tools

    run = _make_run(local=False, prefix="early-close")
    rk = f"{run.run_id}:round:0"
    monkeypatch.setattr(vte, "_bruger_til_stede", lambda _r: True)
    monkeypatch.setattr(eb, "haarde_graenser", lambda: eb.Graenser(
        max_dispatched=0, max_concurrent=2, max_attempts=3, max_seconds=0.0,
    ))
    monkeypatch.setattr(simple_tools, "execute_tool", lambda n, a, **kw: {"status": "ok", "text": "ok"})
    monkeypatch.setattr(simple_tools, "execute_tool_force", lambda n, a, **kw: {"status": "ok", "text": "ok"})

    calls = [
        {"id": f"c{i}", "function": {"name": f"tool_{i}", "arguments": {"i": i}}}
        for i in range(4)
    ]
    out: dict = {}

    async def _go():
        gen = vte.run_tool_batch(
            calls, run=run, loop=asyncio.get_running_loop(), tool_scope="",
            step_counter=0, heartbeat_interval_s=0.05,
            heartbeat_phase="agentic_tools", out=out, round_key=rk,
        )
        await anext(gen)
        await gen.aclose()

    asyncio.run(_go())
    plan = out.get("exec_plan")
    assert plan is not None
    assert sorted(plan["disposition"]) == ["c0", "c1", "c2", "c3"]


@pytest.mark.parametrize("bad_raw", [
    "korrupt",
    [1, 2],
    {"max_dispatched": "ti"},
    {"max_dispatched": -1},
    {"max_dispatched": True},
    {"max_dispatched": None},
    {"max_seconds": "NaN"},
    {"max_seconds": float("inf")},
    {"max_seconds": -5.0},
])
def test_ekstra1_ugyldige_ejergraenser_er_fail_closed(isolated_runtime, monkeypatch, bad_raw):
    """Ekstra fund 1: Malformed ejergrænser må aldrig falde tilbage til 0 (ubegrænset)."""
    import core.runtime.db as db
    from core.tools import simple_tools

    monkeypatch.setattr(db, "get_runtime_state_value", lambda *a, **kw: bad_raw)
    g = eb.haarde_graenser()
    assert g.utilgaengelig is True

    run = _make_run(local=False, prefix="bad-limit")
    rk = f"{run.run_id}:round:0"
    monkeypatch.setattr(vte, "_bruger_til_stede", lambda _r: True)
    sent: list[str] = []
    monkeypatch.setattr(simple_tools, "execute_tool", lambda n, a, **kw: sent.append(n) or {"status": "ok"})
    monkeypatch.setattr(simple_tools, "execute_tool_force", lambda n, a, **kw: sent.append(n) or {"status": "ok"})

    calls = [{"id": "c0", "function": {"name": "read_file", "arguments": {"path": "/tmp/a"}}}]
    out: dict = {}

    async def _go():
        async for _ in vte.run_tool_batch(
            calls, run=run, loop=asyncio.get_running_loop(), tool_scope="",
            step_counter=0, heartbeat_interval_s=0.05,
            heartbeat_phase="agentic_tools", out=out, round_key=rk,
        ):
            pass

    asyncio.run(_go())
    assert sent == []
    assert out["exec_plan"]["disposition"]["c0"] == {
        "status": "blocked",
        "reason": "budget_unavailable",
    }


def test_ekstra2_gentagne_read_only_laesninger_over_3_kald_tillades_inden_for_budget(monkeypatch):
    """Ekstra fund 2: Gentagne `read_only`-læsninger må ikke blokeres efter 3 kald pr. run."""
    monkeypatch.setattr(eb, "haarde_graenser", lambda: eb.Graenser(
        max_dispatched=6, max_concurrent=5, max_attempts=3, max_seconds=0.0,
    ))
    run = _rid("repeat-read")
    op, scope = eb.byg_operationsnoegle(
        "read_file", {"path": "/tmp/fil.py"},
        owner="bjorn", workspace="bjorn", target="server", mandate=run,
    )
    eff = eb.effektklasse("read_file", {"path": "/tmp/fil.py"})
    assert eff == "read_only"

    # 6 vellykkede gentagne læsninger i træk på tværs af runder (over max_attempts=3).
    for r in range(6):
        rk = f"{run}:round:{r}"
        eb.aabn_runde(run, rk, bestilt=1)
        assert eb.reserver(
            run, rk, f"c{r}", operation_key=op, effect_class=eff, operation_scope=scope,
        ) is True, f"read_only blokeret ved runde {r}"
        assert eb.noter_dispatch(run, rk, f"c{r}") is True
        assert eb.afregn(run, rk, call_id=f"c{r}", udfald="ok") is True

    # 7. læsning stoppes nu af det autoriserede run-budget (max_dispatched=6).
    rk6 = f"{run}:round:6"
    eb.aabn_runde(run, rk6, bestilt=1)
    assert eb.reserver(
        run, rk6, "c6", operation_key=op, effect_class=eff, operation_scope=scope,
    ) is False


def test_ekstra4_blocked_svar_fra_execute_tool_afregnes_og_efterlader_intet_uafgjort(
    isolated_runtime, monkeypatch,
):
    """Ekstra fund 4: `blocked`-svar fra `execute_tool` skal afregnes med disposition."""
    from core.tools import simple_tools

    run = _make_run(local=False, prefix="tool-blocked")
    rk = f"{run.run_id}:round:0"
    monkeypatch.setattr(vte, "_bruger_til_stede", lambda _r: True)
    monkeypatch.setattr(eb, "haarde_graenser", lambda: eb.Graenser(
        max_dispatched=5, max_concurrent=5, max_attempts=3, max_seconds=0.0,
    ))
    monkeypatch.setattr(
        simple_tools, "execute_tool",
        lambda n, a, **kw: {"status": "blocked", "error": "Write blocked for safety"},
    )
    monkeypatch.setattr(
        simple_tools, "execute_tool_force",
        lambda n, a, **kw: {"status": "blocked", "error": "Write blocked for safety"},
    )

    calls = [{"id": "c_blk", "function": {"name": "write_file", "arguments": {"path": "/etc/passwd"}}}]
    out: dict = {}

    async def _go():
        async for _ in vte.run_tool_batch(
            calls, run=run, loop=asyncio.get_running_loop(), tool_scope="",
            step_counter=0, heartbeat_interval_s=0.05,
            heartbeat_phase="agentic_tools", out=out, round_key=rk,
        ):
            pass

    asyncio.run(_go())
    st = eb.tilstand(run.run_id, rk)
    assert (st["dispatched"], st["settled"], st["uafgjorte"]) == (1, 1, 0), st
    assert out["exec_plan"]["disposition"]["c_blk"] == {
        "status": "blocked",
        "reason": "tool_blocked",
    }


@pytest.mark.parametrize("client_kind,expected_state", [
    ("error", "unknown_outcome"),
    ("unknown_outcome", "unknown_outcome"),
    ("partial", "partial"),
])
def test_ekstra5_klient_rapporteret_unknown_og_partial_haandhaeves(
    isolated_runtime, monkeypatch, client_kind, expected_state,
):
    """Ekstra fund 5: Klient-rapporteret `error` på mutation / `unknown_outcome` / `partial`
    bevares i ledgeren som uafklaret og blokerer genkørsel i næste runde."""
    from core.services import local_tool_broker as broker

    run = _make_run(local=True, prefix=f"client-{client_kind}")
    rk0 = f"{run.run_id}:round:0"
    rk1 = f"{run.run_id}:round:1"
    monkeypatch.setattr(vte, "_bruger_til_stede", lambda _r: True)
    monkeypatch.setattr(eb, "haarde_graenser", lambda: eb.Graenser(
        max_dispatched=5, max_concurrent=5, max_attempts=3, max_seconds=0.0,
    ))

    real_register = broker.register
    sent: list[str] = []

    def _reg(call_id, **kw):
        p = real_register(call_id, **kw)
        sent.append(call_id)
        broker.resolve(
            call_id, "delvis fejl paa klient",
            is_error=True, session_id=kw["session_id"],
            kind=("" if client_kind == "error" else client_kind),
        )
        return p

    monkeypatch.setattr(broker, "register", _reg)

    out0: dict = {}

    async def _go(calls, rk, out):
        async for _ in vte.run_tool_batch(
            calls, run=run, loop=asyncio.get_running_loop(), tool_scope="",
            step_counter=0, heartbeat_interval_s=0.05,
            heartbeat_phase="agentic_tools", out=out, round_key=rk,
        ):
            pass

    asyncio.run(_go(
        [{"id": "c0", "function": {"name": "write_file", "arguments": {"path": "/tmp/m"}}}],
        rk0, out0,
    ))
    assert sent == ["c0"]
    assert out0["exec_plan"]["disposition"]["c0"]["status"] == expected_state
    st0 = eb.tilstand(run.run_id, rk0)
    assert (st0["dispatched"], st0["settled"], st0["uafgjorte"]) == (1, 0, 1)

    # Runde 1 med nyt call_id på samme operation SKAL blokeres (ingen replay uden reconciliation).
    out1: dict = {}
    asyncio.run(_go(
        [{"id": "c1", "function": {"name": "write_file", "arguments": {"path": "/tmp/m"}}}],
        rk1, out1,
    ))
    assert sent == ["c0"], f"uafklaret {expected_state} blev gensendt i runde 1: {sent}"
    assert out1["exec_plan"]["disposition"]["c1"] == {
        "status": "blocked",
        "reason": "unknown_outcome_unresolved",
    }
