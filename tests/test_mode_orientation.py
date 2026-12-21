"""Mode-orienteringen: prompten skal vide hvilket rum den bygges i.

## Hvorfor testen findes

`set_tool_scope()` har ligget i `visible_runs.py` siden 24/9 og er kørt FØR
prompten blev bygget — men prompten læste den aldrig. Målt 22/10-2026: nul
forekomster af mode-bevidsthed i hele prompt-kæden. Resultatet var at modellen
gættede på hvilket rum den var i, og derfor måtte bedes om at lade være med at
kode i chat mode.

## Hvad testen vogter — og hvorfor netop det

Registreringen er FIRE steder, og tre af dem fejler i STILHED:

1. `prompt_contract.raw_sections` — uden den findes sektionen ikke.
2. `attention_budget.section_budgets` — `select_sections_under_budget`
   itererer over DENNE dict, ikke over input. Et navn der mangler her bliver
   droppet uden fejl og uden spor.
3. `AttentionBudget.mode_orientation` + de to visible-profiler — uden
   `must_include` kan budgettet fortrænge orienteringen.
4. `section_placement.PRAEFIKS_SEKTIONER` — et navn der ikke står i en af de
   to lister bliver heller ikke placeret.

Test 3 er den vigtigste: den kalder den ÆGTE budget-vælger. En test der kun
læser `raw_sections` ville være grøn selv om sektionen blev droppet.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.services.attention_budget import (  # noqa: E402
    get_attention_budget,
    select_sections_under_budget,
)
from core.services.prompt_contract import (  # noqa: E402
    _visible_mode_orientation_instruction,
)
from core.services.prompt_sections.section_placement import (  # noqa: E402
    HALE_SEKTIONER,
    PRAEFIKS_SEKTIONER,
    placer_sektioner,
)
from core.tools.tool_scoping import reset_tool_scope, set_tool_scope  # noqa: E402


def _section(scope: str, *, compact: bool = False) -> str:
    token = set_tool_scope(scope)
    try:
        text = _visible_mode_orientation_instruction(compact=compact)
    finally:
        reset_tool_scope(token)
    assert text, f"ingen sektion for scope={scope!r}"
    return text


def test_chat_scope_siger_chat_og_peger_paa_code():
    text = _section("chat")
    assert "CHAT MODE" in text
    # Udvejen skal stå der — «ikke her», ikke «det kan jeg ikke».
    assert "code mode" in text
    # Og den må ikke love shell i chat mode.
    assert "Du har fil- og shell-adgang" not in text


def test_code_scope_siger_code_og_kraever_verifikation():
    text = _section("code")
    assert "CODE MODE" in text
    assert "Verificér" in text


def test_tom_scope_gaetter_ikke_i_stilhed():
    """Ældre klienter og mobil uden mode-signal sender tom scope.

    Den må ikke give None — så ville præfikset skifte mellem to tilstande uden
    at nogen kunne se hvorfor — og den må ikke påstå en mode den ikke har.
    """
    text = _section("")
    assert "UDEN mode-signal" in text
    assert "CHAT MODE" not in text


def test_sektionen_er_deterministisk_for_samme_scope():
    """Cache-krav: samme scope skal give byte-identisk tekst.

    Præfikset er det DeepSeek cacher. En sektion der varierer mellem to ture i
    samme mode ville koste hele værktøjsarrayet plus samtalen.
    """
    assert _section("chat") == _section("chat")
    assert _section("code") == _section("code")


def test_kompakt_variant_er_kortere():
    fuld = _section("chat", compact=True)
    assert len(fuld) < len(_section("chat"))


def test_budgettet_slipper_sektionen_igennem():
    """Den ægte vagt: den faktiske budget-vælger, ikke bare dict-medlemskab."""
    for profil in ("visible_full", "visible_compact"):
        budget = get_attention_budget(profil)
        selected, trace = select_sections_under_budget(
            budget=budget,
            sections={"mode_orientation": "x" * 300},
        )
        assert selected.get("mode_orientation"), f"{profil} droppede orienteringen"
        row = [s for s in trace.sections if s.name == "mode_orientation"]
        assert row and row[0].included, f"{profil}: ingen spor-række"


def test_profilerne_kraever_sektionen():
    for profil in ("visible_full", "visible_compact"):
        sb = get_attention_budget(profil).mode_orientation
        assert sb.must_include, f"{profil} kan fortrænge orienteringen"
        assert sb.max_chars >= 400, f"{profil}: for lidt plads til sektionen"


def test_placeringen_er_forrest_og_praefiks():
    from core.services.prompt_sections.section_placement import FORREST_SEKTIONER

    # Flyttet 20/12-2026 fra FORREST til PRAEFIKS: mode er IKKE stabilt pr.
    # session (målt 14 chat↔code-skift på 29 min i én session), så en placering
    # forrest divergerede ved position 0 ved hvert skift. Nu ligger det fælles
    # fundament FØR mode-teksten.
    assert "mode_orientation" in PRAEFIKS_SEKTIONER
    assert "mode_orientation" not in HALE_SEKTIONER
    assert "mode_orientation" not in FORREST_SEKTIONER, (
        "den skal ligge i PRAEFIKS, ikke FORREST — forrest placering koster "
        "hele det cachede prefix ved hvert mode-skift"
    )
    # ``parts`` er IKKE tom når funktionen kaldes: de statiske workspace-filer
    # ligger der allerede. Det er hele grunden til at FORREST findes.
    parts: list[str] = ["SOUL", "IDENTITY"]
    hale: list[str] = []
    placer_sektioner(
        selected={"mode_orientation": "MODE", "capability_truth": "CAP"},
        labels={},
        parts=parts,
        dyn_tail=hale,
        derived_inputs=[],
    )
    assert parts == ["SOUL", "IDENTITY", "MODE", "CAP"], (
        "orienteringen skal stå EFTER de statiske filer og FØR capability_truth"
    )
    assert hale == []


def test_ingen_levende_tal_i_sektionen():
    """Samme mønstre som `test_praefiks_uden_levende_tal` vogter imod."""
    import re

    for scope in ("chat", "code", ""):
        text = _section(scope)
        assert not re.search(r"\d+\s*min since last session", text)
        assert not re.search(r"\(\d+ dage siden\)", text)
        assert not re.search(r"(curiosity|fatigue|frustration|confidence)=\d", text)


@pytest.mark.parametrize("scope", ["chat", "code", ""])
def test_sektionen_er_ikke_tom(scope):
    assert 100 < len(_section(scope))


@pytest.mark.parametrize("scope", ["chat", "code", ""])
@pytest.mark.parametrize("profil", ["visible_full", "visible_compact"])
def test_budgettet_slipper_hele_sektionen_igennem(scope, profil):
    """Den ægte grænse er budgettet — ikke et tal skrevet i testen.

    Frem til 6/12-2026 stod der et haandholdt loft her (20.000, senere 34.000).
    Det maalte det forkerte: den faktiske prompt bliver klippet af
    `select_sections_under_budget`, saa en sektion paa 31.423 tegn kunde bestaa
    testen mens budgettet sendte 15.846 — 15.577 tegn forsvandt, midt i
    flade-reglerne. Et haandholdt tal kan ikke se det, fordi det ikke er den
    graense der bliver haandhaevet.

    Denne test kalder den ÆGTE vaelger og kraever at teksten kommer ud igen
    ubeskaaret. Haever nogen sektionen uden at haeve budgettet, fejler den her
    med det praecise antal tabte tegn.
    """
    text = _section(scope)
    budget = get_attention_budget(profil)
    selected, _trace = select_sections_under_budget(
        budget=budget, sections={"mode_orientation": text},
    )
    sendt = selected.get("mode_orientation") or ""
    assert sendt == text, (
        f"{profil} klippede {len(text) - len(sendt)} af {len(text)} tegn "
        f"(scope={scope!r}). Loftet er {budget.mode_orientation.max_chars} tegn. "
        "Hæv budgettet i `attention_budget` — en must_include-sektion der "
        "klippes midt i lover mere end prompten holder."
    )


def test_warmeren_bygger_samme_orientering_som_live():
    """REGRESSIONSVAGT (22/10-2026).

    Prompten indledes nu med en mode-orientering. Warmeren bygger sit eget
    præfiks ad en ANDEN funktion (`build_visible_stable_prefix`), så uden
    orienteringen dér divergerer varmet og live cache fra FØRSTE tegn — og den
    varmede cache bliver aldrig ramt. Det er samme fejlform som 22. juni, hvor
    ærligheds-reglen kun stod i live-stien.

    Testen låser begge halvdele: at orienteringen ER i warmer-præfikset, og at
    den er byte-identisk med live-prefikset i samme mode.
    """
    from core.services.prompt_contract import (
        DYNAMIC_TAIL_SENTINEL,
        build_visible_chat_prompt_assembly,
        build_visible_stable_prefix,
    )
    from core.tools.tool_scoping import reset_tool_scope, set_tool_scope

    for scope in ("chat", "code"):
        token = set_tool_scope(scope)
        try:
            warm = build_visible_stable_prefix(
                provider="deepseek",
                model="deepseek-v4-flash",
                name="bjorn",
                compact=False,
            )
            live = build_visible_chat_prompt_assembly(
                name="bjorn",
                user_message="hej",
                provider="deepseek",
                model="deepseek-v4-flash",
                session_id="warmer-vagt",
            )
            live = getattr(live, "text", None) or str(live)
        finally:
            reset_tool_scope(token)

        assert warm, f"{scope}: warmer-prefiks er tomt"
        # Flyttet 20/12-2026: orienteringen står EFTER det fælles fundament
        # (SOUL/IDENTITY/USER/QUICK_FACTS), ikke først. Mode er ikke stabilt pr.
        # session — målt 14 chat↔code-skift i én session — så en placering først
        # gjorde hele prefixet koldt ved hvert skift.
        fornavn = "Du er i CHAT MODE" if scope == "chat" else "Du er i CODE MODE"
        assert fornavn in warm, f"{scope}: orienteringen mangler i warmer-prefikset"
        assert warm.index(fornavn) > warm.index("Quick Facts"), (
            f"{scope}: orienteringen skal ligge EFTER det fælles fundament"
        )
        i = live.find(DYNAMIC_TAIL_SENTINEL)
        praefiks = live[:i] if i >= 0 else live
        assert praefiks.startswith(warm), (
            f"{scope}: warmer-prefikset er IKKE et byte-identisk prefix af "
            "live-assembly — den varmede cache rammes aldrig"
        )
