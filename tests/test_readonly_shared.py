"""Delt skrivebeskyttet forbindelse (API-profil 22/12-2026): friske laesninger uden 4 ms pr. aabning."""
from __future__ import annotations

import os
import sqlite3
import threading

import pytest

from core.runtime.readonly_shared import shared_readonly


@pytest.fixture
def basefil(tmp_path):
    p = tmp_path / "t.db"
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE t (k TEXT)")
    c.commit()
    yield p, c
    c.close()


def test_delt_forbindelse_genbruges_og_ser_nye_commits(basefil):
    p, writer = basefil
    a = shared_readonly(p)
    assert a.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 0
    writer.execute("INSERT INTO t VALUES ('x')")
    writer.commit()
    b = shared_readonly(p)
    assert b._conn is a._conn                                # samme forbindelse
    assert b.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 1   # men en FRISK laesning


def test_close_lukker_ikke_forbindelsen_men_afslutter_en_aaben_transaktion(basefil):
    p, writer = basefil
    h = shared_readonly(p)
    h.execute("BEGIN")
    h.execute("SELECT COUNT(*) FROM t").fetchone()
    assert h._conn.in_transaction
    h.close()
    assert not h._conn.in_transaction
    writer.execute("INSERT INTO t VALUES ('y')")
    writer.commit()
    assert shared_readonly(p).execute("SELECT COUNT(*) FROM t").fetchone()[0] == 1  # intet gammelt snapshot


def test_genaabnes_naar_filen_er_skiftet_ud(basefil, tmp_path):
    p, writer = basefil
    first = shared_readonly(p)._conn
    writer.close()
    os.replace(p, tmp_path / "gammel.db")
    new = sqlite3.connect(p)
    new.execute("CREATE TABLE t (k TEXT)")
    new.execute("INSERT INTO t VALUES ('ny')")
    new.commit()
    new.close()
    h = shared_readonly(p)
    assert h._conn is not first
    assert h.execute("SELECT k FROM t").fetchone()[0] == "ny"


def test_hver_traad_faar_sin_egen_forbindelse(basefil):
    p, _ = basefil
    mine = shared_readonly(p)._conn
    fundet = []
    t = threading.Thread(target=lambda: fundet.append(shared_readonly(p)._conn))
    t.start(); t.join()
    assert fundet[0] is not mine
