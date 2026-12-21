"""Agent-frigivet sideopgave skal ses som «review mangler» (2/12-2026).

MÅLT 2/12-2026: `db_agent_contract.py:491` kalder `frigiv_for_assignment`, som
med vilje sætter opgaven til ``paused`` uden at lukke den — agentens egen
påstand om succes er ikke bevis. Men på indbakke-linjen stod der kun «pauset»,
så en opgave hvor der lå et uafsluttet review så ud som enhver anden pauset
opgave. Samme dag var fem opgaver reelt løst men stadig åbne, og tre dræbte
agenters diffs lå usamlede hen.

Markøren er ikke en ny status og ikke en ny mekanisme: den læser de felter
`frigiv_for_assignment` allerede skriver (`lukket_af`, `assignment_id`) og
lægger dem på den linje `_post` i forvejen bygger.

Det andet led er lige så vigtigt: markøren må IKKE sættes på en opgave der blev
pauset af en anden grund. Ellers bliver den støj, og støj er det samme som
ingen markør.
"""
from __future__ import annotations

import pytest

from core.services import inbox_view
from core.services.inbox_view import Kilder

BJORN = "bjorn"
TID = 1791028800.0


@pytest.fixture(autouse=True)
def _ejeren(ejeren_er_bjorn):
    """`byg_indbakke` viser kun sideopgaver naar laeseren ER ejeren."""
    return ejeren_er_bjorn


def _kilder(side_opgaver):
    tom = {
        "poster": lambda _b: [], "vaekninger": lambda _b: [],
        "jobs": lambda _b: [], "godkendelser": lambda _b: [],
        "planlagte": lambda _b: [], "gentagende": lambda _b: [],
        "proces_lever": lambda _p: True, "turens_wakeup_id": lambda: "",
        "backlog_tal": lambda: 0, "backlog_handling_tal": lambda: 0,
        "side_opgaver": lambda _b: side_opgaver,
    }
    return Kilder(**tom)


def _opgave(**kw):
    grund = {
        "side_task_id": "side-test-1",
        "title": "En opgave",
        "status": "paused",
        "created_at": "2026-12-02T10:00:00+00:00",
    }
    grund.update(kw)
    return grund


def _linje(side_opgaver) -> str:
    v = inbox_view._byg_indbakke_ren(BJORN, kilder=_kilder(side_opgaver), nu_ts=TID)
    assert v.get("status") == "ok", v
    poster = v.get("sideopgaver") or []
    assert poster, f"sideopgaven blev ikke vist: {v.keys()}"
    return str(poster[0].get("linje") or "")


def test_agent_frigivet_opgave_siger_review_mangler():
    """Den tavse gæld: agenten sluttede, opgaven står paused, ingen ved hvorfor."""
    linje = _linje([_opgave(
        status="paused", lukket_af="runtime", assignment_id="asg-abc123",
    )])
    assert "review mangler" in linje, linje
    assert "pauset" in linje, linje


def test_fejlet_agent_taeller_ogsaa():
    linje = _linje([_opgave(
        status="failed", lukket_af="runtime", assignment_id="asg-def456",
    )])
    assert "review mangler" in linje, linje


def test_almindelig_pauset_opgave_faar_ingen_markor():
    """Pauset af en anden grund — fx sovende, eller sat af mig selv. Ingen støj."""
    linje = _linje([_opgave(status="paused")])
    assert "review mangler" not in linje, linje


def test_paused_af_jarvis_faar_ingen_markor():
    """`lukket_af` er ikke runtime: det var en bevidst menneskelig/model-beslutning."""
    linje = _linje([_opgave(
        status="paused", lukket_af="jarvis", assignment_id="asg-abc123",
    )])
    assert "review mangler" not in linje, linje


def test_ventende_opgave_faar_ingen_markor():
    linje = _linje([_opgave(
        status="pending", lukket_af="runtime", assignment_id="asg-abc123",
    )])
    assert "review mangler" not in linje, linje
