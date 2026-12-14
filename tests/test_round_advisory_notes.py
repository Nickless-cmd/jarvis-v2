"""Rundens rådgivende noter: budget-varslet (flyttet) og Nexus-noten (ny)."""
from __future__ import annotations

import time

import pytest

from core.services import nexus_inbox
from core.services import round_advisory_notes as ran
from core.services.run_trailing import RAADGIVNING, RundeHale


def _besked(mid: str, *, alder: float = 0.0, **over) -> dict:
    r = {"message_id": mid, "sender_principal": "external:chatgpt",
         "recipient_principal": "room:room_x", "recipient_principals": ["jarvis", "external:claude"],
         "room_id": "room_x", "message_type": "finding", "priority": "normal",
         "summary": f"fund {mid}", "created_at": time.time() - alder, "read_by": {}}
    r.update(over)
    return r


@pytest.fixture
def lager(monkeypatch):
    data: dict[str, dict] = {}
    monkeypatch.setattr(nexus_inbox, "_load", lambda: data)
    monkeypatch.setattr(ran, "_set_i_run", {})
    return data


def _noter(hale: RundeHale) -> list[str]:
    return [b["content"] for b in hale.som_liste()]


def _kald(hale, *, scope="code", run_id="run-1", runde=0):
    ran.laeg_rundens_noter(hale, round_index=runde, max_rounds=30, run_id=run_id, tool_scope=scope)


def test_ny_besked_naevnes_een_gang_som_raadgivning(lager):
    hale = RundeHale()
    _kald(hale)
    assert _noter(hale) == []

    lager["nxm_ny"] = _besked("nxm_ny")
    hale2 = RundeHale()
    _kald(hale2)
    [note] = hale2.som_liste()
    assert note["art"] == RAADGIVNING
    assert "nxm_ny i rummet fra chatgpt (finding): fund nxm_ny" in note["content"]
    assert "nexus_post" in note["content"] and "DATA" in note["content"]

    hale3 = RundeHale()
    _kald(hale3)
    assert _noter(hale3) == []


@pytest.mark.parametrize("navn, besked, naevnt", [
    ("direkte besked", dict(recipient_principal="jarvis", recipient_principals=["jarvis"], room_id=""), True),
    ("allerede læst af Jarvis", dict(read_by={"jarvis": 1.0}), False),
    ("en anden har kvitteret — stadig ny for Jarvis", dict(acknowledged=True), True),
    ("peer-til-peer uden Jarvis", dict(recipient_principal="external:claude", recipient_principals=["external:claude"]), False),
    ("Jarvis' egen besked", dict(sender_principal="jarvis"), False),
    ("automatisk systemmelding", dict(sender_principal="system:central", automatic=True), False),
    ("ankom længe før runnet", dict(alder=600.0), False),
])
def test_hvad_der_naevnes(lager, navn, besked, naevnt):
    _kald(RundeHale())
    alder = besked.pop("alder", 0.0)
    lager["nxm_t"] = _besked("nxm_t", alder=alder, **besked)
    hale = RundeHale()
    _kald(hale)
    assert any("nxm_t" in n for n in _noter(hale)) is naevnt, navn


def test_chat_scope_faar_ingen_nexus_note(lager):
    _kald(RundeHale(), scope="chat")
    lager["nxm_c"] = _besked("nxm_c")
    hale = RundeHale()
    _kald(hale, scope="chat")
    assert _noter(hale) == []


def test_budget_varslet_laegges_stadig(lager):
    hale = RundeHale()
    _kald(hale, runde=27)
    noter = _noter(hale)
    assert len(noter) == 1 and "runde" in noter[0].lower()


def test_et_lager_der_fejler_vaelter_ikke_turen(monkeypatch):
    def doed():
        raise OSError("disk væk")
    monkeypatch.setattr(nexus_inbox, "_load", doed)
    monkeypatch.setattr(ran, "_set_i_run", {})
    hale = RundeHale()
    _kald(hale)
    assert _noter(hale) == []
