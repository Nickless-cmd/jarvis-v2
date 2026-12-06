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


def test_continue_aendrer_ikke_udfaldet():
    """`partial` bærer feedbacken i payloaden; udfaldet er stadig et svar."""
    from core.services import agent_runtime_spawn as s

    assert s._delivery_verdict_outcome("a1", {"delivery_action": "continue"}) == ("", "", "")


def test_uden_dom_aendres_intet():
    """Et run uden dom (legacy/testrute) må ikke ændre udfald."""
    from core.services import agent_runtime_spawn as s

    assert s._delivery_verdict_outcome("a1", {}) == ("", "", "")
