"""Arbejdsdisciplin — de tre arme må ikke lække ind i den kørende prompt.

Modulet bærer erstatningsteksterne for forsøget 10/12-2026 (batching,
arbejdssynteser, slutbesked, visuel placering). Kontrolarmen A er den tekst
der kører i drift; B og C findes kun i en request-scopet ContextVar som
måleværktøjet sætter. Testene værner tre ting:

1. **A er standard** — ingen fil, ingen lease, ingen global tilstand.
2. **B/C lander faktisk** i de sektioner de skal erstatte, og A gør ikke.
3. **Et manglende anker kaster ikke** — en promptbygning må aldrig dø på en
   tekst der er blevet omformuleret.
"""
from __future__ import annotations

import pytest

from core.services.prompt_sections import arbejdsdisciplin as ad


# --------------------------------------------------------------- armen -----


def test_armen_er_a_uden_for_et_scope() -> None:
    assert ad.arm() == "A"


def test_ukendt_arm_er_en_fejl_ikke_et_a() -> None:
    with pytest.raises(ValueError):
        with ad.arm_scope("D"):
            pass


def test_arm_scope_nulstilles_ogsaa_naar_blokken_kaster() -> None:
    with pytest.raises(RuntimeError):
        with ad.arm_scope("C"):
            assert ad.arm() == "C"
            raise RuntimeError("bevidst")
    assert ad.arm() == "A"


def test_intet_i_runtimen_saetter_en_arm() -> None:
    """Kun måleværktøjet og testene må sætte armen.

    Fejler denne, er forsøget ikke længere isoleret: en service ville kunne
    give Bjørns samtaler en forsøgsarm uden at nogen bad om det.
    """
    from pathlib import Path

    rod = Path(__file__).resolve().parents[1]
    lovlige = {"scripts/maal_arbejdsdisciplin_live.py"}
    hits = []
    for mappe in ("core", "apps", "runtime"):
        for sti in (rod / mappe).rglob("*.py"):
            if sti.name == "arbejdsdisciplin.py":
                continue
            tekst = sti.read_text(encoding="utf-8", errors="ignore")
            if "arm_scope" in tekst:
                hits.append(str(sti.relative_to(rod)))
    assert hits == [], f"arm_scope sat uden for måleværktøjet: {hits}"
    assert lovlige  # dokumenterer den ene tilladte kalder


# ------------------------------------------------------------ workflow -----


def test_workflow_a_er_den_eksisterende_kontrakt() -> None:
    from core.services.prompt_workflow_contract import workflow_narration_contract

    tekst = workflow_narration_contract()
    assert "at most 2–3 rendered lines" in tekst
    assert "🎬 ARBEJDSGANG" not in tekst


def test_workflow_b_og_c_erstatter_kontrakten() -> None:
    from core.services.prompt_workflow_contract import workflow_narration_contract

    with ad.arm_scope("B"):
        b = workflow_narration_contract()
    with ad.arm_scope("C"):
        c = workflow_narration_contract()

    assert b.startswith("🎬 ARBEJDSGANG (hver runde)")
    assert "ARBEJDSSYNTESER" in b and "AFSLUTNING" in b
    assert c.startswith("🎬 WORKFLOW (every round)")
    assert "WORK SYNTHESES" in c and "FINISH" in c
    # Svarsproget er dansk i begge arme — kun instruktionen skifter sprog.
    assert "Syntheses and answers stay in natural Danish" in c


def test_workflow_armene_er_ikke_identiske() -> None:
    """En A/B-måling hvor armene er samme tekst måler ingenting."""
    assert ad.workflow("B") != ad.workflow("C")
    assert ad.workflow("A") is None


# ------------------------------------------------------- code-reglerne -----


def test_kode_regler_for_a_er_tomme() -> None:
    assert ad.kode_regler("A", "En runde rummer højst 40 kald.") == {}


def test_kode_regel_14_indsætter_den_faktiske_grænse() -> None:
    grænse = "En runde rummer højst 40 kald: kald nr. 41 udføres ikke."
    for arm in ("B", "C"):
        regler = ad.kode_regler(arm, grænse)
        assert "{grænse}" not in regler["**14."], f"pladsholder lækkede i arm {arm}"
        assert grænse in regler["**14."]


def test_kode_regel_16_modsiger_ikke_svarmarkoeren() -> None:
    """Den gamle regel 16 sagde «derefter intet», mens markørens kontrakt
    tillader værktøjer bagefter. Det er den modsigelse forsøget retter."""
    for arm in ("B", "C"):
        tekst = ad.kode_regler(arm, "x")["**16."]
        assert "derefter intet" not in tekst
        assert "SAMME svar" in tekst or "SAME answer" in tekst


def test_code_sektionen_baerer_armens_regel_16() -> None:
    """Bevis på at udskiftningen når den sektion prompten faktisk bygges af."""
    from core.services.prompt_sections import code_mode
    from core.tools.tool_scoping import tool_scope

    with tool_scope("code"):
        kontrol = code_mode.base_section()
        with ad.arm_scope("B"):
            forsøg = code_mode.base_section()

    assert "Svaret skrives én gang — efter foldet" in kontrol
    assert "Svaret skrives én gang — efter arbejdet" in forsøg
    assert "Svaret skrives én gang — efter foldet" not in forsøg


# ----------------------------------------------------------- chat mode -----


def test_chat_flere_kald_pr_arm() -> None:
    assert ad.chat_flere_kald("A") is None
    assert "Flere kald i samme runde" in ad.chat_flere_kald("B")
    assert "Several calls in the same round" in ad.chat_flere_kald("C")


def test_chat_sektionen_baerer_armens_batching_regel() -> None:
    from core.services.prompt_sections import chat_mode

    kontrol = chat_mode._chat_flere_kald()
    with ad.arm_scope("C"):
        forsøg = chat_mode._chat_flere_kald()

    assert kontrol != forsøg
    assert "Several calls in the same round" in forsøg


# --------------------------------------------------- output_discipline -----


def _od_linjer() -> list[str]:
    return [
        "- Et værktøjsassisteret tur har to synlige baner.",
        "- A tool-assisted turn has two visible lanes. Call the first tool BEFORE writing prose.",
        "  Klienten kan folde den under tur-overskriften.",
        "  The client may fold that workstream under the turn header.",
        "- A surface must hold at the width it is read at.",
        "  If it only works wide, it is not finished.",
    ]


def test_output_discipline_erstatter_syntese_kommentaren() -> None:
    ud = ad.output_discipline("B", _od_linjer())
    samlet = "\n".join(ud)
    assert "two visible lanes" not in samlet
    assert "ikke en delleverance" in samlet
    assert "- A surface must hold at the width" in samlet, "resten af blokken skal stå urørt"


def test_output_discipline_tilfoejer_flade_placering() -> None:
    samlet = "\n".join(ad.output_discipline("C", _od_linjer()))
    assert "Place a visual surface where its point is made" in samlet


def test_output_discipline_uden_anker_kaster_ikke() -> None:
    """En omformuleret kilde må koste armens effekt — ikke prompten."""
    linjer = ["- noget helt andet", "- og mere"]
    assert ad.output_discipline("B", linjer) == linjer
    assert ad.output_discipline("C", linjer) == linjer


def test_output_discipline_a_er_urørt() -> None:
    linjer = _od_linjer()
    assert ad.output_discipline("A", linjer) == linjer


# ------------------------------------------------------- html_placering -----


def test_html_placering_retter_appendiks_reglen() -> None:
    tekst = "Blah. Læg den SIDST i beskeden, ikke midt i prosaen. Mere tekst."
    assert "Placér den inline" in ad.html_placering("B", tekst)
    assert "Place it inline" in ad.html_placering("C", tekst)
    assert "Læg den SIDST" not in ad.html_placering("B", tekst)


def test_html_placering_lader_a_og_manglende_anker_vaere() -> None:
    tekst = "Læg den SIDST i beskeden, ikke midt i prosaen."
    assert ad.html_placering("A", tekst) == tekst
    assert ad.html_placering("B", "uden anker") == "uden anker"
