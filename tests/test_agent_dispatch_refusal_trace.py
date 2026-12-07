"""Regressionstests: afvist dispatch efterlader varigt routing-spor uden kunstigt assignment."""
from __future__ import annotations

import json
import sqlite3

import pytest

BJORN = "bjorn-id"
ANDEN = "anden-bruger"
FREE = ("kilo", "tencent/fri-model-120b:free")


@pytest.fixture
def env(isolated_runtime, monkeypatch):
    import core.runtime.db_agent_contract as c
    import core.runtime.db_agent_route as R
    import core.services.agent_contract_service as svc
    from core.services import agent_model_policy as pol
    from core.services import chat_sessions as cs
    from core.services import in_flight_runs as ifr

    configured: list[tuple[str, str]] = []

    def cands(*models):
        configured[:] = list(models)

    def _candidates(*, role="", min_tokens=0, exclude=frozenset(), allow_paid=True):
        return [(p, m) for p, m in configured
                if (allow_paid or pol._cost_class(p) != "paid") and p not in exclude]

    monkeypatch.setattr(pol, "_agent_candidates", _candidates)
    monkeypatch.setattr("core.identity.owner_resolver.owner_user_id", lambda: BJORN)
    monkeypatch.setattr(
        "core.services.cost_optimization_daemon._load_budgets",
        lambda: {"cost_daily_budget_usd": 10.0},
    )
    monkeypatch.setattr("core.costing.ledger.today_cost", lambda: 0.0)
    monkeypatch.setattr(svc, "_run_in_background", lambda fn: None)
    svc.set_capability(True, role="owner")
    ifr._mutate(lambda r: r.clear())
    sid = cs.create_chat_session(title="refusal-trace")["id"]

    class H:
        c_, R_, svc_, sid_, cs_, ifr_ = c, R, svc, sid, cs, ifr
        cands_ = staticmethod(cands)

        def d(self, owner=ANDEN, **kw):
            base = dict(owner_user_id=owner, origin_session_id=sid, goal="find X", parent_run_id="pr")
            base.update(kw)
            return svc.dispatch_agent(**base)

        def n(self, table):
            return c._conn().execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

        def db_path(self):
            row = c._conn().execute("PRAGMA database_list").fetchone()
            return str(row["file"])

    yield H()
    ifr._mutate(lambda r: r.clear())


def test_model_policy_refusal_persists_reasons_without_assignment_and_survives_fresh_connection(env):
    env.cands_(FREE)
    out = env.d(ANDEN, model="deepseek/deepseek-v4-pro", model_required=True, role="executor")

    assert (out["status"], out["code"], out["phase"]) == ("error", "MODEL_UNAVAILABLE", "admission")
    assert out["reasons"][0]["reason"] == "deepseek_er_kun_for_platformens_ejer"
    assert env.n("agent_assignments") == 0
    assert env.n("agent_registry") == 0
    assert env.n("agent_route_decisions") == 1

    did = out["route_decision_id"]
    saved = env.R_.get_decision(did)
    assert saved is not None
    assert saved["route_source"] == "refused"
    assert saved["attempt"] == 0
    assert saved["assignment_id"].startswith("refused-")
    assert saved["agent_id"] == ""
    assert saved["owner_user_id"] == ANDEN
    assert saved["decision"]["code"] == "MODEL_UNAVAILABLE"
    assert saved["decision"]["stage"] == "model_policy"
    assert saved["decision"]["requested_model"] == "deepseek/deepseek-v4-pro"
    assert saved["decision"]["hard"] is True
    assert saved["decision"]["role"] == "executor"
    assert saved["decision"]["reasons"] == out["reasons"]

    # Opslag via eksisterende attempts_for_assignment og recent_refusals
    by_key = env.R_.attempts_for_assignment(saved["assignment_id"])
    assert len(by_key) == 1 and by_key[0]["decision_id"] == did
    refusals = env.R_.recent_refusals(owner_user_id=ANDEN, code="MODEL_UNAVAILABLE")
    assert len(refusals) == 1 and refusals[0]["decision_id"] == did

    # Overlever ny SQLite-forbindelse (proces-genstart)
    fresh = sqlite3.connect(env.db_path())
    fresh.row_factory = sqlite3.Row
    try:
        row = fresh.execute(
            "SELECT * FROM agent_route_decisions WHERE decision_id=?", (did,)
        ).fetchone()
        assert row is not None
        assert row["route_source"] == "refused"
        assert row["assignment_id"] == saved["assignment_id"]
        payload = json.loads(row["decision_json"])
        assert payload["code"] == "MODEL_UNAVAILABLE"
        assert payload["reasons"][0]["reason"] == "deepseek_er_kun_for_platformens_ejer"
    finally:
        fresh.close()


def test_multiple_refusals_never_collide_on_unique_constraint(env):
    env.cands_()
    r1 = env.d(ANDEN, role="researcher")
    r2 = env.d(ANDEN, role="executor")

    assert r1["code"] == "MODEL_UNAVAILABLE" and r2["code"] == "MODEL_UNAVAILABLE"
    assert r1["route_decision_id"] != r2["route_decision_id"]
    assert env.n("agent_assignments") == 0
    assert env.n("agent_route_decisions") == 2

    rows = env.R_.recent_refusals(owner_user_id=ANDEN)
    assert [r["decision"]["role"] for r in rows] == ["executor", "researcher"]


def test_fork_switch_and_invalid_context_refusals_persist_chosen_route_and_reason(env):
    env.cands_(FREE)
    env.cs_.append_chat_message(session_id=env.sid_, role="user", content="U1", user_id=ANDEN)
    env.cs_.append_chat_message(session_id=env.sid_, role="assistant", content="A1", user_id=ANDEN)
    env.ifr_.mark_started(
        run_id="pr", session_id=env.sid_, user_message="x",
        provider="ollama", model="deepseek-v4-flash", thinking_mode="think",
    )

    out_fork = env.d(ANDEN, context_mode="fork")
    assert (out_fork["status"], out_fork["code"]) == ("error", "FORK_COST_UNACCEPTED")
    assert env.n("agent_assignments") == 0 and env.n("agent_fork_contexts") == 0

    saved_fork = env.R_.get_decision(out_fork["route_decision_id"])
    assert saved_fork is not None
    assert saved_fork["route_source"] == "refused"
    assert (saved_fork["provider"], saved_fork["model"]) == FREE
    assert saved_fork["decision"]["stage"] == "fork_policy"
    assert saved_fork["decision"]["code"] == "FORK_COST_UNACCEPTED"
    assert saved_fork["decision"]["attempted_route_source"] == "cheap_lane_fallback"
    assert saved_fork["decision"]["options"]["extra_context_tokens"] == out_fork["extra_context_tokens"]
    assert saved_fork["decision"]["options"]["choose_one"]

    out_bad = env.d(ANDEN, context_mode="bogus")
    assert (out_bad["status"], out_bad["code"]) == ("error", "INVALID_SCOPE")
    saved_bad = env.R_.get_decision(out_bad["route_decision_id"])
    assert saved_bad is not None
    assert saved_bad["decision"]["stage"] == "fork_policy"
    assert "bogus" in saved_bad["decision"]["detail"]


def test_capacity_refusal_persists_trace_without_creating_assignment(env):
    env.cands_(FREE)
    for i in range(14):
        acc = env.d(ANDEN, goal=f"opgave {i}")
        assert acc["status"] == "accepted"

    assignments_before = env.n("agent_assignments")
    registry_before = env.n("agent_registry")

    full = env.d(ANDEN, goal="over loftet", role="executor")
    assert (full["status"], full["code"]) == ("error", "CAPACITY")
    assert env.n("agent_assignments") == assignments_before
    assert env.n("agent_registry") == registry_before

    saved = env.R_.get_decision(full["route_decision_id"])
    assert saved is not None
    assert saved["route_source"] == "refused"
    assert saved["attempt"] == 0
    assert saved["decision"]["code"] == "CAPACITY"
    assert saved["decision"]["stage"] == "capacity"
    assert "koeloft" in saved["decision"]["detail"]
    assert env.R_.recent_refusals(owner_user_id=ANDEN, code="CAPACITY")[0]["decision_id"] == saved["decision_id"]


def test_activation_refusal_persists_reasons_and_never_pollutes_latest_for_agent(env):
    from core.runtime.db_agent_runtime import create_agent_registry_entry
    from core.services.agent_activation import ensure_activation
    from core.services.agent_contract_projection import overview

    aid = "agent-vagt-refusal"
    create_agent_registry_entry(agent_id=aid, role="watcher", goal="overvaag", persistent=True)
    env.c_.bind_agent_owner(agent_id=aid, owner_user_id=ANDEN, owner_session_id=env.sid_)
    env.cands_()

    res = ensure_activation(aid)
    assert res["status"] == "refused" and res["code"] == "MODEL_UNAVAILABLE"
    assert env.n("agent_assignments") == 0

    # latest_for_agent JOIN'er agent_assignments, saa en afvist aktivering forfalsker ikke seneste rute
    assert env.R_.latest_for_agent(aid) is None
    # Projektionen paavirkes ikke af afviste ruter uden assignment
    ov = overview(ANDEN, scope="all")
    assert ov["status"] == "ok"

    refusals = env.R_.recent_refusals(owner_user_id=ANDEN, agent_id=aid, code="MODEL_UNAVAILABLE")
    assert len(refusals) == 1
    assert refusals[0]["decision_id"] == res["route_decision_id"]
    assert refusals[0]["decision"]["activation"] is True
    assert refusals[0]["decision"]["reasons"] == res["reasons"]


def test_refusal_trace_failure_never_masks_the_original_dispatch_refusal(env, monkeypatch):
    env.cands_()
    monkeypatch.setattr(
        env.R_, "record_refusal",
        lambda **kw: (_ for _ in ()).throw(sqlite3.OperationalError("database is locked")),
    )
    out = env.d(ANDEN)
    assert (out["status"], out["code"], out["phase"]) == ("error", "MODEL_UNAVAILABLE", "admission")
    assert out["reasons"]
    assert "route_decision_id" not in out


def test_post_spawn_unbound_capacity_race_persists_route_and_capacity_reason(env, monkeypatch):
    env.cands_(FREE)
    monkeypatch.setattr(
        "core.services.agent_runtime_spawn.spawn_agent_task",
        lambda **kw: {"agent_id": "agent-unbound-race"},
    )
    monkeypatch.setattr(
        env.svc_, "_capacity_error",
        lambda owner, parent: None if not hasattr(env, "_hit") else env.svc_._err("CAPACITY", "global koeloft 24"),
    )
    # Foerste _capacity_error (foer spawn) slipper igennem; andet (efter a is None) rammer CAPACITY
    calls = {"n": 0}

    def cap(owner, parent):
        calls["n"] += 1
        return None if calls["n"] == 1 else env.svc_._err("CAPACITY", "global koeloft 24")

    monkeypatch.setattr(env.svc_, "_capacity_error", cap)
    out = env.d(ANDEN, role="executor")

    assert (out["status"], out["code"]) == ("error", "CAPACITY")
    assert env.n("agent_assignments") == 0
    saved = env.R_.get_decision(out["route_decision_id"])
    assert saved is not None and saved["route_source"] == "refused"
    assert (saved["provider"], saved["model"]) == FREE
    assert saved["decision"]["stage"] == "capacity"
    assert saved["decision"]["detail"] == "global koeloft 24"



# ── R12 (review 7/12-2026) ───────────────────────────────────────────────────
def test_extra_kan_ikke_overskrive_kontraktfelterne_i_et_afslag(env):
    """``decision.update(extra)`` kørte EFTER kontraktfelterne: et ``extra`` med
    nøglen ``outcome`` eller ``code`` ville stille et afslag som noget andet. Nuværende
    kald bruger kun sikre nøgler — det her låser det mod fremtidige."""
    saved = env.R_.record_refusal(
        owner_user_id=ANDEN, code="MODEL_UNAVAILABLE", detail="ingen model", stage="model_policy",
        extra={"outcome": "accepted", "code": "OK", "route_source": "explicit",
               "contract": "andet", "options": ["a"]},
    )
    d = env.R_.get_decision(saved["decision_id"])["decision"]
    assert (d["outcome"], d["code"], d["route_source"], d["contract"]) == (
        "refused", "MODEL_UNAVAILABLE", "refused", "agent-route-v1")
    assert d["options"] == ["a"], "nye nøgler skal stadig komme med"


def test_projektionens_rutelaesning_loader_ikke_afviste_raekker(env):
    """``_routes(owner)`` læser alle ejerens beslutningsrækker ved hver projektion.
    Afviste rækker har en unik ``refused-<hex>``-nøgle og slås aldrig op — de skulle
    ikke indlæses. Rigtig sqlite: en fake kan ikke se en ny WHERE-gren."""
    from core.services import agent_contract_projection as proj

    env.cands_()
    for rolle in ("researcher", "executor", "coder"):
        assert env.d(ANDEN, role=rolle)["code"] == "MODEL_UNAVAILABLE"
    assert env.n("agent_route_decisions") == 3
    assert proj._routes(ANDEN) == {}

    # Positiv kontrol: en ægte beslutning med assignment læses stadig.
    env.R_.record_decision(
        assignment_id="asg-ægte", agent_id="a1", owner_user_id=ANDEN,
        decision={"route_source": "agent_pool", "provider": "kilo", "model": "m"}, attempt=1)
    assert list(proj._routes(ANDEN)) == ["asg-ægte"]
