"""Revisionsværktøjet skal klassificere ud fra BEVIS og aldrig skrive."""
from __future__ import annotations

import importlib.util
import sqlite3
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "inbox_backlog_audit", Path(__file__).resolve().parents[1] / "scripts" / "inbox_backlog_audit.py")
audit = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(audit)

KOLONNER = ("id TEXT, kildetype TEXT, origin TEXT, status TEXT, task_id TEXT, vist_at TEXT, leveret_til_run_id TEXT, "
            "admitted_run_id TEXT, claim_token TEXT, importance TEXT, kraever_handling INT, bloker INT, created_at TEXT, "
            "admission_state TEXT")


@pytest.fixture
def db(tmp_path):
    p = tmp_path / "t.db"
    c = sqlite3.connect(p)
    c.execute(f"CREATE TABLE inbox_items ({KOLONNER})")
    c.execute("CREATE TABLE agent_wait_contracts (contract_id TEXT, status TEXT)")
    c.execute("CREATE TABLE scheduled_tasks (id TEXT, task_id TEXT, status TEXT)")
    c.commit()
    yield p, c
    c.close()


def _post(c, id, kt="nexus", task="", vist="", leveret="", admitted="", claim="", status="aaben",
          oprettet="2026-12-01T00:00:00+00:00", bundet="unassigned"):
    c.execute("INSERT INTO inbox_items VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (id, kt, "", status, task, vist, leveret, admitted, claim, "normal", 0, 0, oprettet, bundet))
    c.commit()


def _klasser(p):
    return {r["id"]: r for r in audit.revider(sqlite3.connect(f"file:{p}?mode=ro", uri=True))}


def test_hver_klasse_rammes_ud_fra_posten_selv(db):
    p, c = db
    _post(c, "a")                                       # aldrig vist
    _post(c, "b", vist="2026-12-02")                    # vist, ingen afgoerelse
    _post(c, "c", vist="2026-12-02", leveret="run-1")   # leveret til et run, stadig aaben
    _post(c, "d", claim="tok")                          # claimet
    k = _klasser(p)
    assert [k[i]["klasse"] for i in "abcd"] == [
        "ikke_vist", "vist_uden_stillingtagen", "behandlet_uden_afslutning", "behandlet_uden_afslutning"]


def test_kilde_terminal_slaar_alt_andet_og_har_bevis(db):
    p, c = db
    c.execute("INSERT INTO agent_wait_contracts VALUES ('k1','fired'), ('k2','waiting')")
    _post(c, "w1", kt="vaekning", task="agentwake-k1")                   # fyret kontrakt, aaben post, aldrig vist
    _post(c, "w2", kt="vaekning", task="agentwake-k2")                   # kontrakten venter stadig
    _post(c, "w3", kt="vaekning", task="agentwake-findes-ikke")          # kontrakten er vaek
    k = _klasser(p)
    assert k["w1"]["klasse"] == "kilde_terminal_post_aaben" and "fired" in k["w1"]["kilde_bevis"]
    assert k["w2"]["klasse"] == "ikke_vist" and k["w2"]["kilde"] == "levende"
    assert k["w3"]["klasse"] == "kilde_terminal_post_aaben" and k["w3"]["kilde"] == "findes_ikke"


def test_scheduled_uden_kilderaekke_er_foraeldreloes_men_en_levende_er_det_ikke(db):
    p, c = db
    c.execute("INSERT INTO scheduled_tasks VALUES ('s1','t-live','pending')")
    _post(c, "x", kt="scheduled", task="t-orphan")
    _post(c, "y", kt="scheduled", task="t-live")
    k = _klasser(p)
    assert k["x"]["klasse"] == "kilde_terminal_post_aaben" and k["y"]["klasse"] == "ikke_vist"


def test_ukendt_kilde_giver_ukendt_og_ikke_et_gaet(db):
    p, c = db
    _post(c, "n", kt="nexus")
    assert _klasser(p)["n"]["kilde"] == "ukendt"


def test_kun_aabne_poster_og_intet_skrives(db):
    p, c = db
    _post(c, "lukket", status="done")
    _post(c, "aaben")
    for _ in range(2):
        assert set(_klasser(p)) == {"aaben"}
    assert c.execute("SELECT COUNT(*), SUM(status='aaben') FROM inbox_items").fetchone() == (2, 1)
    ro = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    with pytest.raises(sqlite3.OperationalError):
        ro.execute("UPDATE inbox_items SET status='done'")


def test_regnskabet_er_udtoemmende_og_adskiller_observerbar_fra_uobserverbar_ikke_vist(db):
    p, c = db
    _post(c, "gammel", oprettet="2026-12-10T00:00:00+00:00")                       # stempling fandtes
    _post(c, "ny", oprettet="2026-12-22T00:00:00+00:00")                           # stempling var fjernet
    _post(c, "bundet", oprettet="2026-12-22T00:00:00+00:00", bundet="bound", vist="2026-12-22")
    rows = audit.revider(sqlite3.connect(f"file:{p}?mode=ro", uri=True))
    r = audit.regnskab(rows)
    assert r["i_alt"] == 3 and sum(r[k] for k in audit.KLASSER) == 3
    assert (r["ikke_vist_og_observerbar"], r["ikke_vist_og_ikke_observerbar"], r["ubundne"]) == (1, 1, 2)


def test_regnskabet_kaster_hvis_en_post_falder_uden_for_klasserne():
    with pytest.raises(AssertionError):
        audit.regnskab([{"klasse": "ukendt", "bundet": None, "stempling_mulig": True}])
