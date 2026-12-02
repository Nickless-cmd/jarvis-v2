"""Flade-loggen skal tælle uden at læse hele filen — og uden at miste dagens linjer.

Målt 2/12-2026: filen var 10,7 MB / 7334 linjer, og den gamle `_antal_i_dag()`
læste HELE filen for hver request inde i en async-handler — altså ved hver
renderbeslutning. Værnet her er ikke at funktionerne findes, men at de fire
egenskaber der gør rettelsen værd at have holder:

1. **Tællingen ser kun dagens linjer.** Filen er kronologisk, så bagfra-læsning
   må stoppe ved første linje fra en tidligere dag — ellers tælles i går med.
2. **Tællingen læses én gang pr. dag, ikke pr. request.** Det er hele pointen;
   læses filen stadig pr. request, er der intet vundet.
3. **Loftet stopper stadig skrivningen** ved `_MAKS_PR_DAG`.
4. **Rotation rammer ikke dagens fil.** En fil der stadig skrives i må ikke
   flyttes, ellers deles dagens linjer mellem to filer.
"""
from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta

import pytest

from apps.api.jarvis_api.routes import flade_log as fl


def _linje(tid: str, udfald: str = "native") -> str:
    return json.dumps({"tid": tid, "udfald": udfald, "run_id": "r"}) + "\n"


def _i_dag() -> str:
    return datetime.now(UTC).date().isoformat()


def _i_gaar() -> str:
    return (datetime.now(UTC).date() - timedelta(days=1)).isoformat()


@pytest.fixture(autouse=True)
def logfil(monkeypatch, tmp_path):
    sti = tmp_path / "flade_log.jsonl"
    monkeypatch.setattr(fl, "_LOG_PATH", sti)
    monkeypatch.setattr(fl, "_dag_cache", None)
    return sti


def test_taeller_kun_dagens_linjer(logfil):
    logfil.write_text(
        _linje(f"{_i_gaar()}T23:59:00+00:00") * 5
        + _linje(f"{_i_dag()}T00:01:00+00:00") * 3,
        encoding="utf-8",
    )
    assert fl._tael_i_dag_fra_halen(_i_dag(), 2000) == 3


def test_taeller_stopper_ved_loftet(logfil):
    logfil.write_text(_linje(f"{_i_dag()}T00:01:00+00:00") * 50, encoding="utf-8")
    assert fl._tael_i_dag_fra_halen(_i_dag(), 10) == 10


def test_taellingen_laeses_en_gang_pr_dag(logfil, monkeypatch):
    kald: list[str] = []

    def _fake(dato: str, loft: int) -> int:
        kald.append(dato)
        return 7

    monkeypatch.setattr(fl, "_tael_i_dag_fra_halen", _fake)
    assert fl._antal_i_dag() == 7
    assert fl._antal_i_dag() == 7
    assert len(kald) == 1, "filen blev læst igen — så er der intet vundet"


def test_skrivning_holder_taellingen_ajour_uden_at_laese(logfil, monkeypatch):
    monkeypatch.setattr(fl, "_tael_i_dag_fra_halen", lambda dato, loft: 5)
    assert fl._antal_i_dag() == 5
    fl._noter_skrivning()
    assert fl._dag_cache is not None
    assert fl._dag_cache[1] == 6


def test_loftet_stopper_skrivningen(logfil, monkeypatch):
    monkeypatch.setattr(fl, "_antal_i_dag", lambda: fl._MAKS_PR_DAG)
    svar = asyncio.run(fl.flade_log(fl.FladeSnapshot(udfald="native")))
    assert svar.status_code == 202
    assert json.loads(svar.body)["skrevet"] is False
    assert not logfil.exists(), "loftet skrev alligevel til filen"


def test_rotation_roerer_ikke_dagens_fil(logfil, monkeypatch):
    logfil.write_text(_linje(f"{_i_dag()}T00:01:00+00:00"), encoding="utf-8")
    monkeypatch.setattr(fl, "_MAKS_FIL_BYTES", 1)
    fl._rotér_hvis_stor()
    assert logfil.exists(), "dagens fil blev flyttet væk"
    assert not logfil.with_suffix(".jsonl.1").exists()


def test_rotation_flytter_gammel_fil(logfil, monkeypatch):
    logfil.write_text(_linje(f"{_i_gaar()}T23:00:00+00:00"), encoding="utf-8")
    monkeypatch.setattr(fl, "_MAKS_FIL_BYTES", 1)
    fl._rotér_hvis_stor()
    assert not logfil.exists()
    assert logfil.with_suffix(".jsonl.1").exists()
