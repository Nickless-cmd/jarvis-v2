"""External Agent Pool fase 1 — hver håndhævelse har en test der FALDER uden den.

Mandat-loft, «annullér kun egen kørsel», husets kørsel vinder, ingen rekursion,
ingen mutation, persistent lineage, referencer fra Nexus-kommentarer.
"""
from __future__ import annotations

import json
import uuid
from typing import Any

import pytest

from core.services import external_agent_pool as pool
from core.services import nexus_operations as ops
from core.services.nexus_collaboration import resolve_external

CLAUDE = "external:claude"
GPT = "external:chatgpt"


def _m(pid: str = CLAUDE, **pool_override: str) -> dict[str, Any]:
    m = resolve_external(pid)
    assert m is not None
    if pool_override:
        m = {**m, "agent_pool": {**m["agent_pool"], **pool_override}}
    return m


@pytest.fixture
def engine(isolated_runtime, monkeypatch):
    """Motoren udskiftet ved SØMMEN (`_dispatch`/`_interrupt`) — alt andet er ægte."""
    calls: dict[str, list] = {"dispatch": [], "interrupt": []}

    def fake_dispatch(**kw):
        calls["dispatch"].append(kw)
        aid = f"agent-{uuid.uuid4().hex[:8]}"
        asg = f"asg-{uuid.uuid4().hex[:8]}"
        _seed_assignment(kw["owner_user_id"], kw["parent_agent_id"], aid=aid, asg=asg, status="queued")
        return {"status": "accepted", "agent_id": aid, "assignment_id": asg, "run_id": "",
                "assignment_status": "queued",
                "route": {"provider": "ollama", "model": "m1", "route_source": "pool"}}

    def fake_interrupt(**kw):
        calls["interrupt"].append(kw)
        return {"status": "stop_requested", "agent_id": kw["agent_id"]}

    monkeypatch.setattr(pool, "_dispatch", fake_dispatch)
    monkeypatch.setattr(pool, "_interrupt", fake_interrupt)
    monkeypatch.setattr(pool, "house_budget_state", lambda: {"state": "ok", "spent_usd": 0.1, "cap_usd": 1.0})
    return calls


def _seed_assignment(owner: str, parent: str, *, aid: str = "", asg: str = "", status="queued",
                     ready=True, created="2026-01-01T00:00:00+00:00", outcome: str = "{}") -> str:
    from core.runtime.db_agent_contract import _conn
    aid = aid or f"agent-{uuid.uuid4().hex[:8]}"
    asg = asg or f"asg-{uuid.uuid4().hex[:8]}"
    conn = _conn()
    conn.execute(
        "INSERT INTO agent_assignments (assignment_id, agent_id, owner_user_id, origin_session_id, "
        "parent_agent_id, goal, status, outcome_json, ready_at, created_at, updated_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (asg, aid, owner, "s", parent, "g", status, outcome, created if ready else "", created, created))
    conn.commit()
    return asg


# ── 2. DELEGERING: mandat-loftet ─────────────────────────────────────────
def test_executor_afvises_af_loftet_og_motoren_kaldes_aldrig(engine):
    with pytest.raises(pool.PoolError) as e:
        pool.delegate(_m(), {"role": "executor", "goal": "skriv kode"})
    assert e.value.code == "MANDATE_CEILING"
    assert engine["dispatch"] == []


def test_kan_ikke_skrue_side_effect_op_over_loftet(engine):
    with pytest.raises(pool.PoolError) as e:
        pool.delegate(_m(), {"role": "researcher", "goal": "x", "side_effect": "destructive"})
    assert e.value.code == "MANDATE_CEILING" and engine["dispatch"] == []


def test_fase1_afviser_mutation_selv_med_hoejt_loft(engine):
    """Andet, uafhængigt tjek: selv et loft på `destructive` giver ikke skriveret i fase 1."""
    wide = _m(delegation="any", max_side_effect="destructive")
    with pytest.raises(pool.PoolError) as e:
        pool.delegate(wide, {"role": "executor", "goal": "skriv kode"})
    assert e.value.code == "PHASE1_NO_MUTATION" and engine["dispatch"] == []


def test_ingen_delegation_i_mandatet_afviser_alt(engine):
    with pytest.raises(pool.PoolError) as e:
        pool.delegate(_m(delegation="none"), {"role": "researcher", "goal": "x"})
    assert e.value.code == "MANDATE_CEILING" and engine["dispatch"] == []


def test_mandat_uden_agent_pool_post_er_fail_closed(engine):
    m = {k: v for k, v in _m().items() if k != "agent_pool"}
    with pytest.raises(pool.PoolError) as e:
        pool.delegate(m, {"role": "researcher", "goal": "x"})
    assert e.value.code == "MANDATE_CEILING"


def test_enforce_afviser_fremmed_ejer_vaerktoejer_og_dybde():
    m = _m()
    ok = pool._agent_mandate(CLAUDE, "d1", "read", 100, "x", "researcher")
    pool.enforce_mandate_ceiling(m, ok)                                   # baseline: gyldig
    for bad, code in (
        ({**ok, "owner_user_id": GPT}, "MANDATE_CEILING"),
        ({**ok, "allowed_tools": [*ok["allowed_tools"], "bash"]}, "MANDATE_CEILING"),
        ({**ok, "allowed_tools": ["wt_write_file"]}, "MANDATE_CEILING"),
        ({**ok, "max_depth": 1}, "RECURSIVE_DELEGATION"),
        ({**ok, "max_fanout": 2}, "RECURSIVE_DELEGATION"),
    ):
        with pytest.raises(pool.PoolError) as e:
            pool.enforce_mandate_ceiling(m, bad)
        assert e.value.code == code, bad


def test_husets_egne_principaler_gaar_ikke_gennem_puljen(engine):
    owner = {"principal_id": "1246415163603816499", "capabilities": ["*"], "state": "active"}
    with pytest.raises(pool.PoolError) as e:
        pool.delegate(owner, {"role": "researcher", "goal": "x"})
    assert e.value.code == "NOT_EXTERNAL"


def test_gyldig_delegation_er_bundet_til_principal_og_puljens_parent(engine):
    out = pool.delegate(_m(), {"role": "researcher", "goal": "find noget", "budget_tokens": 5000})
    kw = engine["dispatch"][0]
    assert kw["owner_user_id"] == CLAUDE and kw["parent_agent_id"] == pool.POOL_PARENT
    assert kw["writes"] is False and kw["mandate"]["granted_side_effect"] == "read"
    assert kw["mandate"]["max_depth"] == 0 and "bash" not in kw["allowed_tools"]
    assert out["ref"] == f"pool-run:{out['run']}"


# ── 3. LIVSCYKLUS ────────────────────────────────────────────────────────
def test_annuller_egen_koersel(engine):
    run = pool.delegate(_m(CLAUDE), {"role": "critic", "goal": "x"})["run"]
    out = pool.cancel(_m(CLAUDE), {"run": run})
    assert out["cancel"] == "stop_requested" and out["status"] == "cancel_requested"
    assert engine["interrupt"][0]["owner_user_id"] == CLAUDE


def test_annuller_en_andens_koersel_afvises(engine):
    run = pool.delegate(_m(CLAUDE), {"role": "critic", "goal": "x"})["run"]
    with pytest.raises(pool.PoolError) as e:
        pool.cancel(_m(GPT), {"run": run})
    assert e.value.code == "not_found"
    assert engine["interrupt"] == [], "motoren må ikke røres af en fremmed annullering"
    assert pool.get_run(_m(CLAUDE), {"run": run})["status"] != "cancel_requested"


def test_fremmed_og_ukendt_koersel_giver_samme_svar(engine):
    """Ingen eksistens-orakel: en andens kørsel ligner en der ikke findes."""
    run = pool.delegate(_m(CLAUDE), {"role": "critic", "goal": "x"})["run"]
    with pytest.raises(pool.PoolError) as a:
        pool.get_run(_m(GPT), {"run": run})
    with pytest.raises(pool.PoolError) as b:
        pool.get_run(_m(GPT), {"run": "xdl-findesikke"})
    assert (a.value.code, str(a.value)) == (b.value.code, str(b.value))
    for fn in (pool.get_lineage, pool.cancel, pool.resolve_ref):
        with pytest.raises(pool.PoolError):
            fn(_m(GPT), {"run": run, "ref": f"pool-run:{run}"})


def test_liste_viser_kun_egne_koersler(engine):
    mine = pool.delegate(_m(CLAUDE), {"role": "critic", "goal": "x"})["run"]
    pool.delegate(_m(GPT), {"role": "planner", "goal": "y"})
    assert [r["run"] for r in pool.list_runs(_m(CLAUDE), {})["runs"]] == [mine]


def test_resultat_fastfryses_og_er_persistent(engine):
    run = pool.delegate(_m(), {"role": "researcher", "goal": "x"})["run"]
    from core.runtime import db_external_pool as store
    from core.runtime.db_agent_contract import _conn
    d = store.get(run)
    conn = _conn()
    conn.execute("UPDATE agent_assignments SET status='completed', outcome_json=? WHERE assignment_id=?",
                 (json.dumps({"summary": "fundet: 42", "artifact_ref": "run-1/final.txt"}), d["assignment_id"]))
    conn.commit()
    out = pool.get_run(_m(), {"run": run})
    assert out["terminal"] and out["result"]["text"] == "fundet: 42"
    conn.execute("DELETE FROM agent_assignments WHERE assignment_id=?", (d["assignment_id"],))
    conn.commit()
    assert pool.get_run(_m(), {"run": run})["result"]["text"] == "fundet: 42"   # overlever motoren


# ── 4. LINEAGE ───────────────────────────────────────────────────────────
def test_lineage_dækker_hele_kæden_og_er_persistent(engine):
    run = pool.delegate(_m(), {"role": "researcher", "goal": "x", "budget_tokens": 3000})["run"]
    from core.runtime import db_external_pool as store
    from core.runtime.db_agent_contract import _conn
    d = store.get(run)
    conn = _conn()
    now = "2026-01-01T00:00:00+00:00"
    conn.execute("INSERT INTO agent_runs (run_id, agent_id, assignment_id, status, provider, model, "
                 "input_tokens, output_tokens, cost_usd, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                 ("run-x", d["agent_id"], d["assignment_id"], "completed", "ollama", "m1", 100, 50, 0.002, now, now))
    conn.commit()
    from core.runtime.db import create_agent_tool_call
    create_agent_tool_call(tool_call_id="tc-1", run_id="run-x", agent_id=d["agent_id"], tool_name="read_file",
                           arguments_json='{"path": "/hemmeligt"}', result_preview="x", status="ok", finished_at=now)
    conn.execute("UPDATE agent_assignments SET status='completed', outcome_json=? WHERE assignment_id=?",
                 (json.dumps({"summary": "ok", "artifact_ref": "run-x/final.txt"}), d["assignment_id"]))
    conn.commit()
    stages = [r["stage"] for r in pool.get_lineage(_m(), {"run": run})["lineage"]]
    for needed in ("principal", "agent", "mandate", "model", "result", "evidence", "resource"):
        assert needed in stages, (needed, stages)
    tc = next(r for r in store.lineage(run) if r["stage"] == "tool_call")
    assert tc["data"]["calls"] == [{"tool": "read_file", "status": "ok"}]
    assert "hemmeligt" not in json.dumps(tc), "værktøjskald-argumenter må ikke i lineage"
    rows = store.lineage(run)
    assert rows[0]["stage"] == "principal" and rows[0]["ref"] == CLAUDE
    mand = next(r for r in rows if r["stage"] == "mandate")["data"]
    assert mand["granted_side_effect"] == "read" and mand["max_depth"] == 0
    res = next(r for r in rows if r["stage"] == "resource")["data"]
    assert res["budget_tokens"] == 3000


# ── 5. RESSOURCEMYNDIGHED: huset vinder ──────────────────────────────────
def _claim(asg: str) -> bool:
    from core.runtime.db_agent_capacity import claim_worker_slot
    return claim_worker_slot(assignment_id=asg)


def test_huset_vinder_naar_ekstern_har_naaet_sit_loft(isolated_runtime):
    from core.runtime import db_agent_capacity as cap
    for i in range(cap.MAX_ACTIVE_EXTERNAL):
        _seed_assignment(f"external:p{i}", pool.POOL_PARENT, status="active")
    ext = _seed_assignment("external:claude", pool.POOL_PARENT)
    house = _seed_assignment("bjorn", "jarvis")
    assert _claim(ext) is False, "ekstern over sit loft må ikke få slot"
    assert _claim(house) is True, "husets kørsel skal stadig få slot"


def test_huset_vinder_naar_pladsen_er_ved_at_vaere_brugt(isolated_runtime):
    """Globalt næsten fuldt: den sidste reserverede plads tilhører huset, ikke eksterne."""
    from core.runtime import db_agent_capacity as cap
    for i in range(cap.MAX_ACTIVE_GLOBAL - cap.HOUSE_RESERVED_SLOTS):
        _seed_assignment(f"hus{i}", f"jarvis-{i}", status="active")        # huset har 8 aktive (hver sin ejer)
    ext = _seed_assignment("external:claude", pool.POOL_PARENT)
    house = _seed_assignment("hus-ny", "jarvis-x")
    assert _claim(ext) is False
    assert _claim(house) is True


def test_ekstern_flod_kan_ikke_sulte_huset(isolated_runtime):
    """Eksterne oversvømmer køen + slots; en husopgave får alligevel slot og står FØRST i køen."""
    from core.runtime import db_agent_capacity as cap
    ext_ids = [_seed_assignment(f"external:p{i}", pool.POOL_PARENT, created=f"2026-01-01T00:00:0{i}+00:00")
               for i in range(6)]
    house = _seed_assignment("bjorn", "jarvis", created="2026-01-02T00:00:00+00:00")   # YNGRE end alle eksterne
    queue = [a for a, _ in cap.ready_queue()]
    assert queue[0] == house, "huset står før eksterne selv når det er yngre"
    got = [_claim(a) for a in ext_ids]
    assert sum(got) == cap.MAX_ACTIVE_EXTERNAL, got
    assert _claim(house) is True


def test_ekstern_koe_har_eget_loft(isolated_runtime):
    from core.runtime import db_agent_capacity as cap
    from core.runtime.db_agent_contract import ContractError, _conn
    for i in range(cap.MAX_QUEUED_EXTERNAL):
        _seed_assignment(f"external:p{i}", pool.POOL_PARENT)
    conn = _conn()
    conn.execute("BEGIN IMMEDIATE")
    try:
        with pytest.raises(ContractError):
            cap.assert_queue_capacity(conn, parent_agent_id=pool.POOL_PARENT, owner_user_id="external:z")
        cap.assert_queue_capacity(conn, parent_agent_id="jarvis", owner_user_id="bjorn")   # huset: stadig plads
    finally:
        conn.rollback()


@pytest.mark.parametrize("state", ["tight", "exhausted", "unknown"])
def test_husets_budget_pauser_eksterne_delegationer(engine, monkeypatch, state):
    monkeypatch.setattr(pool, "house_budget_state", lambda: {"state": state, "spent_usd": 1.0, "cap_usd": 1.0})
    with pytest.raises(pool.PoolError) as e:
        pool.delegate(_m(), {"role": "researcher", "goal": "x"})
    assert e.value.code == "HOUSE_BUDGET" and engine["dispatch"] == []
    assert pool.capacity(_m())["state"] == "unavailable"


def test_puljens_budget_maales_paa_egen_koersel_ikke_paa_husets_alarmtaerskel(monkeypatch):
    """3/12-2026 (external:claude fandt den, jeg maalte den i drift): huset stod
    bogfoert til $7,34 mod en ALARM-taerskel paa $1,00 — heraf $5,92 skyggepris paa
    lokal ollama — mens puljen havde koert NUL koersler og blev afvist som
    «exhausted». Graensen er nu puljens eget forbrug mod puljens eget loft."""
    monkeypatch.setattr(pool, "_pool_cap_usd", lambda: 0.50)
    monkeypatch.setattr(pool, "_pool_spend_today", lambda: 0.0)
    st = pool.house_budget_state()
    assert st["state"] == "ok" and st["spent_usd"] == 0.0 and st["scope"] == "pool"
    monkeypatch.setattr(pool, "_pool_spend_today", lambda: 0.42)
    assert pool.house_budget_state()["state"] == "tight"
    monkeypatch.setattr(pool, "_pool_spend_today", lambda: 0.50)
    assert pool.house_budget_state()["state"] == "exhausted"


def test_puljens_budget_fejler_lukket_naar_den_ikke_kan_maales(monkeypatch):
    """En maaling der ikke kan laves er et afslag, ikke et ja."""
    def _nede():
        raise RuntimeError("agent_runs kunne ikke laeses")

    monkeypatch.setattr(pool, "_pool_cap_usd", lambda: 0.50)
    monkeypatch.setattr(pool, "_pool_spend_today", _nede)
    st = pool.house_budget_state()
    assert st["state"] == "unknown" and st["spent_usd"] is None


def test_principal_loft_paa_samtidige_og_doegnbudget(engine):
    for _ in range(pool.MAX_ACTIVE_PER_PRINCIPAL):
        pool.delegate(_m(), {"role": "critic", "goal": "x"})
    with pytest.raises(pool.PoolError) as e:
        pool.delegate(_m(), {"role": "critic", "goal": "x"})
    assert e.value.code == "POOL_BUSY"


# ── 6. INGEN REKURSION ───────────────────────────────────────────────────
def test_ekstern_agent_kan_ikke_delegere_videre(isolated_runtime, monkeypatch):
    from core.services import agent_contract_service as svc
    monkeypatch.setattr(svc, "capability_enabled", lambda: True)
    for parent in ("jarvis", "agent-abc", ""):
        out = svc.dispatch_agent(owner_user_id=CLAUDE, origin_session_id="external-pool:external:claude",
                                 goal="delegér videre", parent_agent_id=parent)
        assert out["code"] == "RECURSIVE_DELEGATION", (parent, out)
    out = svc.followup_agent(owner_user_id=CLAUDE, origin_session_id="s", agent_id="a", goal="g")
    assert out["code"] == "RECURSIVE_DELEGATION"


def test_huset_kan_stadig_dispatche(isolated_runtime, monkeypatch):
    """Spærringen rammer kun eksterne ejere — ellers er den en ødelagt motor."""
    from core.services import agent_contract_service as svc
    monkeypatch.setattr(svc, "capability_enabled", lambda: True)
    out = svc.dispatch_agent(owner_user_id="bjorn", origin_session_id="s", goal="")
    assert out.get("code") != "RECURSIVE_DELEGATION"


# ── 1. DISCOVERY ─────────────────────────────────────────────────────────
def test_discovery_roller_og_kapacitet(engine):
    r = {x["role"]: x for x in pool.roles(_m())["roles"]}
    assert r["researcher"]["delegable"] and r["researcher"]["status"] == "free"
    assert not r["executor"]["delegable"] and r["executor"]["status"] == "not_delegable"
    cap = pool.capacity(_m())
    assert cap["state"] == "available" and cap["house_budget"]["state"] == "ok"
    assert cap["slots"]["house_reserved"] > 0 and "external_free_slots" in cap["slots"]


# ── gennem Nexus-gatewayen (gate + operationsregister) ───────────────────
def _act(pid, op, params):
    return ops.act(resolve_external(pid), "external_peer", pid, op, params)


def _read(pid, op, params=None):
    return ops.read(resolve_external(pid), "external_peer", pid, op, params)


def test_gennem_gatewayen_end_to_end(engine):
    d = _act(CLAUDE, "pool.delegate", {"role": "researcher", "goal": "x"})
    assert d["status"] == "ok", d
    run = d["result"]["run"]
    assert _read(CLAUDE, "pool.run", {"run": run})["status"] == "ok"
    other = _read(GPT, "pool.run", {"run": run})
    assert other["status"] == "error" and other["code"] == "not_found"
    c = _act(GPT, "pool.cancel", {"run": run})
    assert c["status"] == "error" and c["code"] == "not_found" and engine["interrupt"] == []
    assert _act(CLAUDE, "pool.cancel", {"run": run})["result"]["cancel"] == "stop_requested"


def test_gennem_gatewayen_executor_afvises(engine):
    out = _act(CLAUDE, "pool.delegate", {"role": "executor", "goal": "x"})
    assert out["status"] == "error" and out["code"] == "MANDATE_CEILING" and engine["dispatch"] == []


def test_uden_pool_kapabilitet_er_operationerne_afvist(engine, monkeypatch):
    m = resolve_external(CLAUDE)
    m = {**m, "capabilities": frozenset(m["capabilities"]) - {"nexus.pool.delegate"}}
    out = ops.act(m, "external_peer", CLAUDE, "pool.delegate", {"role": "critic", "goal": "x"})
    assert out["status"] == "error"


# ── 7. REFERENCER fra Nexus-kommentarer / reviews / beskeder ─────────────
def test_resultat_kan_refereres_fra_kommentar_og_slaas_op(engine):
    run = pool.delegate(_m(), {"role": "researcher", "goal": "x"})["run"]
    ref = f"pool-run:{run}"
    from core.services import nexus_task_comment_store as cs
    assert cs._clean_evidence([ref]) == [ref]                      # kommentar/evidens accepterer formen
    from core.services import nexus_inbox as nxi
    assert len(ref) <= nxi.MAX_EVIDENCE_REF_LEN                    # og den passer i beskeder/reviews
    assert _read(CLAUDE, "pool.ref", {"ref": ref})["result"]["run"] == run
    assert _read(GPT, "pool.ref", {"ref": ref})["code"] == "not_found"
