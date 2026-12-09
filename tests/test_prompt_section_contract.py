"""Strukturel kontrakt: ingen promptsektion må forsvinde lydløst.

Målt 9/12-2026: `output_discipline` blev sendt ind i prompt-bygningen, men
havde ingen post i `section_budgets`. Løkken i `attention_budget.py` itererer
kun over sin egen dict, så sektionen blev droppet uden en fejl — og stod 0
gange i 1.186 prompt-manifester. Det var ikke et isoleret tilfælde:
`mode_orientation` (22/10-2026) og `chat_tone` var fanget i samme fælde.

Denne test vogter fejlklassen i stedet for tilfældet. Enhver sektion der
sendes ind i `_run_budget_selection` skal enten have en budgetpost, eller
være dokumenteret bevidst udeladt — og udeladelsen skal have en mekanisme
der faktisk findes i kilden. En exemption uden mekanisme er en tavs fejl
med en kommentar på.
"""
from __future__ import annotations

import ast
from pathlib import Path

ROD = Path(__file__).resolve().parents[1]
KONTRAKT = ROD / "core/services/prompt_contract.py"
BUDGET = ROD / "core/services/attention_budget.py"

#: Sektioner der bevidst IKKE har en budgetpost, med den mekanisme der
#: bærer dem i stedet. `mekanisme` er et kildestykke der SKAL findes i
#: `prompt_contract.py` — ellers er udeladelsen ikke længere sand.
BEVIDST_UDELADT: dict[str, dict[str, str]] = {
    "self_state": {
        "grund": (
            "Leveres via awareness-halen (prio 41) for at holde den ud af det "
            "cachebare præfiks; sættes til None før budgettet, så posten ville "
            "være død konfiguration."
        ),
        "mekanisme": '_awareness_add(41, "self state numbers"',
    },
}


def _dict_noegler(sti: Path, variabel: str) -> list[str]:
    """Nøglerne i en top-level dict-tildeling, læst fra AST (ikke regex)."""
    trae = ast.parse(sti.read_text(encoding="utf-8"))
    fundet: list[str] | None = None
    for knude in ast.walk(trae):
        if not isinstance(knude, ast.Assign):
            continue
        for maal in knude.targets:
            if isinstance(maal, ast.Name) and maal.id == variabel:
                if isinstance(knude.value, ast.Dict):
                    fundet = [
                        k.value
                        for k in knude.value.keys
                        if isinstance(k, ast.Constant) and isinstance(k.value, str)
                    ]
    assert fundet is not None, f"fandt ikke dict-tildelingen `{variabel}` i {sti}"
    return fundet


def _sektioner_sendt_ind() -> list[str]:
    """Nøglerne i `raw_sections` — det der faktisk sendes til budgettet."""
    return _dict_noegler(KONTRAKT, "raw_sections")


def _budget_noegler() -> list[str]:
    """Nøglerne i `section_budgets`-mappingen i budget-selektionen."""
    trae = ast.parse(BUDGET.read_text(encoding="utf-8"))
    for knude in ast.walk(trae):
        if isinstance(knude, ast.Assign):
            for maal in knude.targets:
                if isinstance(maal, ast.Name) and maal.id == "section_budgets":
                    if isinstance(knude.value, ast.Dict):
                        return [
                            k.value
                            for k in knude.value.keys
                            if isinstance(k, ast.Constant) and isinstance(k.value, str)
                        ]
    raise AssertionError("fandt ikke `section_budgets` i attention_budget.py")


def test_hver_indsendt_sektion_er_regnskabsfoert() -> None:
    """Ingen sektion må mangle både budgetpost og dokumenteret udeladelse."""
    indsendt = set(_sektioner_sendt_ind())
    budget = set(_budget_noegler())
    udeladt = set(BEVIDST_UDELADT)
    uafklaret = sorted(indsendt - budget - udeladt)
    assert not uafklaret, (
        "Disse sektioner sendes ind i prompt-bygningen men har hverken en "
        f"budgetpost eller en dokumenteret udeladelse: {uafklaret}. "
        "Løkken i attention_budget.py dropper dem i stilhed — tilføj en "
        "budgetpost, eller registrér dem i BEVIDST_UDELADT med en grund."
    )


def test_dokumenteret_udeladelse_har_en_mekanisme_i_kilden() -> None:
    """En exemption er kun gyldig hvis mekanismen der bærer sektionen findes."""
    kilde = KONTRAKT.read_text(encoding="utf-8")
    for navn, post in BEVIDST_UDELADT.items():
        assert post.get("grund"), f"{navn}: udeladelse uden grund"
        mekanisme = post["mekanisme"]
        assert mekanisme in kilde, (
            f"{navn} er registreret som bevidst udeladt fordi «{post['grund']}», "
            f"men mekanismen findes ikke i prompt_contract.py: {mekanisme!r}. "
            "Så er sektionen ikke længere udeladt med grund — den er tabt."
        )


def test_budgetposter_uden_modtager_er_synlige() -> None:
    """En budgetpost der aldrig får en sektion er død konfiguration.

    Den må gerne findes (heartbeat-assembleringen leverer sine egne
    sektioner), men den skal stå på en kendt liste, så en ny død post
    opdages i stedet for at ligge og se virksom ud.
    """
    indsendt = set(_sektioner_sendt_ind())
    budget = set(_budget_noegler())
    #: Fodret af heartbeat-assembleringen, ikke af visible-stien.
    HEARTBEAT_FODRET = {
        "private_brain",
        "self_knowledge",
        "liveness",
        "critical_self_knowledge",
        "self_report",
        "inner_visible_bridge",
        "support_signals",
        "continuity",
    }
    uforklaret = sorted(budget - indsendt - HEARTBEAT_FODRET)
    assert not uforklaret, (
        f"Budgetposter uden nogen kendt modtager: {uforklaret}. "
        "Enten er sektionen ikke længere sendt ind (fjern posten), eller "
        "også skal den på HEARTBEAT_FODRET hvis heartbeat leverer den."
    )
