"""Paused sideopgave med et dødt agent-bånd skal tilbage til puljen (2/12-2026).

MÅLT 2/12-2026: `frigiv_for_assignment` sætter MED VILJE opgaven til `paused`
når assignmentet bliver terminalt — agentens egen påstand om succes er ikke
bevis. Men `paused` står hverken i `ACTIVE_STATUSES` (så den gamle gren sprang
den over) eller i `TERMINAL_STATUSES` (så intet lukkede den). En paused opgave
med et dødt assignment ramte derfor INGEN fejer og stod fast for evigt; den
måtte ryddes manuelt tre gange på én dag.

Grenen flytter den tilbage til `pending` — den LUKKER den ikke. Et dødt bånd
er bevis for at agenten er væk, ikke for at arbejdet er gjort.
"""
from __future__ import annotations

import pytest

from core.services import side_tasks


@pytest.fixture
def lager(monkeypatch):
    state: list = []
    monkeypatch.setattr(side_tasks, "load_json", lambda _k, _d: list(state))
    monkeypatch.setattr(side_tasks, "save_json",
                        lambda _k, items: state.__setitem__(slice(None), items))
    return state


def _paused_med_baand(lager, *, aid="asg-abc123", owner="owner-7"):
    tid = side_tasks.flag(title="Undersøg", prompt="Find årsagen",
                          owner_user_id=owner)["side_task_id"]
    side_tasks.resolve(tid, decision="paused", reason="agent sluttede",
                       lukket_af="runtime")
    lager[0]["assignment_id"] = aid
    return tid


def _status(monkeypatch, svar):
    monkeypatch.setattr(side_tasks, "_assignment_status", lambda _a, _o: svar)


def test_doedt_baand_sender_opgaven_tilbage_til_puljen(lager, monkeypatch):
    tid = _paused_med_baand(lager)
    _status(monkeypatch, "cancelled")
    ud = side_tasks.fej_faerdige()
    assert ud["agent_doed"] == 1 and ud["ids"] == [tid]
    assert lager[0]["status"] == "pending"
    assert "resolved_at" not in lager[0], "opgaven må ikke lukkes — kun flyttes"
    assert "cancelled" in lager[0]["stale_reason"]


def test_levende_baand_roerer_ikke_opgaven(lager, monkeypatch):
    """En agent der stadig arbejder må ikke miste sin opgave."""
    _paused_med_baand(lager)
    _status(monkeypatch, "active")
    ud = side_tasks.fej_faerdige()
    assert ud["agent_doed"] == 0
    assert lager[0]["status"] == "paused"


def test_pause_uden_baand_er_menneskelig_og_roeres_ikke(lager, monkeypatch):
    """En pause uden assignment er en afgørelse, ikke en efterladt agent."""
    tid = side_tasks.flag(title="Vent", prompt="Vent på svar")["side_task_id"]
    side_tasks.resolve(tid, decision="paused", reason="venter på Bjørn")
    kaldt = []
    monkeypatch.setattr(side_tasks, "_assignment_status",
                        lambda a, o: kaldt.append(a) or "cancelled")
    ud = side_tasks.fej_faerdige()
    assert ud["agent_doed"] == 0
    assert lager[0]["status"] == "paused"
    assert kaldt == [], "opslaget må slet ikke gøres uden et bånd"


def test_ukendt_status_flytter_ikke(lager, monkeypatch):
    """«Ved ikke» må ikke betyde «dødt» — flytningen er uigenkaldelig."""
    _paused_med_baand(lager)
    _status(monkeypatch, None)
    ud = side_tasks.fej_faerdige()
    assert ud["agent_doed"] == 0
    assert lager[0]["status"] == "paused"


def test_nyt_baand_koblet_paa_imens_redder_opgaven(lager, monkeypatch):
    """Opslaget og skrivningen er ikke atomiske; et nyt bånd vinder."""
    tid = _paused_med_baand(lager)
    _status(monkeypatch, "failed")

    def _nyt_baand(_a, _o):
        lager[0]["assignment_id"] = "asg-nyt"
        return "failed"

    monkeypatch.setattr(side_tasks, "_assignment_status", _nyt_baand)
    ud = side_tasks.fej_faerdige()
    assert ud["agent_doed"] == 0
    assert lager[0]["status"] == "paused"
    assert lager[0]["assignment_id"] == "asg-nyt"
