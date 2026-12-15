"""Budgetbeslutningen skal kunne SES i assignmentet — ikke kun i en loglinje.

Målt 8/12-2026: `_budget_decision` klemte et ønske på 90.000 ned til rollens
default (fx 60.000), og klampningen forsvandt. Den blev logget, men nåede aldrig
assignmentets `budget_json`, så en kørsel der døde på loftet kunne ikke bagefter
forklares: tallet stod der, men BEGRUNDELSEN var væk.

Kæden der måles::

    agent_task_facade._budget_decision  (rollens default vs. ønsket)
      → dispatch_agent(contract={"budget_decision": …})
        → agent_runtime_spawn(**(contract or {}))
          → bind_new_agent(budget_decision=…)
            → accept_assignment(budget={"tokens": …, "decision": …})
              → agent_assignments.budget_json

Testen fanger den svage søms: at beslutningen blev tabt mellem to lag. Derfor
monkeypatches `accept_assignment`, så vi ser præcis hvad der bliver sendt —
ikke hvad der tilfældigvis står i en tabel bagefter.
"""
from __future__ import annotations

import json

import pytest


def test_budget_decision_naar_assignmentets_budget():
    """Beslutningen følger med hele vejen til det budget-dict der persisteres."""
    from core.services import agent_contract_bridge as bridge
    from core.services.agent_task_facade import _budget_decision

    fanget: dict = {}

    def _fake_accept(**kwargs):
        fanget.update(kwargs)
        return {"assignment_id": "asg-test", "status": "queued"}

    # Bridge henter `accept_assignment` fra db-modulet INDE i funktionen, saa det
    # er dér patchen skal sidde. En patch paa bridge-modulet bliver aldrig set —
    # praecis den maalefaelde der goer en groen test vaerdiloes.
    from core.runtime import db_agent_contract as dbc
    oprindelig = dbc.accept_assignment
    dbc.accept_assignment = _fake_accept
    try:
        # 90.000 > researcher-default (60.000) men under rollens LOFT (200.000):
        # et hoejere oenske er en TILDELING, ikke en eskalering. Defaulten er et
        # udgangspunkt — ellers kan en omfattende opgave aldrig bestilles.
        beslutning = _budget_decision("researcher", 90_000)
        assert beslutning["lowered_by"] is None
        assert beslutning["effective"] == 90_000
        assert beslutning["granted"] == 90_000
        assert beslutning["role_default"] == 60_000
        assert beslutning["role_ceiling"] == 200_000
        assert beslutning["requested"] == 90_000

        bridge.bind_new_agent(
            agent_id="agent-budget-test",
            parent_agent_id="jarvis",
            goal="bevis at beslutningen naar assignmentet",
            persistent=False,
            context={"user_id": "bjorn", "parent_session_id": "sess-budget-test"},
            budget_tokens=beslutning["effective"],
            result_contract={"summary": True},
            budget_decision=beslutning,
        )
    finally:
        dbc.accept_assignment = oprindelig

    assert fanget, "accept_assignment blev aldrig kaldt — bindingen faldt igennem"
    budget = fanget.get("budget") or {}
    assert budget.get("tokens") == 90_000, (
        "den EFFEKTIVE graense skal staa i budgettet, ikke det oenskede tal"
    )
    assert "decision" in budget, (
        "beslutningen mangler i budgettet — saa er en nedjustering usynlig i "
        "observability og lineage"
    )
    assert budget["decision"]["lowered_by"] is None
    assert budget["decision"]["requested"] == 90_000
    assert budget["decision"]["role_ceiling"] == 200_000
    # Den skal kunne serialiseres: budget_json er en TEXT-kolonne.
    json.dumps(budget)


def test_budget_decision_er_tom_naar_intet_blev_klemt():
    """Uden klampning er der intet at forklare — og intet at gemme."""
    from core.services.agent_task_facade import _budget_decision

    d = _budget_decision("critic", 16_000)
    assert d["lowered_by"] is None
    assert d["effective"] == 16_000
    assert d["requested"] == 16_000


def test_budget_decision_lader_et_mindre_onske_saenke_graensen():
    """Never-escalate: et model-suppleret tal maa kun traekke NED."""
    from core.services.agent_task_facade import _budget_decision

    d = _budget_decision("researcher", 5_000)
    assert d["lowered_by"] == "caller"
    assert d["effective"] == 5_000


def test_budget_json_raekken_er_persisteret_i_en_isoleret_database(isolated_runtime):
    """Den FAKTISKE række — ikke hvad der blev sendt til funktionen.

    GPT's afgrænsning (8/12-2026): testen ovenfor monkeypatcher
    ``accept_assignment`` og beviser dermed overleveringen, men ERSTATTER selve
    databasefunktionen. En grøn test på den søm kan ikke se om INSERT'en skriver
    beslutningen. Her køres den rigtige funktion mod en isoleret sqlite, og
    rækken læses tilbage med SQL.
    """
    import json as _json

    from core.runtime import db_agent_contract as dbc
    from core.runtime.db_agent_runtime import create_agent_registry_entry
    from core.services.agent_task_facade import _budget_decision

    create_agent_registry_entry(agent_id="agent-budget-db", role="researcher", goal="g")
    _c = dbc._conn()
    _c.execute("UPDATE agent_registry SET owner_user_id='bjorn' WHERE agent_id='agent-budget-db'")
    _c.commit()
    _c.close()

    beslutning = _budget_decision("researcher", 90_000)
    assert beslutning["effective"] == 90_000

    acc = dbc.accept_assignment(
        agent_id="agent-budget-db",
        owner_user_id="bjorn",
        origin_session_id="sess-budget-db",
        goal="bevis at raekken baerer beslutningen",
        parent_agent_id="jarvis",
        parent_run_id="run-parent",
        budget={"tokens": beslutning["effective"], "decision": beslutning},
    )
    assert acc.get("assignment_id"), acc

    conn = dbc._conn()
    try:
        row = conn.execute(
            "SELECT budget_json FROM agent_assignments WHERE assignment_id = ?",
            (acc["assignment_id"],),
        ).fetchone()
    finally:
        conn.close()

    assert row is not None, "assignmentet blev ikke skrevet"
    budget = _json.loads(row[0])
    assert budget["tokens"] == 90_000, "det effektive budget stod ikke i raekken"
    assert budget["decision"]["requested"] == 90_000
    assert budget["decision"]["role_default"] == 60_000
    assert budget["decision"]["role_ceiling"] == 200_000
    assert budget["decision"]["lowered_by"] is None


def test_loftet_klemmer_og_det_kan_ses_i_raekken(isolated_runtime):
    """Et oenske OVER loftet klemt til loftet — og begrundelsen staar i rækken."""
    import json as _json

    from core.runtime import db_agent_contract as dbc
    from core.runtime.db_agent_runtime import create_agent_registry_entry
    from core.services.agent_task_facade import _budget_decision

    create_agent_registry_entry(agent_id="agent-budget-loft", role="critic", goal="g")
    _c = dbc._conn()
    _c.execute("UPDATE agent_registry SET owner_user_id='bjorn' WHERE agent_id='agent-budget-loft'")
    _c.commit()
    _c.close()

    beslutning = _budget_decision("critic", 999_999)
    assert beslutning["lowered_by"] == "role_ceiling"
    assert beslutning["effective"] == 120_000

    acc = dbc.accept_assignment(
        agent_id="agent-budget-loft",
        owner_user_id="bjorn",
        origin_session_id="sess-budget-loft",
        goal="bevis at loftet kan ses",
        parent_agent_id="jarvis",
        parent_run_id="run-parent",
        budget={"tokens": beslutning["effective"], "decision": beslutning},
    )

    conn = dbc._conn()
    try:
        row = conn.execute(
            "SELECT budget_json FROM agent_assignments WHERE assignment_id = ?",
            (acc["assignment_id"],),
        ).fetchone()
    finally:
        conn.close()

    budget = _json.loads(row[0])
    assert budget["tokens"] == 120_000
    assert budget["decision"]["lowered_by"] == "role_ceiling"
    assert budget["decision"]["requested"] == 999_999


def test_parent_remaining_klemmer_under_rollens_loft():
    """En typet, autoritativ restpulje klemmer; nul betyder kun opbrugt."""
    from core.services.agent_budget import BudgetSnapshot, BudgetState
    from core.services.agent_task_facade import _budget_decision

    parent = BudgetSnapshot(
        state=BudgetState.ALLOCATED, allocated_tokens=100_000,
        consumed_tokens=40_000, reserved_tokens=20_000, remaining_tokens=40_000,
        unlimited_authorized=False, source="agent_registry", reason="test",
    )
    b = _budget_decision("researcher", 90_000, parent_budget=parent)
    assert b["granted"] == 90_000
    assert b["effective"] == 40_000
    assert b["lowered_by"] == "parent_remaining"
    assert b["parent_budget"]["state"] == "allocated"

    unlimited = BudgetSnapshot(
        state=BudgetState.UNLIMITED, allocated_tokens=None, consumed_tokens=0,
        reserved_tokens=0, remaining_tokens=None, unlimited_authorized=True,
        source="execution_budget_runs", reason="owner-authoriseret",
    )
    b2 = _budget_decision("researcher", 90_000, parent_budget=unlimited)
    assert b2["effective"] == 90_000
    assert b2["lowered_by"] is None

    exhausted = BudgetSnapshot(
        state=BudgetState.EXHAUSTED, allocated_tokens=100_000,
        consumed_tokens=100_000, reserved_tokens=0, remaining_tokens=0,
        unlimited_authorized=False, source="agent_registry", reason="opbrugt",
    )
    b3 = _budget_decision("researcher", 90_000, parent_budget=exhausted)
    assert b3["effective"] == 0
    assert b3["lowered_by"] == "parent_exhausted"
    assert b3["parent_budget"]["state"] != "unlimited"


def test_reviewer_has_its_own_120k_default_distinct_from_critic():
    from core.services.agent_task_facade import _budget_decision
    r = _budget_decision("reviewer", 0)
    assert r["role_default"] == 120_000 and r["granted"] == 120_000
    assert _budget_decision("critic", 0)["role_default"] == 16_000   # critic uændret
