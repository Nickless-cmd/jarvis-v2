"""Manuskriptet i accept-scenariet `degradering` — især tællingen af reparationer.

Selve E2E-forløbet køres af ``run_flade_acceptance.py``; her måles det der ikke
kan ses før rettelsen findes: at et reparationskald faktisk bliver talt.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import flade_degradering as deg  # noqa: E402

from core.services.flade_korrektion import korriger_flader  # noqa: E402
from core.services.jarvis_ui_guard import fejl_i_flader  # noqa: E402
from core.services.visible_followup_events import FollowupDone  # noqa: E402


def _tekst(linjer: list[dict]) -> str:
    return "".join(x["message"]["content"] for x in linjer)


def _frem_til_tabellen(udbyder: deg.FalskUdbyder, markoer: str) -> str:
    bruger = {"role": "user", "content": markoer}
    udbyder.manuskript({"messages": [bruger], "tools": [{}]})
    return _tekst(udbyder.manuskript({"messages": [bruger, {"role": "tool", "content": "41"}]}))


def test_followup_tabellen_er_defekt_og_delt_i_deltaer():
    udbyder = deg.FalskUdbyder("/tmp/tal.txt")
    try:
        defekt = _frem_til_tabellen(udbyder, deg.TILFAELDE[0][1])
        assert fejl_i_flader(defekt)
        assert udbyder.kald[-1]["rolle"] == "followup"
        assert udbyder.kald[-1]["stykker"] > 5
    finally:
        udbyder.luk()


def test_reparationskaldet_taelles_og_kan_lykkes_eller_fejle():
    udbyder = deg.FalskUdbyder("/tmp/tal.txt")

    def stream(*, base_messages, trailing_messages, **_):
        linjer = udbyder.manuskript({"messages": base_messages + trailing_messages})
        yield FollowupDone(text=_tekst(linjer))

    try:
        for noegle, markoer, _titel in deg.TILFAELDE:
            defekt = _frem_til_tabellen(udbyder, markoer)
            rettet = korriger_flader(defekt, fejl_i_flader(defekt), stream_followup=stream,
                                     provider="ollama", model=deg.MODEL, base_messages=[])
            assert udbyder.antal(noegle, "reparation") == 1
            assert bool(fejl_i_flader(rettet)) == (noegle == "fejl")
    finally:
        udbyder.luk()


def test_vurder_beskriver_den_nuvaerende_reparationsadfaerd():
    repareret = {
        "live": {"tekst": "Celle-æble\nDet var oversigten.", "tabeller": 1},
        "reload": {"tekst": "Celle-æble\nDet var oversigten.", "tabeller": 1},
        "raa_undervejs": "",
    }
    repareret_db = deg._svar(deg.TILFAELDE[0][2], med_type=True)
    assert all(ok for ok, _navn, _detalje in deg.vurder("ok", repareret, repareret_db, 0))

    fallback = {
        "live": {"tekst": f"{deg.MARKOER}\nDet var oversigten.", "tabeller": 0},
        "reload": {"tekst": f"{deg.MARKOER}\nDet var oversigten.", "tabeller": 0},
        "raa_undervejs": "",
    }
    assert all(ok for ok, _navn, _detalje in deg.vurder(
        "fejl", fallback, f"{deg.MARKOER}\nDet var oversigten.", 1,
    ))


def test_kun_beta_tabellen_kraever_et_modelkald():
    from core.services.flade_runde_repair import _deterministisk_reparation

    ok, fejl = (deg._tabel(t[2], med_type=False) for t in deg.TILFAELDE)
    assert _deterministisk_reparation(ok, "r")
    assert _deterministisk_reparation(fejl, "r") is None
