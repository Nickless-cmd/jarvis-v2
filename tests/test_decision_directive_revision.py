"""Regressionstests: en semantisk direktivrevision arver ikke gammel adherence.

Fundet (side-9634aa5628, 23/12-2026): ``dec_3f1756a144a4`` fik et nyt direktiv,
men bar stadig adherence 0,90 fra den gamle revision og blev derfor filtreret
væk af gaten (≥ 0,60) — den nye instruktion nåede aldrig den effektive prompt.
"""
from __future__ import annotations

import sqlite3

import pytest


@pytest.fixture()
def tmp_db(monkeypatch, tmp_path):
    from core.runtime import db_decisions as mod

    db_path = tmp_path / "decisions-revision-test.db"
    monkeypatch.setattr(mod, "connect", lambda: _connect_row(str(db_path)))
    conn = sqlite3.connect(str(db_path))
    mod._ensure_tables(conn)
    conn.close()
    return mod


def _connect_row(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def test_semantisk_direktivaendring_nulstiller_arvede_adherence(tmp_db):
    d = tmp_db.create_decision(directive="Tegn flader i slutsvaret.")
    did = d["decision_id"]
    for _ in range(3):
        tmp_db.append_review(decision_id=did, verdict="kept")
    assert tmp_db.get_decision(did)["adherence_score"] == 1.0

    u = tmp_db.update_decision(did, directive="Flader må tegnes i en substantiel syntese undervejs.")
    assert u["adherence_score"] is None
    assert u["directive_revised_at"]
    assert u["adherence_score"] is None
    assert u["directive_revised_at"] >= d["updated_at"]


def test_kun_domme_efter_revisionen_taeller(tmp_db):
    d = tmp_db.create_decision(directive="Gammel regel.")
    did = d["decision_id"]
    for _ in range(3):
        tmp_db.append_review(decision_id=did, verdict="kept")
    tmp_db.update_decision(did, directive="Ny regel med anden betydning.")
    for _ in range(3):
        tmp_db.append_review(decision_id=did, verdict="broken")
    assert tmp_db.get_decision(did)["adherence_score"] == 0.0


def test_whitespace_og_case_er_ikke_en_semantisk_aendring(tmp_db):
    d = tmp_db.create_decision(directive="Pause before replying when unsure.")
    did = d["decision_id"]
    for _ in range(3):
        tmp_db.append_review(decision_id=did, verdict="kept")
    u = tmp_db.update_decision(did, directive="  pause before replying   when unsure. ")
    assert u["adherence_score"] == 1.0
    assert not u.get("directive_revised_at")


def test_forsinket_dom_med_gammel_revision_taeller_ikke(tmp_db):
    """En dom skrevet EFTER revisionen om adfærd fra FØR bærer den gamle
    revision og må ikke påvirke den nye score (GPT-review 23/12)."""
    d = tmp_db.create_decision(directive="Gammel regel.")
    did = d["decision_id"]
    tmp_db.update_decision(did, directive="Ny regel.")
    # Forsinket dom: indsat nu, men bundet til den gamle revision.
    with tmp_db.connect() as conn:
        conn.execute(
            "INSERT INTO behavioral_decision_reviews "
            "(review_id, decision_id, created_at, verdict, revision_at) "
            "VALUES (?, ?, ?, ?, ?)",
            ("rev_late_1", did, tmp_db._now_iso(), "kept", None),
        )
        conn.commit()
    assert tmp_db.get_decision(did)["adherence_score"] is None


def test_samtidig_revision_overskrives_ikke_af_gl_beregnet_score(tmp_db, monkeypatch):
    """Compare-and-set: en revision der sker mellem læs og skriv må ikke få
    sin adherence_score overskrevet med en score regnet før revisionen."""
    d = tmp_db.create_decision(directive="Gammel regel.")
    did = d["decision_id"]
    for _ in range(3):
        tmp_db.append_review(decision_id=did, verdict="kept")
    assert tmp_db.get_decision(did)["adherence_score"] == 1.0

    original = tmp_db._verified_adherence

    def concurrent_revision(conn, decision_id):
        score, last, unknown = original(conn, decision_id)
        # En anden proces reviderer direktivet lige efter vi har læst scoren.
        conn.execute(
            "UPDATE behavioral_decisions SET directive_revised_at = ?, adherence_score = NULL "
            "WHERE decision_id = ?",
            ("2099-01-01T00:00:00+00:00", decision_id),
        )
        return score, last, unknown

    monkeypatch.setattr(tmp_db, "_verified_adherence", concurrent_revision)
    tmp_db.append_review(decision_id=did, verdict="kept")
    after = tmp_db.get_decision(did)
    assert after["directive_revised_at"]
    assert after["adherence_score"] is None


def test_gaten_viser_revideret_direktiv_som_nyt_umalt(tmp_db, monkeypatch):
    from core.services import decision_adherence_gate as gate

    d = tmp_db.create_decision(directive="Gammel regel.")
    did = d["decision_id"]
    for _ in range(3):
        tmp_db.append_review(decision_id=did, verdict="kept")
    tmp_db.update_decision(did, directive="Ny revideret regel.")
    monkeypatch.setattr("core.services.behavioral_decisions.list_active_decisions",
                        lambda **k: [tmp_db.get_decision(did)])
    monkeypatch.setattr("core.services.behavioral_decisions.count_decisions", lambda **k: 1)
    tekst = gate.decision_adherence_section()
    assert did in tekst
    assert "NY forpligtelse" in tekst
