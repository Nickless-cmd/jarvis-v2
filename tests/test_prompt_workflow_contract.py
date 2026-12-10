"""Regression tests for the visible agentic workflow prompt contract."""
from __future__ import annotations


def test_visible_prompt_assembly_injects_the_workflow_contract_in_its_tail() -> None:
    import inspect

    from core.services import prompt_contract

    source = inspect.getsource(prompt_contract._build_visible_chat_prompt_assembly_impl)

    assert "_dyn_tail.append(workflow_narration_contract())" in source


def test_turn_opening_is_not_subject_to_the_intermediate_length_budget() -> None:
    from core.services.prompt_workflow_contract import workflow_narration_contract

    contract = workflow_narration_contract()

    assert "opening of the turn is unrestricted" in contract
    assert "Do not apply a length judgment" in contract


def test_intermediate_synthesis_has_a_tight_meaningful_budget() -> None:
    """10/12-2026 (Bjørn, efter live-målingerne): 90–150 tegn, aldrig over 180, og ingen
    tvungen syntese. Tallene bor ÉT sted (``synthesis_limits``) og kontrakten bygges af dem."""
    from core.services.prompt_workflow_contract import (
        SYNTHESIS_MAX_CHARS, SYNTHESIS_TARGET_CHARS, synthesis_limits, workflow_narration_contract,
    )

    contract = workflow_narration_contract()
    lo, hi = SYNTHESIS_TARGET_CHARS

    assert (lo, hi, SYNTHESIS_MAX_CHARS) == (90, 150, 180)
    assert synthesis_limits() in contract
    assert "2–3 rendered lines" not in contract, "det gamle linjetal er tilbage som konkurrerende regel"
    assert "materially new" in contract
    assert "skip the synthesis" in contract, "syntesen må ikke være tvungen"
    assert "mechanical receipt adds nothing" in contract
    assert "Do not re-deliberate a decision" in contract
    assert "the judgement stays yours" in contract
    assert "verification and self-criticism are not optional" in contract
    assert "natural Danish" in contract, "svarsproget skal stadig være dansk"


def test_synthesis_must_open_with_the_decision_not_the_finding() -> None:
    """Formkravet, ikke længdekravet (2/12-2026).

    Målt på 4.432 mellemregninger: median 207 tegn — næsten samme længde som
    de synteser Bjørn pegede på — men de åbnede med hvad der var fundet. Det
    var ikke pladsen der manglede; det var hvad den blev brugt på.
    """
    from core.services.prompt_workflow_contract import workflow_narration_contract

    contract = workflow_narration_contract()

    assert "open with what you now do" in contract
    assert "never with what you found" in contract
    assert "the reader has already seen the" in contract, (
        "kravet skal baere sin egen begrundelse — ellers bliver det endnu en "
        "regel uden grund, og dem har vi maalt at jeg bryder"
    )


def test_maal_synteser_klassificerer_formen() -> None:
    """Måleværktøjet skal skelne referat fra beslutning, ikke måle længde."""
    import importlib.util
    import sys
    from pathlib import Path

    sti = Path(__file__).resolve().parents[1] / "scripts" / "maal_synteser.py"
    spec = importlib.util.spec_from_file_location("maal_synteser", sti)
    modul = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    # `@dataclass` slaar `cls.__module__` op i sys.modules — uden denne
    # registrering fejler dataclasses med 'NoneType' object has no attribute.
    sys.modules[spec.name] = modul
    spec.loader.exec_module(modul)

    assert modul.klassificer("Jeg retter udvælgelsen til kronologisk rækkefølge.") == "beslutning"
    assert modul.klassificer("Jeg har målt 4.432 mellemregninger i databasen.") == "referat"
    assert modul.klassificer("Søgningen ramte bredt men ikke sømmen.") == "referat"
    assert modul.klassificer("Så står den på det seneste step til næste step.") == "beslutning"


def test_post_fold_round_budget_is_behavioral_and_safety_can_override_it() -> None:
    from core.services.prompt_workflow_contract import workflow_narration_contract

    contract = workflow_narration_contract()

    assert "aim to finish within 3–4 additional agentic rounds" in contract
    assert "normal upper behavioral bound, not a hard runtime limit" in contract
    assert "correctness or safety requires it" in contract
