"""Adoption/ekspressivitet (B-skiven) — måler mod en rigtig fil i tmp_path."""
from __future__ import annotations

import json

import pytest

from core.services import flade_adoption as fa

BLOK = ('```jarvis-ui\n{"type":"box","title":"t","children":'
        '[{"type":"stats","items":[{"label":"a","value":"1"}]}]}\n```')


def test_uden_log_er_maaling_ikke_dokumenteret(tmp_path, monkeypatch):
    monkeypatch.setattr(fa, "_LOG_PATH", tmp_path / "missing.jsonl")
    assert fa.maal()["status"] == "unavailable"


@pytest.fixture()
def log(tmp_path, monkeypatch):
    sti = tmp_path / "flade_adoption_log.jsonl"
    monkeypatch.setattr(fa, "_LOG_PATH", sti)
    monkeypatch.setattr(fa, "_dag_cache", None)
    return sti


def test_udtraek_rekursivt_typer_og_felter():
    u = fa.udtraek_flader("tekst\n" + BLOK)
    assert set(u) == {"box", "stats"}
    assert set(u["box"]) == {"title", "children"}
    assert set(u["stats"]) == {"items"}


def test_uparsebar_blok_markeres():
    assert "_uparsebar" in fa.udtraek_flader("```jarvis-ui\n{brudt\n```")


def test_maal_svar_valg_widget(log):
    fa.noter_svar("ren prosa")
    fa.noter_svar(BLOK)
    fa.noter_svar(BLOK)
    fa.noter_valg(opgave="sammenlign", valg="comparison", bygget=True, flade="comparison")
    fa.noter_valg(opgave="sammenlign", valg="comparison", bygget=False, flade="comparison")
    fa.noter_valg(opgave="smalltalk", valg="prosa", bygget=False, flade=None)
    fa.noter_widget(titel="w")
    assert len(log.read_text().splitlines()) == 7
    m = fa.maal(kendte_typer=frozenset({"box", "stats", "timeline"}))
    assert (m["svar"], m["med_flade"], m["daekning_pct"]) == (3, 2, 66.7)
    assert (m["valg_kvalificerende"], m["valg_bygget"], m["adoption_pct"]) == (2, 1, 50.0)
    assert m["widgets"] == 1
    assert m["typer"] == {"box": 2, "stats": 2}
    assert m["felter"]["stats"] == {"items": 2}
    assert m["aldrig_brugt"] == ["timeline"]


def test_dagligt_loft(log, monkeypatch):
    monkeypatch.setattr(fa, "_MAKS_PR_DAG", 3)
    for _ in range(10):
        fa.noter_svar("x")
    assert len(log.read_text().splitlines()) == 3
    assert fa.maal()["status"] == "partial"


def test_rotation_naar_sidste_linje_er_fra_i_gaar(log, monkeypatch):
    log.write_text(json.dumps({"tid": "2020-01-01T00:00:00+00:00", "haendelse": "svar"}) + "\n")
    monkeypatch.setattr(fa, "_MAKS_FIL_BYTES", 10)
    fa.noter_svar("x")
    assert log.with_suffix(".jsonl.1").exists()
    assert len(log.read_text().splitlines()) == 1


def test_korrupt_linje_doeder_ikke(log):
    log.write_text("ikke json\n")
    fa.noter_svar(BLOK)
    assert fa.maal()["med_flade"] == 1


def test_noter_svar_gemmer_ikke_ukontrolleret_run_id(log, monkeypatch):
    """Run-id når fil. NB: selve persist-sømmen er ikke kørt i testen."""
    from types import SimpleNamespace
    from core.services import visible_runs_outcomes as o
    run = SimpleNamespace(session_id="", run_id="r1")
    # uden session returnerer persist tidligt — kald derfor tælleren som sømmen gør
    fa.noter_svar(BLOK, run_id=run.run_id)
    assert "run_id" not in json.loads(log.read_text().splitlines()[0])
    assert hasattr(o, "_persist_session_assistant_message")


def test_live_negative_kontroller_taelles_og_adoption_er_adskilt(log):
    """Række 82: negative valg (ingen flade) tælles live; bygget trods negativt valg er «unødvendigt visuelt»."""
    fa.noter_valg(opgave="smalltalk", valg="prosa", bygget=False, flade=None)
    fa.noter_valg(opgave="smalltalk", valg="prosa", bygget=False, flade=None)
    fa.noter_valg(opgave="smalltalk", valg="prosa", bygget=True, flade=None)  # afvigelse
    fa.noter_valg(opgave="sammenlign", valg="comparison", bygget=True, flade="comparison")
    m = fa.maal()
    assert (m["valg_negative"], m["valg_negative_med_flade"]) == (3, 1)
    assert m["unoedvendige_visuelle_pct"] == 33.3
    # negative valg forurener ikke adoption
    assert (m["valg_kvalificerende"], m["valg_bygget"], m["adoption_pct"]) == (1, 1, 100.0)


def test_ingen_negative_valg_giver_nul_ikke_division(log):
    fa.noter_valg(opgave="x", valg="comparison", bygget=True, flade="comparison")
    m = fa.maal()
    assert (m["valg_negative"], m["unoedvendige_visuelle_pct"]) == (0, 0.0)


def test_noter_svar_skriver_gyldigt_run_id_og_maal_taeller_uaendret(log):
    vis_id = "visible-0123456789abcdef0123456789abcdef"
    auto_id = "autonomous-fedcba9876543210fedcba9876543210"
    fa.noter_svar(BLOK, run_id=vis_id)
    fa.noter_svar("ren prosa", run_id=auto_id)
    poster = [json.loads(l) for l in log.read_text().splitlines()]
    assert len(poster) == 2
    assert poster[0]["run_id"] == vis_id
    assert poster[1]["run_id"] == auto_id
    m = fa.maal()
    assert (m["svar"], m["med_flade"], m["daekning_pct"]) == (2, 1, 50.0)
    assert vis_id not in json.dumps(m)
    assert auto_id not in json.dumps(m)


def test_noter_svar_uden_run_id_udelader_feltet(log):
    fa.noter_svar(BLOK)
    fa.noter_svar("ren prosa", run_id="")
    poster = [json.loads(l) for l in log.read_text().splitlines()]
    assert len(poster) == 2
    assert "run_id" not in poster[0]
    assert "run_id" not in poster[1]
