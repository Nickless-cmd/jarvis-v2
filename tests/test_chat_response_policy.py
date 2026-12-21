from __future__ import annotations

import json
from pathlib import Path

from core.services.chat_response_policy import (
    CHAT_CLOSURES,
    CHAT_ENGAGEMENT_CORE,
    CHAT_FORMAT_CORE,
    CHAT_RESPONSE_DECISION,
    surface_for_reading_task,
)
from core.services.visible_chat_pragmatics import build_chat_mode_dynamic_tail
from core.tools.tool_scoping import tool_scope


def _chat_prompt(message: str = "", session_id: str | None = None) -> str:
    """Stabil prefix + per-tur hale — den chat-prompt modellen faktisk ser.

    Målt 5/11-2026: i v2-layoutet ligger CHAT_MODE_HOW_I_TALK i den cachebare
    prefix, ikke i halen (`test_prompt_mode_layout.py` ejer placeringen).
    Vagterne her målte kun halen og var derfor røde på en prompt der
    fungerede. De skal måle den samlede vej.
    """
    from core.services.prompt_sections.chat_mode import _visible_mode_orientation_instruction

    with tool_scope("chat"):
        prefix = _visible_mode_orientation_instruction(compact=False) or ""
        rest = build_chat_mode_dynamic_tail("", message=message, session_id=session_id)
    return "\n\n".join(part for part in (prefix, rest) if part)


def _code_prompt(message: str = "", session_id: str | None = None) -> str:
    """Samme for code mode, så «når ikke code mode» måles på den vej der kører."""
    from core.services.prompt_sections.chat_mode import _visible_mode_orientation_instruction

    with tool_scope("code"):
        prefix = _visible_mode_orientation_instruction(compact=False) or ""
        rest = build_chat_mode_dynamic_tail("", message=message, session_id=session_id)
    return "\n\n".join(part for part in (prefix, rest) if part)


def test_presentation_eval_cases_cover_thresholds_and_closures() -> None:
    cases = json.loads(
        (Path(__file__).parent / "fixtures" / "chat_response_policy_cases.json").read_text()
    )
    assert len(cases) >= 12
    for case in cases:
        assert case["closure"] in CHAT_CLOSURES, case["name"]
        assert surface_for_reading_task(
            case["task"], item_count=case["items"],
            shared_dimensions=case["dimensions"],
            already_rendered=case.get("rendered", False),
        ) == case["surface"], case["name"]



def test_beslutningen_skal_traeffes_foer_formuleringen() -> None:
    """Fælden: fladevalget blev truffet bagefter, ud fra hvad der allerede stod.

    Målt 24/10-2026: `vaelg_flade` blev bygget kl. 20:21 og første gang kaldt
    55 minutter senere — midt i et svar hvor jeg forklarede hvorfor jeg ikke
    bruger flader. Reglen fandtes, værktøjet virkede, men intet bandt dem
    sammen i tid. Derfor står kravet nu i selve beslutningsreglen.
    """
    from core.services.chat_response_policy import CHAT_PRESENTATION_DECISION

    tekst = " ".join(CHAT_PRESENTATION_DECISION.split())
    assert "vaelg_flade" in tekst
    assert "FØR formuleringen" in tekst
    assert "før du skriver den første sætning" in tekst
    # Kaldet må ikke lække ud i svaret til brugeren.
    assert "nævn det aldrig" in tekst


def test_kravet_naar_chatten_og_ikke_code_mode() -> None:
    """Kravet skal være i den prompt modellen faktisk får — ikke kun i kilden.

    20/12-2026: code mode fik sit eget punkt 19 med samme krav, så
    `vaelg_flade` står nu i BEGGE prompts. Chat'ens formulering («FØR
    formuleringen») er stadig chat-only.
    """
    chat = _chat_prompt(message="sammenlign de to")
    code = _code_prompt(message="ret koden")
    assert "vaelg_flade" in chat
    assert "FØR formuleringen" in chat
    assert "vaelg_flade" in code
    assert "FØR formuleringen" not in code


def test_praesentationskravene_staar_foerst_i_niveau_4() -> None:
    """Fire krav foran fladetyperne — ellers læses niveau 4 som et menukort.

    Målt 1/12-2026: niveau 4 var en API-reference. Den sagde hvilke typer der
    findes og hvornår fladen «ikke er valgfri», men intet om at formen skal
    vælges efter brugerens opgave, at en flade ikke må kunne fjernes uden tab,
    at kompleksitet skal tjene et formål, eller at en flade ikke må se sikrere
    ud end evidensen bag den. Uden de fire læses resten som en opfordring til
    at bruge flest mulige typer.
    """
    from core.services.chat_response_policy import CHAT_PRESENTATION_PRINCIPLES

    for krav in (
        "FORSTÅ FØRST, VÆLG SÅ",
        "KOMPONÉR, DEKORÉR IKKE",
        "KOMPLEKSITET SKAL TJENE ET FORMÅL",
        "FLADEN MÅ IKKE LYVE",
    ):
        assert krav in CHAT_PRESENTATION_PRINCIPLES, krav

    # Lean-transformen splitter på tomme linjer og bevarer kun blokke hvis
    # første linje matcher et præfiks — en tom linje internt river blokken
    # midt over i værktøjsrunder.
    assert "\n\n" not in CHAT_PRESENTATION_PRINCIPLES

    chat = _chat_prompt(message="hvordan ser det ud")
    assert CHAT_PRESENTATION_PRINCIPLES in chat
    # Rækkefølgen er reglen: kravene styrer typelisten, ikke omvendt.
    assert chat.index("Fire krav styrer") < chat.index("Gyldige typer:")
    assert CHAT_PRESENTATION_PRINCIPLES not in _code_prompt(message="ret koden")


def test_chat_core_har_proportionalitet_uden_psykoanalyse() -> None:
    engagement = " ".join(CHAT_ENGAGEMENT_CORE.lower().split())
    format_core = " ".join(CHAT_FORMAT_CORE.lower().split())

    assert "kompetent voksen" in engagement
    assert "opfind ikke en diagnose" in engagement
    assert "psykologisk årsag" in engagement
    assert "moraliser ikke" in engagement
    assert "konsekvens for andre" in engagement
    assert "ét præcist spørgsmål" in engagement
    assert "én ændring" in format_core
    assert "ikke hele materialet igen" in format_core
    assert "al tænkelig information" in format_core


def test_chat_core_kraever_et_reelt_svar_efter_vaerktoejer() -> None:
    decision = " ".join(CHAT_RESPONSE_DECISION.lower().split())

    assert "efter sidste værktøjskald" in decision
    assert "aldrig kun en status som 'færdig'" in decision
    assert "gentag ikke statusopdateringer" in decision


def test_nye_regler_naar_chatten_men_ikke_code_mode() -> None:
    chat = _chat_prompt(message="ret kun overskriften")
    code = _code_prompt(message="ret kun overskriften")

    assert "kompetent voksen" in chat
    assert "Efter sidste værktøjskald" in chat
    assert "ikke hele materialet igen" in chat
    assert "kompetent voksen" not in code
    assert "Efter sidste værktøjskald" not in code


def test_adhd_skærpelsen_staar_i_chat_og_ikke_i_code() -> None:
    """ADHD-skærpelsen (20/12-2026) hører i chat-formatkernen — ikke i code mode.

    Bjørn: «De skal stå i chat mode prompten.. ikk kode mode prompten».
    """
    tekst = " ".join(CHAT_FORMAT_CORE.split())
    for krav in (
        "ADHD-REGEL",
        "en blank linje mellem hvert afsnit",
        "læses højt",
        "FØRSTE LINJE ER NÆSTE HANDLING",
        "SVARET SKAL PRÆSENTERES",
    ):
        assert krav in tekst, krav
    assert "\n\n" not in CHAT_FORMAT_CORE
    assert "ADHD-REGEL" in _chat_prompt(message="hvordan ser det ud")
    assert "ADHD-REGEL" not in _code_prompt(message="ret koden")


def test_intelligent_presentation_staar_i_chat_og_ikke_i_code() -> None:
    """«Intelligent presentation»-blokken er chat-only (19/12-2026).

    Code mode har sit eget punkt 19 i code-kontrakten (20/12-2026) med samme
    krav — fladen vælges før formuleringen — men blokken her er chat'ens.
    """
    from core.services.chat_response_policy import CHAT_INTELLIGENT_PRESENTATION

    assert "Choose the presentation that best serves" in CHAT_INTELLIGENT_PRESENTATION
    assert "\n\n" not in CHAT_INTELLIGENT_PRESENTATION
    assert CHAT_INTELLIGENT_PRESENTATION in _chat_prompt(message="hvordan ser det ud")
    assert CHAT_INTELLIGENT_PRESENTATION not in _code_prompt(message="ret koden")


def test_code_kontrakten_baerer_flade_kravet() -> None:
    """Code mode skal også vælge flade når indholdet har form (Bjørn 20/12-2026).

    Chat havde CHAT_PRESENTATION_DECISION; code havde værktøjerne i scope men
    ingen instruks om at bruge dem. Punktet skal stå i den faktiske code-prompt.
    """
    code = _code_prompt(message="ret koden")

    assert "Fladen er en del af svaret" in code
    assert "vaelg_flade" in code
    assert "vis_graf" in code
    assert "render_mermaid" in code
    assert "vis_widget" in code
    assert "Fladen er en del af svaret" not in _chat_prompt(message="hvordan ser det ud")
