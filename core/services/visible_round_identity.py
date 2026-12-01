"""Autoritativ rundeidentitet, mintet ved rundens FØDSEL (1/12-2026).

En runde er ét modelkald og det der hører til det: tænkning, narration, værktøjskald, deres
resultater og `round_complete` for den udførte batch. Runtime kender rundetallet i det øjeblik
kaldet begynder (første pas = runde 0, agentiske iterationer = 1..N, samme tal som
`runtime.agentic_round_start`). Før denne fil bar ledningen intet id: kun `round_complete`, efter
udførelsen, med det første kalds id. Klienten måtte udlede runder af tekst og optælling.

Identiteten er `<run_id>:round:<n>` og ændres aldrig: en blok får den ved fødslen, og ingen senere
hændelse (næste kald, `round_complete`, replay, genforbindelse) flytter ejerskab.

`round_complete` er fortsat den MEKANISKE afslutning af værktøjerne. Den siger intet om rundens
øvrige livscyklus (tænkning, syntese), og den sidste runde behøver ingen efterfølgende `round_start`.
"""
from __future__ import annotations

import logging

from core.services.visible_run_wire import round_start

logger = logging.getLogger(__name__)


def round_key(run_id: str, index: int) -> str:
    return f"{run_id}:round:{int(index)}"


def begin_round(run_id: str, turn: object, index: int) -> str:
    """Fødsel af runde `index`. Returnerer SSE-framen, eller '' hvis runden allerede er født.

    Idempotent: `turn` husker hvilke runder der er begyndt, så en gentagelse (replay, genforbindelse,
    en loop der gentager en iteration) hverken sender en ny frame eller flytter akkumulatorens
    aktuelle runde. Rører aldrig streamen ved fejl: en identitet må ikke kunne vælte en tur.
    """
    key = round_key(run_id, index)
    try:
        ny = turn.begin_round(key)  # type: ignore[attr-defined]
    except Exception as exc:  # noqa: BLE001 — en identitet må aldrig vælte turen; fejlen logges
        logger.warning("round-identity: begin_round(%s) fejlede: %s", key, exc)
        return ""
    return round_start(run_id, key, index) if ny else ""
