"""Vagt: nødstoppet virker, og intake fejler LUKKET.

Det vigtige her er retningen: når policyen er slået fra, må et ukendt principal
ikke slippe igennem ved et tilfælde. En test der kun ser at «default er True»
beviser intet om den gren der beskytter ejeren.
"""
from __future__ import annotations

import pytest

from core.runtime import state_store
from core.services import governance_policy


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path)
    return tmp_path


def test_default_er_owner_godkendt_policy() -> None:
    pol = governance_policy.get()
    assert pol["auto_intake"] is True
    assert pol["policy_integration"] is True
    assert "external:chatgpt" in pol["intake_principals"]


def test_kendt_principal_slipper_igennem() -> None:
    ok, why = governance_policy.intake_allowed("external:chatgpt")
    assert ok is True and why == ""


def test_ukendt_principal_afvises() -> None:
    ok, why = governance_policy.intake_allowed("external:fremmed")
    assert ok is False
    assert "intake-policy" in why


def test_noedstop_kraever_en_grund() -> None:
    with pytest.raises(ValueError):
        governance_policy.emergency_stop("   ")


def test_noedstop_slaar_begge_gates_fra_og_intake_feiler_lukket() -> None:
    governance_policy.emergency_stop("mistanke om misbrug")
    pol = governance_policy.get()
    assert pol["auto_intake"] is False
    assert pol["policy_integration"] is False
    assert pol["stopped_reason"] == "mistanke om misbrug"
    # Også en kendt principal skal nu afvises — det er den vigtige retning.
    ok, why = governance_policy.intake_allowed("external:chatgpt")
    assert ok is False
    assert "slået fra" in why


def test_resume_genaabner() -> None:
    governance_policy.emergency_stop("test")
    governance_policy.resume()
    pol = governance_policy.get()
    assert pol["auto_intake"] is True
    assert pol["policy_integration"] is True
    assert pol["stopped_reason"] == ""


def test_gate_report_er_laesbar_for_ejeren() -> None:
    rep = governance_policy.gate_report()
    assert rep["policy"]["auto_intake"] is True
    assert rep["changed"] and rep["unchanged"]
    assert any("registered != authorized" in s for s in rep["unchanged"])
