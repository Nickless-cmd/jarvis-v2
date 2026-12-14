"""Gate-verdict-ledgeren: UPSERT-tælleren og revisionssporet pr. dom.

Revisionssporet (``fabricated_claim_audit``) findes fordi en dom uden sit
match ikke kan efterprøves bagefter — derfor kræver ``record_claim_audit``
både mønster og match, og kaster frem for at gemme en tom række.
"""
from __future__ import annotations

import json
import sqlite3

import pytest

from core.runtime import db_gate_verdicts as g


@pytest.fixture
def db(tmp_path, monkeypatch):
    sti = str(tmp_path / "verdicts.db")

    def _connect():
        # row_factory skal med: read_counts() bygger dicts af rækkerne, og
        # uden den falder summary() tilbage på tom via sin selv-sikre gren.
        conn = sqlite3.connect(sti)
        conn.row_factory = sqlite3.Row
        return conn

    monkeypatch.setattr(g, "connect", _connect)
    return sti


def _rows(sti: str, sql: str) -> list[tuple]:
    with sqlite3.connect(sti) as conn:
        return conn.execute(sql).fetchall()


# ── tælleren ────────────────────────────────────────────────────────────
def test_apply_deltas_upserter_og_akumulerer(db):
    assert g.apply_deltas([]) == 0
    g.apply_deltas([
        {"nerve": "n1", "cluster": "c", "decision": "green", "count": 2},
        {"nerve": "n1", "cluster": "c", "decision": "green", "count": 3},
        {"nerve": "n1", "cluster": "c", "decision": "red", "count": 1},
    ])
    rows = _rows(db, "SELECT nerve, decision, count FROM gate_verdict_counts "
                     "ORDER BY decision")
    assert rows == [("n1", "green", 5), ("n1", "red", 1)]


def test_last_reason_klippes_til_240_tegn(db):
    g.apply_deltas([{"nerve": "n", "decision": "yellow", "count": 1,
                     "last_reason": "x" * 400}])
    (reason,) = _rows(db, "SELECT last_reason FROM gate_verdict_counts")[0]
    assert len(reason) == 240


def test_summary_regner_ikke_groenne_i_procent(db):
    g.apply_deltas([
        {"nerve": "n", "cluster": "c", "decision": "green", "count": 3},
        {"nerve": "n", "cluster": "c", "decision": "red", "count": 1},
    ])
    out = g.summary()
    assert out["n"]["total"] == 4
    assert out["n"]["green"] == 3
    assert out["n"]["non_green_pct"] == 25.0


# ── revisionssporet ─────────────────────────────────────────────────────
def test_en_post_pr_dom_bevarer_moenster_match_og_vaerktoejer(db):
    g.record_claim_audit(run_id="r1", session_id="s1", pattern_name="committed",
                         matched_text="har committet", tools_in_run=["b", "a"])
    (row,) = _rows(db, "SELECT run_id, session_id, pattern_name, matched_text, "
                       "tools_in_run FROM fabricated_claim_audit")
    assert row[:4] == ("r1", "s1", "committed", "har committet")
    assert json.loads(row[4]) == ["a", "b"]


def test_match_klippes_til_150_tegn(db):
    g.record_claim_audit(run_id="", session_id="", pattern_name="p",
                         matched_text="y" * 300, tools_in_run=[])
    (text,) = _rows(db, "SELECT matched_text FROM fabricated_claim_audit")[0]
    assert len(text) == 150


@pytest.mark.parametrize("pattern,match", [("", "noget"), ("p", "   "), ("", "")])
def test_dom_uden_moenster_eller_match_kan_ikke_gemmes(db, pattern, match):
    with pytest.raises(ValueError):
        g.record_claim_audit(run_id="r", session_id="s", pattern_name=pattern,
                             matched_text=match, tools_in_run=[])
    assert _rows(db, "SELECT COUNT(*) FROM sqlite_master "
                     "WHERE name = 'fabricated_claim_audit'")[0][0] == 0
