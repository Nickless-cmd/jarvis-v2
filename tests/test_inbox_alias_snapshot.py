"""Snapshot/diff er read-only og viser præcis hvilke rækker/felter der er ændret, nye eller forsvundet."""
from __future__ import annotations

import importlib.util
import sqlite3
from pathlib import Path

import pytest

_S = importlib.util.spec_from_file_location("snap", Path(__file__).resolve().parents[1] / "scripts" / "inbox_alias_snapshot.py")
sn = importlib.util.module_from_spec(_S)
_S.loader.exec_module(sn)


@pytest.fixture
def db(tmp_path):
    p = tmp_path / "s.db"
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE inbox_items (" + ",".join(f"{f} TEXT" for f in sn.FELTER) + ")")
    for i in (1, 2):
        c.execute("INSERT INTO inbox_items VALUES (" + ",".join("?" for _ in sn.FELTER) + ")",
                  [str(i), "legacy", "nexus", f"k{i}", "aaben", "", "", "0", "0", "", "", "", "", "tekst"])
    c.commit()
    c.close()
    return p


def test_diff_viser_aendret_ny_og_forsvundet_og_intet_ellers(db):
    foer = sn.laes(str(db))
    c = sqlite3.connect(db)
    c.execute("UPDATE inbox_items SET status='done', afgjort_grund='kvitteret' WHERE id='1'")
    c.execute("DELETE FROM inbox_items WHERE id='2'")
    c.execute("INSERT INTO inbox_items VALUES (" + ",".join("?" for _ in sn.FELTER) + ")",
              ["3", "k", "nexus", "k3", "aaben", "", "", "0", "0", "", "", "", "", "ny"])
    c.commit()
    c.close()
    d = sn.diff(foer, sn.laes(str(db)))
    assert d == {"nye_raekker": ["3"], "forsvundne_raekker": ["2"],
                 "aendrede": {"1": {"status": ["aaben", "done"], "afgjort_grund": ["", "kvitteret"]}}}
    assert sn.diff(sn.laes(str(db)), sn.laes(str(db))) == {"nye_raekker": [], "forsvundne_raekker": [], "aendrede": {}}


def test_snapshot_er_read_only(db):
    foer = db.read_bytes()
    sn.laes(str(db))
    assert db.read_bytes() == foer
    c = sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True)
    with pytest.raises(sqlite3.OperationalError):
        c.execute("DELETE FROM inbox_items")
