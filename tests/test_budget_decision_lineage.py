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
        # 90.000 > researcher-default (60.000) → klemt af rollens default.
        beslutning = _budget_decision("researcher", 90_000)
        assert beslutning["lowered_by"] == "role_default"
        assert beslutning["effective"] == 60_000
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
    assert budget.get("tokens") == 60_000, (
        "den EFFEKTIVE graense skal staa i budgettet, ikke det oenskede tal"
    )
    assert "decision" in budget, (
        "beslutningen mangler i budgettet — saa er en nedjustering usynlig i "
        "observability og lineage"
    )
    assert budget["decision"]["lowered_by"] == "role_default"
    assert budget["decision"]["requested"] == 90_000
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
