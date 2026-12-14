"""Negation/attribution og revisionsspor pr. dom (side-81783a270c)."""
from __future__ import annotations

import sqlite3

import pytest

from core.services.claim_scanner import detect_fabricated_work_claims as det


@pytest.mark.parametrize("tekst", [
    "Jeg har ikke rettet koden i denne runde.",
    "Du har rettet mig om det samme 2 gange.",
    "Agenten skriver at den har rettet filen.",
    "Bjørn skrev: «jeg har rettet koden» men det passer ikke.",
    'Reporteren sagde "har committet" i går.',
])
def test_negation_attribution_og_citat_er_ikke_min_paastand(tekst):
    assert det(tekst, []) == []


def test_egen_paastand_flagges_stadig():
    assert det("Jeg har rettet koden.", [])


def test_negation_i_forrige_saetning_frikender_ikke():
    assert det("Det er ikke svært. Jeg har rettet koden.", [])


def test_senere_egen_paastand_efter_negeret_fanges():
    assert det("Jeg har ikke rettet a.py. Jeg har rettet b.py.", [])


@pytest.fixture
def audit_db(tmp_path, monkeypatch):
    from core.runtime import db_gate_verdicts as g
    sti = str(tmp_path / "a.db")
    monkeypatch.setattr(g, "connect", lambda: sqlite3.connect(sti))
    return sti, g


def test_en_post_pr_dom_med_match_moenster_og_vaerktoejer(audit_db):
    sti, g = audit_db
    from core.services.gate_adapters import fabricated_claim_adapter
    fabricated_claim_adapter({"text": "Jeg har rettet koden og committet den.",
                              "tool_names": ["read_file"], "run_id": "r1",
                              "session_id": "s1"})
    rows = sqlite3.connect(sti).execute(
        "SELECT run_id, pattern_name, matched_text, tools_in_run "
        "FROM fabricated_claim_audit").fetchall()
    assert len(rows) == 2
    assert {r[1] for r in rows} == {"committed", "modification_claim"}
    assert all(r[0] == "r1" and r[2] and r[3] == '["read_file"]' for r in rows)


def test_dom_uden_match_kan_ikke_gemmes(audit_db):
    _, g = audit_db
    with pytest.raises(ValueError):
        g.record_claim_audit(run_id="r", session_id="s", pattern_name="committed",
                             matched_text="  ", tools_in_run=[])
