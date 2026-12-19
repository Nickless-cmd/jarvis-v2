"""Kompositionen: fladen monteres dér hvor forfatteren satte dens markør.

Bjørn 9/12-2026 ophævede bund-reglen fra 27/10: «Der er forskel på, hvornår
en præsentation bliver genereret, og hvor du vælger at placere den i
slutsvaret.» Placeringen er forfatterens valg, ikke værktøjskaldets indeks.

Testene her måler den kontrakt på blok-arrayet — den ene flade alle tre
klienter læser — og ikke på en renderer, så de gælder Desk, PWA og mobil
samtidig.
"""
from __future__ import annotations

import pytest

import core.services.visible_runs  # noqa: F401 — produktionsrækkefølgen; undgår cirkulær import
from core.services.visible_runs_outcomes import _monter_paa_plads


def _flade(aid: str, tool_use_id: str = "") -> dict:
    return {
        "type": "file",
        "attachment_id": aid,
        "mime_type": "text/html",
        "kilde": "generated",
        "tool_use_id": tool_use_id,
    }


def _typer(blokke: list[dict]) -> list[str]:
    return [
        f"file:{b.get('attachment_id')}" if b.get("type") == "file" else str(b.get("type"))
        for b in blokke
    ]


def test_tre_flader_paa_tre_pladser() -> None:
    """Præcis strukturen Bjørn bad om: tekst, flade, tekst, flade, tekst, flade."""
    blokke = [{
        "type": "text",
        "text": "Indledning.\n⟦flade:a1⟧\nForklaring.\n⟦flade:a2⟧\nKonklusion.\n⟦flade:a3⟧",
    }]
    ud, rest = _monter_paa_plads(blokke, [_flade("a1"), _flade("a2"), _flade("a3")])

    assert _typer(ud) == ["text", "file:a1", "text", "file:a2", "text", "file:a3"]
    assert rest == [], "alle tre blev monteret; ingen må blive tilbage til en anker-regel"


def test_teksten_deler_sig_om_markoeren() -> None:
    """Teksten før og efter markøren er stadig svar — den må ikke forsvinde."""
    ud, _ = _monter_paa_plads(
        [{"type": "text", "text": "Før ⟦flade:a1⟧ efter"}], [_flade("a1")],
    )
    tekster = [b["text"].strip() for b in ud if b.get("type") == "text"]
    assert tekster == ["Før", "efter"]


def test_gentaget_markoer_monterer_kun_en_flade() -> None:
    ud, rest = _monter_paa_plads(
        [{"type": "text", "text": "A ⟦flade:a1⟧ B ⟦flade:a1⟧ C"}], [_flade("a1")],
    )
    assert _typer(ud).count("file:a1") == 1
    assert rest == []
    assert "".join(b["text"] for b in ud if b.get("type") == "text").replace(" ", "") == "ABC"


def test_ukendt_id_bliver_staaende() -> None:
    """En flade der stille forsvinder er værre end en synlig fejl."""
    blokke = [{"type": "text", "text": "A ⟦flade:findes_ikke⟧ B"}]
    ud, rest = _monter_paa_plads(blokke, [_flade("a1")])

    assert len(ud) == 1
    assert "⟦flade:findes_ikke⟧" in ud[0]["text"]
    assert len(rest) == 1, "den ikke-monterede fil skal stadig kunne ankres bagefter"


def test_uden_markoer_roeres_intet() -> None:
    """En tur uden markører skal give præcis samme array tilbage."""
    blokke = [{"type": "text", "text": "Bare prosa."}]
    ud, rest = _monter_paa_plads(blokke, [_flade("a1")])
    assert ud == blokke
    assert len(rest) == 1


def test_blokkens_metadata_bevares_ved_deling() -> None:
    """En tekstbloks fase og runde skal følge med begge halvdele.

    Mistes `phase`, læses den sidste halvdel som arbejde i stedet for svar.
    """
    blokke = [{
        "type": "text", "text": "A ⟦flade:a1⟧ B",
        "phase": "final_answer", "roundKey": "r1",
    }]
    ud, _ = _monter_paa_plads(blokke, [_flade("a1")])
    tekster = [b for b in ud if b.get("type") == "text"]
    assert [b["phase"] for b in tekster] == ["final_answer", "final_answer"]
    assert [b["roundKey"] for b in tekster] == ["r1", "r1"]


@pytest.mark.parametrize("aid", ["att-1", "att_2", "att.3:4"])
def test_markoerens_id_format(aid: str) -> None:
    """Markøren skal kunne bære de id-former vedhæftningerne faktisk har."""
    ud, rest = _monter_paa_plads(
        [{"type": "text", "text": f"X ⟦flade:{aid}⟧ Y"}], [_flade(aid)],
    )
    assert rest == []
    assert any(b.get("attachment_id") == aid for b in ud)
