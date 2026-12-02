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
    from core.services.prompt_workflow_contract import workflow_narration_contract

    contract = workflow_narration_contract()

    assert "at most 2–3 rendered lines and 1–2 short sentences" in contract
    assert "decision, the blocker, or the next action" in contract
    assert "Never narrate routine progress" in contract


def test_synthesis_must_open_with_the_decision_not_the_finding() -> None:
    """Formkravet, ikke længdekravet (2/12-2026).

    Målt på 4.432 mellemregninger: median 207 tegn — næsten samme længde som
    de synteser Bjørn pegede på — men de åbnede med hvad der var fundet. Det
    var ikke pladsen der manglede; det var hvad den blev brugt på.
    """
    from core.services.prompt_workflow_contract import workflow_narration_contract

    contract = workflow_narration_contract()

    assert "Open with what you now do" in contract
    assert "never with what you found" in contract
    assert "The reader has already" in contract, (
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
