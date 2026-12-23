"""Baseline-måleren er skrivebeskyttet og tæller præcis de historiske sweeps pr. kildetype."""
from __future__ import annotations

import importlib.util
import sqlite3
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location("inbox_sweep_baseline", Path(__file__).resolve().parents[1] / "scripts" / "inbox_sweep_baseline.py")
bm = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(bm)


@pytest.fixture
def db(tmp_path):
    p = tmp_path / "b.db"
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE inbox_items (id INTEGER PRIMARY KEY, kildetype TEXT, status TEXT, afgjort_grund TEXT, "
              "leveret_til_run_id TEXT, output_sti TEXT)")
    rows = [("nexus", "drop", "informerende post — vist og udsat efter 6 timer", "", ""),
            ("nexus", "drop", "informerende post — vist og udsat efter 6 timer", "run-1", "/x"),
            ("run_closure", "drop", "informerende post — vist og udsat efter 6 timer", "", ""),
            ("nexus", "drop", "kvitteret", "", ""),                       # ikke en sweep
            ("nexus", "aaben", "", "", "")]                               # ikke en sweep
    c.executemany("INSERT INTO inbox_items (kildetype,status,afgjort_grund,leveret_til_run_id,output_sti) VALUES (?,?,?,?,?)", rows)
    c.commit()
    c.close()
    return p


def test_baseline_taeller_kun_sweeps_og_markerer_beskyttede_typer(db):
    assert bm.maal(db) == {
        "i_alt": 3, "i_nu_beskyttede_typer": 2, "i_stadig_fejede_typer": 1,
        "pr_kildetype": [
            {"kildetype": "nexus", "antal": 2, "nu_beskyttet": True, "aldrig_leveret_til_run": 1, "uden_output": 1},
            {"kildetype": "run_closure", "antal": 1, "nu_beskyttet": False, "aldrig_leveret_til_run": 1, "uden_output": 1}]}


def test_baseline_aendrer_intet(db):
    foer = db.read_bytes()
    bm.maal(db)
    assert db.read_bytes() == foer
    c = sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True)
    with pytest.raises(sqlite3.OperationalError):
        c.execute("DELETE FROM inbox_items")
    c.close()
