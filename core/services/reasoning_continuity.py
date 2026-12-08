"""Reasoning-kontinuitet gennem et forloeb — ét sted, ikke tre kopier.

## Hvorfor modulet findes

DeepSeek thinking-mode afviser en request med HTTP 400 hvis en tidligere
assistant-tur mangler ``reasoning_content``. Tre steder i koden udfyldte
derfor feltet med en placeholder, hver med sin egen streng og hver uden at
sige til nogen at der var sket et tab. Resultatet var at kontinuiteten
kunne gaa tabt uden at det kunne ses: modellen fik en request der blev
accepteret, men baandet til dens egen tidligere taenkning var klippet.

MN-004 (Bjoern 8/12-2026) kraever at kontinuitet er en TILSTAND der kan
aflaeses, ikke en antagelse. Dette modul er den ene funktion der baade
udfylder feltet og returnerer hvad der faktisk skete.

## Tilstandene

``preserved``   turen havde sit eget reasoning — intet blev erstattet.
``lost``        turen manglede det og fik en placeholder. Baandet er brudt.
``translated``  turen kom fra en ANDEN provider (fx failover til Ollama),
                saa dens reasoning er ikke den samme slags. Baandet findes,
                men det er oversat, ikke bevaret.

``translated`` er med vilje ikke ``preserved``: en failover der genbruger
exchanges uden at markere det faar det til at se ud som om modellen husker
sin egen taenkning, mens den i virkeligheden laeser en andens.

## Hvad modulet IKKE goer

Det skriver ikke til disk, kalder ikke netvaerket og aendrer ikke
beskederne ud over at tilfoeje det felt API'et kraever. Det er en ren
funktion over beskedlisten.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

from core.services.deepseek_modelnavne import er_thinking_model

#: Placeholder for en tur fra foer reasoning blev gemt.
LEGACY_PLACEHOLDER = (
    "[legacy turn — reasoning trace not preserved before "
    "reasoning_content persistence shipped]"
)

#: Placeholder for en tur i dette forloeb hvor traaden ikke blev fanget.
MISSING_PLACEHOLDER = (
    "[reasoning trace not captured for this turn — preserving "
    "field so deepseek thinking-mode accepts the request]"
)

PRESERVED = "preserved"
LOST = "lost"
TRANSLATED = "translated"


@dataclass(slots=True)
class ContinuityReport:
    """Hvad der faktisk skete med reasoning-feltet i denne beskedliste."""

    preserved: int = 0
    lost: int = 0
    translated: int = 0
    #: Indeks i den returnerede liste for de ture der mistede traaden.
    lost_turns: list[int] = field(default_factory=list)

    @property
    def state(self) -> str:
        """Den samlede tilstand: det vaerste der skete vinder.

        Raekkefoelgen er med vilje: et tabt baand kan ikke opvejes af at
        andre ture blev bevaret, og en oversaettelse er ikke et tab — men
        den er heller ikke en bevarelse.
        """
        if self.lost:
            return LOST
        if self.translated:
            return TRANSLATED
        return PRESERVED

    @property
    def complete(self) -> bool:
        """Er hver eneste assistant-tur baaret af sin egen taenkning?"""
        return self.lost == 0 and self.translated == 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "preserved": self.preserved,
            "lost": self.lost,
            "translated": self.translated,
            "lost_turns": list(self.lost_turns),
            "complete": self.complete,
        }


def _reasoning_of(message: Mapping[str, Any]) -> str:
    return str(message.get("reasoning_content") or "").strip()


def ensure_continuity(
    messages: Iterable[Mapping[str, Any]],
    *,
    model: str,
    provider: str = "deepseek",
    translated: bool = False,
) -> tuple[list[dict[str, Any]], ContinuityReport]:
    """Udfyld manglende ``reasoning_content`` og rapportér hvad der skete.

    ``translated=True`` bruges naar beskedlisten kommer fra en anden provider
    end den der skal svare nu (failover). Ture UDEN eget reasoning taeller da
    som ``translated`` frem for ``lost``: baandet er ikke brudt, det er
    oversat — og det skal kunne ses at det er tilfaeldet.

    Er modellen ikke en thinking-model, returneres listen uroert med en
    rapport hvor intet er tabt: feltet er ikke noedvendigt, saa dets fravaer
    er ikke et tab.
    """
    out: list[dict[str, Any]] = []
    report = ContinuityReport()

    if not er_thinking_model(model, provider=provider):
        for message in messages:
            out.append(dict(message))
        return out, report

    for index, message in enumerate(messages):
        item = dict(message)
        if item.get("role") != "assistant":
            out.append(item)
            continue
        if _reasoning_of(item):
            report.preserved += 1
            out.append(item)
            continue
        if translated:
            report.translated += 1
            item["reasoning_content"] = MISSING_PLACEHOLDER
        else:
            report.lost += 1
            report.lost_turns.append(index)
            item["reasoning_content"] = MISSING_PLACEHOLDER
        out.append(item)

    return out, report


def mark_translated(
    messages: Iterable[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Markér en genbrugt beskedliste som oversat fra en anden provider.

    Failover genbruger exchanges uaendret. Uden en markering ser det ud som
    om modellen husker sin egen taenkning. Markeringen ligger i et felt
    API'et ignorerer, saa den kan ikke aendre requesten — kun aflaeses.
    """
    out: list[dict[str, Any]] = []
    for message in messages:
        item = dict(message)
        if item.get("role") == "assistant":
            item["reasoning_translated"] = True
        out.append(item)
    return out
