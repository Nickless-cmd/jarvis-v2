"""Medie-værktøjerne skal kunne NÅS i chat og code — ikke bare findes.

## Målingen der udløste filen (3/12-2026, Bjørn)

Bjørn bad om at DIL, HTML, video og billeder skulle være en del af
præsentations-midlerne. Målt mod `tool_scoping.py` i stedet for mod kataloget:

    pollinations_image       -> INGEN scope-liste
    pollinations_video       -> INGEN scope-liste
    pollinations_video_edit  -> INGEN scope-liste
    hf_text_to_video         -> INGEN scope-liste
    slides_create            -> INGEN scope-liste

    openrouter_image / openrouter_image_edit -> både chat og code

Konsekvensen var skæv og konkret: kun det BETALTE billedværktøj nåede frem.
Gratis billede og al video var usynlige præcis dér hvor samtalen foregår. Det
er samme mønster som `read_attachment` (6/9-2026), `vis_graf` (27/10-2026) og
`vaelg_flade` (2/12-2026): bygget, testet, kaldbart — og filtreret væk af en
liste der aldrig fik navnet.

## To ting der måles, og de er forskellige

1. **At navnet findes som værktøj.** Et navn i en scope-liste uden definition
   lover en evne der ikke er der. Samme vagt som
   `test_ingen_spoegelsesnavne_i_listerne` i `test_vis_og_git_i_chat_scope.py`.
2. **At navnet er TILLADT i scope.** Ikke «ikke fraværende» — faktisk med i
   det sæt `allowed_tool_names` returnerer for (owner, chat) og (owner, code).

Den anden er den der ville have fanget fejlen: den første var grøn hele tiden,
fordi værktøjerne fandtes — de var bare ikke nåelige.

## Undtagelsen: `slides_create` er gated (målt, ikke antaget)

`slides_create` kræver godkendelse og annonceres kun når den
invokations-bundne bro er aktiv (K4). Uden broen siger `get_tool_definitions()`
eksplicit «annonceres ikke», og navnet er derfor fraværende i kataloget i en
test-kontekst. Det er en ægte betingelse, ikke en fejl — så testen måler
forskelligt for de to grupper i stedet for at påstå noget falsk.
"""
from __future__ import annotations

import pytest

from core.tools.tool_scoping import (
    CHAT_MODE_TOOLS_BASE,
    CODE_MODE_TOOLS_BASE,
    allowed_tool_names,
)

# De fire medie-værktøjer der stod i nul lister, plus de to betalte der allerede
# var på plads. Alle seks skal være nåelige i både chat og code.
MEDIER_BEGGE = {
    "pollinations_image",
    "pollinations_video",
    "pollinations_video_edit",
    "hf_text_to_video",
    "openrouter_image",
    "openrouter_image_edit",
}


def _katalog() -> set[str]:
    from core.tools.simple_tools import get_tool_definitions

    defs = get_tool_definitions() or []
    return {
        (d.get("function") or {}).get("name") or d.get("name")
        for d in defs
    } - {None}


def test_ingen_spoegelsesnavne_i_medielisterne():
    """Hvert navn skal svare til et værktøj der faktisk findes i kataloget."""
    katalog = _katalog()
    for navn in MEDIER_BEGGE:
        assert navn in katalog, (
            f"{navn} står i scope-listerne men findes ikke som værktøj — "
            "det lover en evne der ikke er der"
        )


@pytest.mark.parametrize("navn", sorted(MEDIER_BEGGE))
def test_medie_vaerktoejer_er_tilladte_i_chat(navn):
    """Målt som TILSTEDEVÆRELSE i det sæt chat-scope faktisk giver ejeren."""
    tilladte = allowed_tool_names(
        role="owner", scope="chat", all_names=_katalog()
    )
    assert navn in tilladte, (
        f"{navn} er ikke i chat-scope for owner — så findes det reelt ikke "
        "for den der arbejder i samtalen"
    )


@pytest.mark.parametrize("navn", sorted(MEDIER_BEGGE))
def test_medie_vaerktoejer_er_tilladte_i_code(navn):
    """En demo-optagelse eller et diagram til dokumentationen er arbejde."""
    tilladte = allowed_tool_names(
        role="owner", scope="code", all_names=_katalog()
    )
    assert navn in tilladte, (
        f"{navn} er ikke i code-scope for owner — så kan den ikke bruges "
        "til det arbejde den blev bygget til"
    )


def test_slides_create_staar_i_chat_listen():
    """`slides_create` er gated bag godkendelses-broen, så den kan ikke måles
    gennem kataloget her. Det der KAN måles, er at navnet står i den liste der
    bestemmer hvad ejeren ser når broen er aktiv — ellers er den usynlig
    præcis når den bliver tilgængelig."""
    assert "slides_create" in CHAT_MODE_TOOLS_BASE, (
        "slides_create står ikke i CHAT_MODE_TOOLS_BASE — så forsvinder den "
        "den dag godkendelses-broen er aktiv"
    )


def test_slides_er_bevidst_i_code_ogsaa():
    """Slides er en præsentationsflade — og et oplæg er et arbejdsprodukt i code
    mode lige så meget som et billede. Besluttet 3/12-2026: den hører i BEGGE
    lister. Vagtens opgave er at gøre fravalget til en beslutning: fjernes den
    fra code-listen igen, skal det være med vilje, ikke som et uheld."""
    assert "slides_create" in CODE_MODE_TOOLS_BASE, (
        "slides_create er forsvundet fra code-listen — så kan der ikke bygges et "
        "oplæg i code mode, hvor arbejdsproduktet faktisk laves"
    )
