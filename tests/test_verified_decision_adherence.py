"""Legacy LLM breach suspicions must not dominate verified adherence."""
from __future__ import annotations

import sqlite3

import pytest

from core.runtime import db_decisions


def _database(monkeypatch, tmp_path):
    path = tmp_path / "decisions.sqlite"

    def connect():
        conn = sqlite3.connect(path)
        conn.row_factory = sqlite3.Row
        return conn

    monkeypatch.setattr(db_decisions, "connect", connect)


@pytest.mark.parametrize(("unknown", "irrelevant", "expected"), [
    (17, 0, None), (2, 0, 1.0), (0, 5, 1.0),
])
def test_score_requires_measured_coverage(monkeypatch, tmp_path, unknown, irrelevant, expected):
    _database(monkeypatch, tmp_path)
    did = db_decisions.create_decision(directive="Observe the decision")["decision_id"]
    for verdict in ["kept"] * 3 + ["unknown"] * unknown + ["irrelevant"] * irrelevant:
        result = db_decisions.append_review(decision_id=did, verdict=verdict, note="Observation")
    assert result["adherence_score"] == expected
    with db_decisions.connect() as conn:
        score, _, unmeasured = db_decisions._verified_adherence(conn, did)
    assert score == expected
    assert unmeasured == unknown


def test_verified_review_ignores_legacy_auto_breaches(monkeypatch, tmp_path):
    _database(monkeypatch, tmp_path)
    did = db_decisions.create_decision(directive="Cite a correction")["decision_id"]
    db_decisions.append_review(
        decision_id=did, verdict="broken", note="Auto-detected breach: possible",
    )
    # Tre tællende domme, ikke én: et maal kraever mere end et par domme
    # (`_MIN_VERDICTS`, 5/10-2026). Se den sidste test i filen.
    db_decisions.append_review(decision_id=did, verdict="kept", note="Observed citation")
    db_decisions.append_review(decision_id=did, verdict="kept", note="Observed citation")
    result = db_decisions.append_review(decision_id=did, verdict="kept", note="Observed citation")
    assert result["adherence_score"] == 1.0


def test_repair_removes_legacy_suspicion_from_existing_scores(monkeypatch, tmp_path):
    _database(monkeypatch, tmp_path)
    did = db_decisions.create_decision(directive="Cite a correction")["decision_id"]
    db_decisions.append_review(decision_id=did, verdict="kept", note="Observed citation")
    db_decisions.append_review(decision_id=did, verdict="kept", note="Observed citation")
    db_decisions.append_review(decision_id=did, verdict="kept", note="Observed citation")
    db_decisions.append_review(
        decision_id=did, verdict="broken", note="Auto-detected breach: possible",
    )
    db_decisions.repair_legacy_auto_adherence()
    result = db_decisions.get_decision(did)
    assert result["adherence_score"] == 1.0
    assert result["last_reviewed_at"] == db_decisions.list_reviews(did)[1]["created_at"]


def test_en_score_dannes_IKKE_paa_under_tre_domme(monkeypatch, tmp_path):
    """Et maal kraever mere end et par domme (5/10-2026).

    Maalt samme dag: 72 af 80 aktive beslutninger havde <=2 taellende domme, og
    ALLE 19 der stod paa 0.0 havde <=2 — ingen havde >=5. Gennemsnittet lober
    over 20 domme, som de fleste beslutninger aldrig naar, saa to domme i traek
    gav 0.0 i ugevis. Testen maaler BEGGE sider: under graensen er svaret «ikke
    maalt» (None), ved graensen dannes scoren.
    """
    _database(monkeypatch, tmp_path)
    did = db_decisions.create_decision(directive="Cite a correction")["decision_id"]
    db_decisions.append_review(decision_id=did, verdict="broken", note="Observed")
    result = db_decisions.append_review(decision_id=did, verdict="broken", note="Observed")
    assert result["adherence_score"] is None, "to domme er ikke et maal"
    result = db_decisions.append_review(decision_id=did, verdict="broken", note="Observed")
    assert result["adherence_score"] == 0.0, "tre domme ER et maal"


def test_repair_marks_auto_only_decision_unreviewed(monkeypatch, tmp_path):
    _database(monkeypatch, tmp_path)
    did = db_decisions.create_decision(directive="Cite a correction")["decision_id"]
    db_decisions.append_review(
        decision_id=did, verdict="broken", note="Auto-detected breach: possible",
    )
    db_decisions.repair_legacy_auto_adherence()
    result = db_decisions.get_decision(did)
    assert result["adherence_score"] is None
    assert result["last_reviewed_at"] is None


def test_to_taellende_og_en_unknown_giver_ikke_et_maal(monkeypatch, tmp_path):
    """2 tællende + 1 unknown → None (under _MIN_VERDICTS = 3)."""
    _database(monkeypatch, tmp_path)
    did = db_decisions.create_decision(directive="Observe the decision")["decision_id"]
    db_decisions.append_review(decision_id=did, verdict="kept", note="Observation")
    db_decisions.append_review(decision_id=did, verdict="kept", note="Observation")
    result = db_decisions.append_review(decision_id=did, verdict="unknown", note="Observation")
    assert result["adherence_score"] is None


def test_tre_taellende_med_daekning_over_halv_faar_en_score(monkeypatch, tmp_path):
    """3 tællende + 1 unknown → dækning 0,75 >= 0,5 og >= 3 domme → score."""
    _database(monkeypatch, tmp_path)
    did = db_decisions.create_decision(directive="Observe the decision")["decision_id"]
    for _ in range(3):
        db_decisions.append_review(decision_id=did, verdict="kept", note="Observation")
    result = db_decisions.append_review(decision_id=did, verdict="unknown", note="Observation")
    assert result["adherence_score"] == 1.0


def test_irrelevante_og_ugyldige_fortraenger_ikke_vinduet(monkeypatch, tmp_path):
    """3 kept efterfulgt af >20 irrelevante/ugyldige rækker må ikke skubbe dem ud af LIMIT 20."""
    _database(monkeypatch, tmp_path)
    did = db_decisions.create_decision(directive="Observe the decision")["decision_id"]
    for _ in range(3):
        db_decisions.append_review(decision_id=did, verdict="kept", note="Observation")
    for _ in range(25):
        result = db_decisions.append_review(decision_id=did, verdict="irrelevant", note="Observation")
    for _ in range(5):
        result = db_decisions.append_review(decision_id=did, verdict="bogus", note="Observation")
    assert result["adherence_score"] == 1.0
    with db_decisions.connect() as conn:
        score, _, unmeasured = db_decisions._verified_adherence(conn, did)
    assert score == 1.0
    assert unmeasured == 0


def test_irrelevante_fortraenger_ikke_unknown(monkeypatch, tmp_path):
    _database(monkeypatch, tmp_path)
    did = db_decisions.create_decision(directive="Observe the decision")["decision_id"]
    for verdict in ["kept"] * 3 + ["unknown"] * 17 + ["irrelevant"] * 30:
        db_decisions.append_review(decision_id=did, verdict=verdict, note="Observation")
    with db_decisions.connect() as conn:
        score, _, unmeasured = db_decisions._verified_adherence(conn, did)
    assert score is None
    assert unmeasured == 17


def test_unknown_indgaar_i_daekningsgraden_i_decision_adherence_summary(monkeypatch, tmp_path):
    """Beviser at unknown indgår i både per-beslutning og aggregeret dækningsgrad (side-5fa5cc1ad0)."""
    from core.services import agent_self_evaluation as ase

    _database(monkeypatch, tmp_path)
    monkeypatch.setattr(
        "core.services.decision_action_gate.opportunity_summary",
        lambda days=7: {},
    )

    # 1) Præcis på tærsklen _MIN_COVERAGE = 0.5 (3 kept / (3 + 3 unknown)) -> målt
    d_scored = db_decisions.create_decision(directive="On threshold")["decision_id"]
    for verdict in ["kept"] * 3 + ["unknown"] * 3:
        db_decisions.append_review(decision_id=d_scored, verdict=verdict, note="Obs")

    # 2) Lige under tærsklen (3 broken / (3 + 4 unknown) = 0.4286 < 0.5) -> udeladt pga. unknown-udvanding
    d_diluted = db_decisions.create_decision(directive="Diluted by unknown")["decision_id"]
    for verdict in ["broken"] * 3 + ["unknown"] * 4:
        db_decisions.append_review(decision_id=d_diluted, verdict=verdict, note="Obs")

    # 3) Under _MIN_VERDICTS (2 kept + 1 unknown) -> for få tællende domme, unknown tæller stadig i review_coverage
    d_insufficient = db_decisions.create_decision(directive="Too few verdicts")["decision_id"]
    for verdict in ["kept"] * 2 + ["unknown"]:
        db_decisions.append_review(decision_id=d_insufficient, verdict=verdict, note="Obs")

    # 4) Kun irrelevant reviews -> aldrig reelt målt, og irrelevant må IKKE tælle som unknown
    d_never = db_decisions.create_decision(directive="Only irrelevant")["decision_id"]
    for _ in range(5):
        db_decisions.append_review(decision_id=d_never, verdict="irrelevant", note="Obs")

    cov = db_decisions.decision_adherence_coverage(
        [d_scored, d_diluted, d_insufficient, d_never]
    )
    assert cov["total"] == 4
    assert cov["scored"] == 1
    assert cov["excluded_unknown"] == 1
    assert cov["insufficient_verdicts"] == 1
    assert cov["never_reviewed"] == 1
    assert cov["counted_reviews"] == 8
    assert cov["unknown_reviews"] == 8
    assert cov["window_reviews"] == 16
    assert cov["review_coverage"] == 0.5
    assert cov["decision_coverage"] == 0.25
    assert cov["min_coverage"] == 0.5

    summary = ase.decision_adherence_summary()
    assert summary["score"] == 100.0
    assert summary["total"] == 4
    assert summary["reviewed"] == 1
    assert summary["unreviewed"] == 3
    assert summary["excluded_unknown"] == 1
    assert summary["insufficient_verdicts"] == 1
    assert summary["never_reviewed"] == 1
    assert summary["coverage"]["unknown_reviews"] == 8
    assert summary["coverage"]["review_coverage"] == 0.5
    assert summary["coverage"]["decision_coverage"] == 0.25
    assert (
        summary["coverage_summary"]
        == "score 100.0% — målt på 1 af 4, 1 udeladt pga. unknown-udvanding, "
        "1 med for få tællende domme, 1 aldrig reviewet"
    )

    # Én ekstra unknown skubber d_scored fra 3/6=0.50 til 3/7=0.4286 < 0.50 -> ingen score tilbage
    db_decisions.append_review(decision_id=d_scored, verdict="unknown", note="Obs")
    summary_after = ase.decision_adherence_summary()
    assert summary_after["score"] is None
    assert summary_after["reviewed"] == 0
    assert summary_after["excluded_unknown"] == 2
    assert summary_after["coverage"]["unknown_reviews"] == 9
    assert summary_after["coverage"]["review_coverage"] == round(8 / 17, 4)
    assert summary_after["coverage"]["decision_coverage"] == 0.0
    assert "2 udeladt pga. unknown-udvanding" in summary_after["coverage_summary"]
    assert "unknown dilution" in summary_after["note"]


def test_coverage_batches_preserve_revisions_order_unknowns_and_duplicates(tmp_path, monkeypatch):
    _database(monkeypatch, tmp_path)
    ids = ["a", "missing", "b", "c", "a", "d"] * 90
    with db_decisions.connect() as conn:
        db_decisions._ensure_tables(conn)
        for did in "abcd":
            conn.execute(
                "INSERT INTO behavioral_decisions(decision_id,directive,created_at,updated_at,"
                "directive_revised_at) VALUES (?, 'test', '0', '0', ?)",
                (did, "2" if did == "b" else None),
            )
        def add(did, when, verdict, revision=None, note=None):
            conn.execute(
                "INSERT INTO behavioral_decision_reviews VALUES (hex(randomblob(16)),?,?,?,?,NULL,?)",
                (did, when, verdict, note, revision),
            )
        for _ in range(25):
            add("a", "3", "unknown")
            add("b", "1", "unknown", "2")
            add("b", "3", "unknown", "1")
            add("b", "3", "kept", "2", "Auto-detected breach: old")
        for _ in range(19):
            add("a", "3", " KePT ")
            add("c", "3", "unknown")
        for v in ("broken", "partial", "kept"):
            add("b", "2", v, "2")
            add("c", "3", v)
        add("d", "3", "partial")
        for _ in range(22):
            add("a", "4", "irrelevant")
            add("c", "4", "bad")
        single = [db_decisions._window_adherence_stats(conn, did) for did in ids[:6]]
        assert [x["counted"] for x in single] == [19, 0, 3, 3, 19, 1]
    sql = []
    original = db_decisions.connect

    def trace():
        db = original()
        db.set_trace_callback(sql.append)
        return db

    monkeypatch.setattr(db_decisions, "connect", trace)
    assert db_decisions.decision_adherence_coverage(ids) == {
        "total": 540, "scored": 270, "excluded_unknown": 90,
        "insufficient_verdicts": 90, "never_reviewed": 90,
        "counted_reviews": 45 * 90, "unknown_reviews": 19 * 90,
        "window_reviews": 64 * 90, "review_coverage": round(45 / 64, 4),
        "decision_coverage": .5, "min_coverage": db_decisions._MIN_COVERAGE,
        "min_verdicts": db_decisions._MIN_VERDICTS,
    }
    reads = [q for q in sql if "FROM behavioral_decision_reviews" in q]
    assert 1 <= len(reads) <= 3
