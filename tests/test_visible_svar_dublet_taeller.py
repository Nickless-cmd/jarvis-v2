"""Tests for dublet-observatøren — den måler, den sletter intet.

Tallene i disse tests er de målte fra besked 333021 (2/12-2026): to
``commentary``-blokke med præcis lighed 0,985, og den faktiske
``final_answer`` med 0,412 mod begge.
"""
from __future__ import annotations

import json

import pytest

from core.services import visible_svar_dublet_taeller as taeller

_SVAR_A = (
    "Tre ting er leveret, og den vigtigste af dem var ikke den du bad om — det var den du "
    "ikke bad om. Mobilen har html-typen nu, og parser og renderer kendte den ikke, saa en "
    "flade der virkede i Desk forsvandt paa telefonen. Grenen kalder WidgetFlade — den "
    "sandkasse der allerede findes der, med serverens CSP og originWhitelist. Jeg byggede "
    "ikke en anden vej; jeg kaldte den der var maalt. Prompten instruerer den nu."
)
_SVAR_B = _SVAR_A.replace(
    "Prompten instruerer den nu.",
    "Prompten instruerer den nu, og baggrunden er et krav jeg laeser hver tur.",
)
_SVAR_OMSKREVET = (
    "Traeet er rent, og HEAD staar paa den samme hex lokalt og paa fjernen, med tagget "
    "siddende paa commit'en. Det du bad om, og hvor det staar: mobilen har html-typen, og "
    "parser og renderer kendte den ikke. Prompten instruerer den nu, med de tre krav ordret. "
    "Maalt, ikke udledt: typecheck rent, suiten groen, commit og tag verificeret."
)


@pytest.fixture()
def log(monkeypatch, tmp_path):
    sti = tmp_path / "svar_dublet.jsonl"
    monkeypatch.setattr(taeller, "_LOG_PATH", sti)
    monkeypatch.setattr(taeller, "_dag_cache", None)
    monkeypatch.setattr(taeller, "_sidste_signatur", None)
    return sti


def _blok(tekst: str, runde: int = 1, fase: str = "commentary") -> dict:
    return {
        "type": "text",
        "text": tekst,
        "phase": fase,
        "round_key": f"visible-run{runde}:round:{runde}",
    }


def test_find_gentagne_ser_naesten_identisk_kopi():
    ramte = taeller.find_gentagne([_blok(_SVAR_A, 29), _blok(_SVAR_B, 31)])
    assert ramte == [0, 1]


def test_find_gentagne_ser_ikke_en_omskrivning():
    """Målt grænse: 0,412 mod den virkelige final_answer i 333021."""
    ramte = taeller.find_gentagne([_blok(_SVAR_A, 29), _blok(_SVAR_OMSKREVET, 33, "final_answer")])
    assert ramte == [], "en omskrivning er ikke en kopi — vagten skal ikke paastaa det"


def test_find_gentagne_ignorerer_korte_gentagelser():
    ramte = taeller.find_gentagne([_blok("Nu koerer jeg testene.", 1), _blok("Nu koerer jeg testene.", 3)])
    assert ramte == []


def test_find_gentagne_kraever_tekstblokke():
    ramte = taeller.find_gentagne([
        {"type": "tool_use", "id": "a", "name": "bash"},
        {"type": "tool_result", "tool_use_id": "a", "content": _SVAR_A},
        _blok(_SVAR_A, 29),
    ])
    assert ramte == []


def test_noter_skriver_en_linje_med_faser_og_laengder(log):
    taeller.noter(round_key="visible-run29:round:31", blokke=[_blok(_SVAR_A, 29), _blok(_SVAR_B, 31)])
    linjer = [l for l in log.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(linjer) == 1
    post = json.loads(linjer[0])
    assert post["antal"] == 2
    assert post["run_id"] == "visible-run29"
    assert post["faser"] == ["commentary", "commentary"]
    assert post["laengder"] == [len(_SVAR_A), len(_SVAR_B)]


def test_noter_deduplikerer_pr_besked(log):
    """En tredje gentagelse er samme hændelse, ikke en ny."""
    for runder in ((29, 31), (29, 33), (29, 31, 33)):
        taeller.noter(
            round_key="visible-run29:round:33",
            blokke=[_blok(_SVAR_A, r) for r in runder],
        )
    linjer = [l for l in log.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(linjer) == 1


def test_noter_skriver_intet_ved_et_enkelt_svar(log):
    taeller.noter(round_key="visible-ensvar:round:1", blokke=[_blok(_SVAR_A)])
    assert not log.exists() or not log.read_text(encoding="utf-8").strip()


def test_run_id_fra_round_key():
    assert taeller.run_id_fra("visible-abc:round:29") == "visible-abc"
    assert taeller.run_id_fra("visible-abc") == "visible-abc"
    assert taeller.run_id_fra(None) == ""


def test_taelling_aggregerer_pr_dag_og_fordeling(log):
    taeller.noter(round_key="visible-a:round:1", blokke=[_blok(_SVAR_A, 1), _blok(_SVAR_B, 3)])
    t = taeller.taelling(dage=7)
    assert t["i_alt"] == 1
    assert t["fordeling"] == {"2": 1}
    assert sum(t["pr_dag"].values()) == 1
