"""Fase E: dommen skal styre udfaldet — ikke bare være et felt.

Hvorfor filen findes
--------------------
`delivery_action` blev sat på CLI-resultatet, men havde nul produktions-
forbrugere: dommen var ren information på et run der gik videre uanset hvad.
Det er præcis fejlformen ved `resume_deferred`, som Bjørn afviste 6/12-2026.

`_delivery_verdict_outcome` er forbrugeren. Testene her fæstner hver gren:

  reject      -> runnet lukkes som ``declined`` (leverancen er ikke løst)
  integrate   -> den EKSISTERENDE integrationskontrol anmodes
  investigate -> Centralen får et signal Jarvis kan se
  continue    -> feedbacken bæres i payloaden; udfaldet ændres ikke

Og den vigtigste: en dom der fejler må ALDRIG vælte et run der ellers
sluttede. En observatør må ikke kunne vælte det den observerer.
"""

from __future__ import annotations


def test_reject_lukker_runnet_som_declined():
    """En leverance der ikke løste opgaven må ikke stå som `completed`."""
    from core.services import agent_runtime_spawn as s

    status, kode, fase = s._delivery_verdict_outcome(
        "a1", {"delivery_action": "reject", "delivery_verdict": "not_solved"}
    )
    assert status == "declined"
    assert kode == "DELIVERY_NOT_SOLVED"
    assert fase == "delivery"


def test_integrate_anmoder_den_eksisterende_kontrol(monkeypatch):
    """`solved` skal gå videre til integrationskontrollen — ikke merges selv."""
    from core.runtime import db_agent_contract as dc
    from core.services import agent_integration as ai
    from core.services import agent_runtime_spawn as s

    kaldt: dict = {}
    monkeypatch.setattr(
        ai, "request_integration",
        lambda **k: kaldt.update(k) or {"status": "approval_requested"},
    )
    monkeypatch.setattr(
        dc, "open_assignment_for_agent",
        lambda aid: {"assignment_id": "asg-1", "owner_user_id": "bjorn",
                     "origin_session_id": "sess-9"},
    )

    status, kode, fase = s._delivery_verdict_outcome("a1", {"delivery_action": "integrate"})
    assert (status, kode, fase) == ("", "", "")
    assert kaldt["assignment_id"] == "asg-1", kaldt
    assert kaldt["owner_user_id"] == "bjorn", kaldt
    assert kaldt["origin_session_id"] == "sess-9", kaldt


def test_integrate_fejl_vaelter_ikke_runnet(monkeypatch):
    """Et læsende run har intet worktree — anmodningen kaster, runnet må ikke."""
    from core.runtime import db_agent_contract as dc
    from core.services import agent_integration as ai
    from core.services import agent_runtime_spawn as s

    def _kast(**k):
        raise RuntimeError("agenten har ikke aendret noget at integrere")

    monkeypatch.setattr(ai, "request_integration", _kast)
    monkeypatch.setattr(dc, "open_assignment_for_agent", lambda aid: {"assignment_id": "asg-1"})

    assert s._delivery_verdict_outcome("a1", {"delivery_action": "integrate"}) == ("", "", "")


def test_investigate_sender_signal_til_centralen(monkeypatch):
    """`unverifiable` er hverken ja eller nej — Jarvis skal kunne se den."""
    from core.services import agent_runtime_spawn as s
    import core.services.central_core as cc

    fanget: dict = {}

    class _C:
        def observe(self, payload):
            fanget.update(payload)

    monkeypatch.setattr(cc, "central", lambda: _C())

    status, kode, fase = s._delivery_verdict_outcome(
        "a1", {"delivery_action": "investigate", "delivery_verdict": "unverifiable",
               "delivery_reason": "sporet kunne ikke læses"},
    )
    assert (status, kode, fase) == ("", "", "")
    assert fanget["nerve"] == "delivery_unverifiable"
    assert fanget["verdict"] == "unverifiable"
    assert fanget["agent_id"] == "a1"


def test_continue_sender_agenten_tilbage_med_feedback(monkeypatch):
    """`partial` skal UDLØSE en fortsættelse — ikke bare bære en note.

    (6/12-2026) Indtil nu blev feedbacken lagt i payloaden og agenten aldrig
    sendt tilbage: en mangelfuld leverance var i praksis en fejlet agent.
    Fortsættelsen genbruger `followup_agent` — nyt assignment, nyt run, samme
    agent-id — frem for en egen gen-dispatch.
    """
    from core.runtime import db_agent_contract as dc
    from core.runtime import db_agent_runtime as dr
    from core.services import agent_contract_service as svc
    from core.services import agent_runtime_spawn as s

    kaldt: dict = {}
    monkeypatch.setattr(
        dc, "open_assignment_for_agent",
        lambda aid: {"assignment_id": "asg-7", "owner_user_id": "bjorn",
                     "origin_session_id": "sess-1", "parent_run_id": "run-0",
                     "goal": "byg X", "expected_result": "X virker"},
    )
    monkeypatch.setattr(dr, "get_agent_registry_entry", lambda aid: {"budget_tokens": 4000})
    monkeypatch.setattr(s, "_fortsaettelser_brugt", lambda **k: 0)
    monkeypatch.setattr(
        svc, "followup_agent",
        lambda **k: kaldt.update(k) or {"status": "accepted", "assignment_id": "asg-8"},
    )

    status, kode, fase = s._delivery_verdict_outcome(
        "a1", {"delivery_action": "continue", "delivery_verdict": "partial",
               "delivery_reason": "testen er ikke skrevet"},
    )
    assert (status, kode, fase) == ("", "", ""), "fortsættelsen må ikke lukke runnet"
    assert kaldt["agent_id"] == "a1"
    assert kaldt["operation"] == "delivery_continue"
    assert "testen er ikke skrevet" in kaldt["goal"], kaldt["goal"]
    assert "byg X" in kaldt["goal"], "det oprindelige mandat forsvandt"
    assert kaldt["budget_tokens"] == 4000, "budgetmandatet blev ikke arvet"


def test_continue_har_et_loft_saa_den_ikke_koerer_i_ring(monkeypatch):
    """En dommer der svarer `partial` hver gang må ikke sende agenten i ring."""
    from core.runtime import db_agent_contract as dc
    from core.runtime import db_agent_runtime as dr
    from core.services import agent_contract_service as svc
    from core.services import agent_runtime_spawn as s

    kaldt: list = []
    monkeypatch.setattr(
        dc, "open_assignment_for_agent",
        lambda aid: {"assignment_id": "asg-7", "owner_user_id": "bjorn",
                     "origin_session_id": "sess-1", "goal": "byg X"},
    )
    monkeypatch.setattr(dr, "get_agent_registry_entry", lambda aid: {"budget_tokens": 4000})
    monkeypatch.setattr(s, "_fortsaettelser_brugt", lambda **k: s._MAX_DELIVERY_CONTINUATIONS)
    monkeypatch.setattr(svc, "followup_agent", lambda **k: kaldt.append(k) or {"status": "accepted"})

    status, kode, fase = s._delivery_verdict_outcome("a1", {"delivery_action": "continue"})
    assert status == "declined", "loftet blev ikke håndhævet"
    assert kode == "DELIVERY_NOT_SOLVED"
    assert kaldt == [], "der blev startet en fortsættelse efter loftet"


def test_continue_der_ikke_kan_oprettes_lukker_som_ikke_loest(monkeypatch):
    """Kan fortsættelsen ikke oprettes, må runnet ikke se ud som en succes."""
    from core.runtime import db_agent_contract as dc
    from core.runtime import db_agent_runtime as dr
    from core.services import agent_contract_service as svc
    from core.services import agent_runtime_spawn as s

    monkeypatch.setattr(
        dc, "open_assignment_for_agent",
        lambda aid: {"assignment_id": "asg-7", "owner_user_id": "bjorn",
                     "origin_session_id": "sess-1", "goal": "byg X"},
    )
    monkeypatch.setattr(dr, "get_agent_registry_entry", lambda aid: {"budget_tokens": 4000})
    monkeypatch.setattr(s, "_fortsaettelser_brugt", lambda **k: 0)
    monkeypatch.setattr(
        svc, "followup_agent",
        lambda **k: {"status": "error", "error_code": "POLICY_DENIED"},
    )

    status, kode, fase = s._delivery_verdict_outcome("a1", {"delivery_action": "continue"})
    assert (status, kode, fase) == ("declined", "DELIVERY_NOT_SOLVED", "delivery")


def test_continue_arver_det_resterende_budget_ikke_loftet(monkeypatch):
    """Fortsættelsen må ikke give ny kvote — kun det der er tilbage.

    (6/12-2026) Første version sendte agentens `budget_tokens` videre, så to
    fortsættelser gav tre gange opgavens kvote. Bjørn bad om at fase G
    verificar at fortsættelsen bevarer det RESTERENDE budget.
    """
    from core.runtime import db_agent_contract as dc
    from core.runtime import db_agent_runtime as dr
    from core.services import agent_contract_service as svc
    from core.services import agent_runtime_spawn as s

    kaldt: dict = {}
    monkeypatch.setattr(
        dc, "open_assignment_for_agent",
        lambda aid: {"assignment_id": "asg-7", "owner_user_id": "bjorn",
                     "origin_session_id": "sess-1", "goal": "byg X"},
    )
    monkeypatch.setattr(
        dr, "get_agent_registry_entry",
        lambda aid: {"budget_tokens": 4000, "tokens_burned": 1500},
    )
    monkeypatch.setattr(s, "_fortsaettelser_brugt", lambda **k: 0)
    monkeypatch.setattr(
        svc, "followup_agent",
        lambda **k: kaldt.update(k) or {"status": "accepted"},
    )

    status, _, _ = s._delivery_verdict_outcome("a1", {"delivery_action": "continue"})
    assert (status, kaldt["budget_tokens"]) == ("", 2500), kaldt


def test_continue_med_opbrugt_budget_lukker_som_ikke_loest(monkeypatch):
    """En fortsættelse uden kvote ville starte et run der ikke kan fuldføre."""
    from core.runtime import db_agent_contract as dc
    from core.runtime import db_agent_runtime as dr
    from core.services import agent_contract_service as svc
    from core.services import agent_runtime_spawn as s

    kaldt: list = []
    monkeypatch.setattr(
        dc, "open_assignment_for_agent",
        lambda aid: {"assignment_id": "asg-7", "owner_user_id": "bjorn",
                     "origin_session_id": "sess-1", "goal": "byg X"},
    )
    monkeypatch.setattr(
        dr, "get_agent_registry_entry",
        lambda aid: {"budget_tokens": 4000, "tokens_burned": 4000},
    )
    monkeypatch.setattr(s, "_fortsaettelser_brugt", lambda **k: 0)
    monkeypatch.setattr(svc, "followup_agent", lambda **k: kaldt.append(k) or {"status": "accepted"})

    status, kode, fase = s._delivery_verdict_outcome("a1", {"delivery_action": "continue"})
    assert (status, kode, fase) == ("declined", "DELIVERY_NOT_SOLVED", "delivery")
    assert kaldt == [], "der blev startet en fortsættelse uden kvote"


def test_continue_uden_assignment_aendrer_intet(monkeypatch):
    """Uden et assignment findes der ingen opgave at fortsætte."""
    from core.runtime import db_agent_contract as dc
    from core.services import agent_runtime_spawn as s

    monkeypatch.setattr(dc, "open_assignment_for_agent", lambda aid: None)
    status, kode, fase = s._delivery_verdict_outcome("a1", {"delivery_action": "continue"})
    assert (status, kode, fase) == ("declined", "DELIVERY_NOT_SOLVED", "delivery")


def test_uden_dom_aendres_intet():
    """Et run uden dom (legacy/testrute) må ikke ændre udfald."""
    from core.services import agent_runtime_spawn as s

    assert s._delivery_verdict_outcome("a1", {}) == ("", "", "")
