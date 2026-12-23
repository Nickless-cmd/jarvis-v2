"""verified_delivery-markøren: kun 1 når alle fire betingelser er målt og bestået."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from core.services import central_budget_awareness_surface as surface_mod
from core.services import verified_delivery as vd

TASK2 = "Svar:\n1) Hvad er A?\n2) Hvad er B?"
GOOD2 = "1) A er alfa.\n2) B er beta.\nDÆKNING: 1,2"


@pytest.fixture()
def conn():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE execution_budget_calls (run_id TEXT, round_key TEXT, call_id TEXT, "
              "effect_class TEXT, outcome_state TEXT, reconciled INTEGER, tool_name TEXT)")
    c.execute("CREATE TABLE execution_budget_runs (run_id TEXT PRIMARY KEY, dispatched INTEGER, "
              "haard_loft INTEGER)")
    yield c
    c.close()


def _call(conn, state, eff="write", rec=0, n=[0]):
    n[0] += 1
    conn.execute("INSERT OR IGNORE INTO execution_budget_runs VALUES ('r', 1, 10)")
    conn.execute("INSERT INTO execution_budget_calls VALUES ('r', 'k', ?, ?, ?, ?, 't')",
              (f"c{n[0]}", eff, state, rec))


def test_alle_fire_bestaaet_giver_1(conn):
    _call(conn, "ok")
    v, basis = vd.evaluate(conn, "r", task=TASK2, final_text=GOOD2, status="completed")
    assert v == 1
    assert {basis[n]["outcome"] for n in vd.CONDITIONS} == {"passed"}


def test_ubesvarede_spoergsmaal_giver_0(conn):
    v, basis = vd.evaluate(conn, "r", task=TASK2, final_text="1) A er alfa.", status="completed")
    assert v == 0 and basis["completeness"]["outcome"] == "failed"


def test_hult_loefte_giver_0(conn):
    v, basis = vd.evaluate(conn, "r", task="Find fejlen", final_text="Lad mig se de resterende properties.",
                           status="completed")
    assert v == 0 and basis["completeness"]["outcome"] == "failed"


def test_umaalt_opgavetekst_giver_0(conn):
    v, basis = vd.evaluate(conn, "r", task="", final_text="Færdig, rettet.", status="completed")
    assert v == 0 and basis["completeness"]["outcome"] == "unmeasured"


def test_uafklaret_mutation_giver_0_men_laesning_goer_ikke(conn):
    _call(conn, "unknown_outcome", eff="read_only")
    v, _ = vd.evaluate(conn, "r", task=TASK2, final_text=GOOD2, status="completed")
    assert v == 1
    _call(conn, "unknown_outcome", eff="write")
    v, basis = vd.evaluate(conn, "r", task=TASK2, final_text=GOOD2, status="completed")
    assert v == 0 and basis["mechanical_evidence"]["outcome"] == "failed"


def test_afstemt_mutation_er_afklaret(conn):
    _call(conn, "unknown_outcome", eff="write", rec=1)
    v, _ = vd.evaluate(conn, "r", task=TASK2, final_text=GOOD2, status="completed")
    assert v == 1


def test_overskredet_haardt_loft_giver_0(conn):
    conn.execute("INSERT INTO execution_budget_runs VALUES ('r', 12, 10)")
    v, basis = vd.evaluate(conn, "r", task=TASK2, final_text=GOOD2, status="completed")
    assert v == 0 and basis["limits_integrity"]["outcome"] == "failed"


def test_blokering_er_umaalt_og_giver_0(conn):
    _call(conn, "rejected_before_execution")
    v, basis = vd.evaluate(conn, "r", task=TASK2, final_text=GOOD2, status="completed")
    assert v == 0 and basis["honest_termination"]["outcome"] == "unmeasured"
    assert basis["honest_termination"]["reason"]


def test_ikke_completed_giver_0(conn):
    v, _ = vd.evaluate(conn, "r", task=TASK2, final_text=GOOD2, status="failed")
    assert v == 0


def test_ledger_mangler_er_umaalt_ikke_bestaaet():
    c = sqlite3.connect(":memory:")
    v, basis = vd.evaluate(c, "r", task=TASK2, final_text=GOOD2, status="completed")
    assert v == 0
    assert basis["mechanical_evidence"]["outcome"] == "unmeasured"


def test_basis_er_json_med_alle_fire_og_dokumenterer_hul(conn):
    _, basis = vd.evaluate(conn, "r", task=TASK2, final_text=GOOD2, status="completed")
    back = json.loads(json.dumps(basis))
    assert set(back) == set(vd.CONDITIONS)
    assert all(back[n]["outcome"] in ("passed", "failed", "unmeasured") and back[n]["reason"]
               for n in vd.CONDITIONS)
    assert back["limits_integrity"]["not_covered"]


def test_stamp_skriver_kolonnerne(tmp_path, monkeypatch):
    db = tmp_path / "s.db"
    c = sqlite3.connect(str(db))
    c.execute("CREATE TABLE visible_runs (run_id TEXT, verified_delivery INTEGER NOT NULL DEFAULT 0, "
              "verification_basis TEXT NOT NULL DEFAULT '')")
    c.execute("INSERT INTO visible_runs (run_id) VALUES ('r')")
    c.execute("CREATE TABLE execution_budget_calls (run_id TEXT, round_key TEXT, call_id TEXT, "
              "effect_class TEXT, outcome_state TEXT, reconciled INTEGER, tool_name TEXT)")
    c.execute("CREATE TABLE execution_budget_runs (run_id TEXT PRIMARY KEY, dispatched INTEGER, "
              "haard_loft INTEGER)")
    c.commit()
    c.close()
    import core.runtime.db as rdb

    from contextlib import contextmanager

    @contextmanager
    def _connect():
        k = sqlite3.connect(str(db))
        try:
            yield k
            k.commit()
        finally:
            k.close()

    monkeypatch.setattr(rdb, "connect", _connect)
    vd.stamp_verified_delivery("r", task=TASK2, final_text=GOOD2, status="completed")
    k = sqlite3.connect(str(db))
    row = k.execute("SELECT verified_delivery, verification_basis FROM visible_runs").fetchone()
    assert row[0] == 1 and "passed" in row[1]


def test_flade_beregner_pris_og_tid_naar_markoer_findes(tmp_path, monkeypatch):
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE costs (cost_usd REAL, created_at TEXT, run_id TEXT)")
    c.execute("CREATE TABLE visible_runs (run_id TEXT, status TEXT, started_at TEXT, "
              "finished_at TEXT, verified_delivery INTEGER, verification_basis TEXT)")
    now = datetime.now(timezone.utc)
    t = lambda s: (now - timedelta(seconds=s)).isoformat()  # noqa: E731
    c.execute("INSERT INTO costs VALUES (1.0, ?, 'a')", (t(10),))
    c.execute("INSERT INTO costs VALUES (3.0, ?, 'b')", (t(10),))
    c.execute("INSERT INTO visible_runs VALUES ('a','completed',?,?,1,'{}')", (t(70), t(10)))
    c.execute("INSERT INTO visible_runs VALUES ('b','completed',?,?,0,'{}')", (t(40), t(10)))
    out = surface_mod._cost_per_verified_delivery(c, 24)
    assert out["measurable"] is True
    assert out["verified_runs"] == 1
    assert out["cost_usd_per_verified"] == 4.0
    assert out["median_duration_ms_per_verified"] == 60000.0
