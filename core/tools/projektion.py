"""Projektion af et svar til modellen — klippet, men aldrig tavst.

## Hvorfor denne fil findes (2/12-2026)

Målt: syv steder i værktøjslagets returnerede svar klippede et agent- eller
research-svar ved 12.000 tegn uden at sige det. Det fulde svar findes i
`agent_messages`, men den returnerede projektion var formet som et komplet
svar — så en modtager kunne ikke se forskel på et svar der VAR 12.000 tegn og
et der var 40.000.

Det er samme fejlform som `side_tasks.py` havde: grænsen var ikke problemet,
det var at tabet var usynligt. Et klippet svar må gerne være kortere end
originalen — det må bare ikke påstå at være hele originalen.

## Kontrakten

`projektion(tekst, maks)` returnerer `(vist, meta)`:

- `vist` er teksten, klippet ved `maks` med en synlig markør til sidst.
- `meta` er tom når intet blev klippet, ellers `{"afkortet": True,
  "fuld_laengde": N, "vist_laengde": M}`.

Markøren er en del af den returnerede tekst med vilje: en model der læser
`reply` skal se i selve teksten at den er klippet, ikke skulle slå et
sidefelt op for at opdage det.
"""

from __future__ import annotations

from typing import Any

#: Standardloftet for en projektion. Uændret fra de syv kaldesteder, så
#: adfærden er den samme — kun synligheden er ny.
STANDARD_MAKS = 12000


def projektion(tekst: str | None, maks: int = STANDARD_MAKS) -> tuple[str | None, dict[str, Any]]:
    """Klip `tekst` til `maks` tegn og sig det, hvis der blev klippet.

    `None` og tom tekst går uændret igennem med tom meta — en manglende
    tekst er ikke en afkortet tekst.
    """
    if not tekst:
        return tekst, {}
    fuld = len(tekst)
    if fuld <= maks:
        return tekst, {}
    vist = tekst[:maks]
    meta = {
        "afkortet": True,
        "fuld_laengde": fuld,
        "vist_laengde": maks,
        "original": "agent_messages",
    }
    return (
        vist
        + f"\n\n[… afkortet: vist {maks} af {fuld} tegn. "
        "Hele svaret ligger i agent_messages — læs det der, ikke her.]",
        meta,
    )


def med_projektion(svar: dict[str, Any], felt: str, tekst: str | None,
                   maks: int = STANDARD_MAKS) -> dict[str, Any]:
    """Sæt `felt` i `svar` til en projektion af `tekst`, plus meta ved klip.

    Bruges hvor svaret bygges som en dict-literal: `med_projektion({...},
    "reply", last_reply)` giver både feltet og `afkortet`-markeringen uden at
    hvert kaldested skal gentage mønstret.
    """
    vist, meta = projektion(tekst, maks)
    svar[felt] = vist
    if meta:
        svar["afkortet"] = meta
    return svar
