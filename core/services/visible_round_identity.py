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


class ToolRounds:
    """Bind live observations to the round that announced each call."""

    def __init__(self) -> None:
        self._announced: set[tuple[str | None, str]] = set()
        self._finished: set[tuple[str | None, str]] = set()
        self._latest: dict[str, str | None] = {}

    def announce(self, tool_id: str, key: str | None) -> bool:
        """A replay in the same round must not create another block."""
        if (key, tool_id) in self._announced:
            return False
        self._announced.add((key, tool_id))
        self._latest[tool_id] = key
        return True

    def finish(self, tool_id: str, payload: dict, current: str | None) -> tuple[str | None, bool]:
        """Resolve a late result or a result-only call and report whether it has a block."""
        key = self.key(tool_id, payload, current)
        if not payload.get("round_key") and (key, tool_id) in self._finished:
            # A completed older call cannot claim a new round's result-only call.
            key = current
        existing = (key, tool_id) in self._announced
        self._finished.add((key, tool_id))
        if not existing:
            self._announced.add((key, tool_id))
            if key == current:
                self._latest[tool_id] = key
        return key, existing

    def pending(self, tool_id: str, key: str | None) -> bool:
        """Only a live, announced block can be closed by a denial."""
        return (key, tool_id) in self._announced and (key, tool_id) not in self._finished

    def key(self, tool_id: str, payload: dict, fallback: str | None = None) -> str | None:
        """Keep explicit round keys on late events. Legacy events follow the announcement."""
        explicit = payload.get("round_key")
        if isinstance(explicit, str) and explicit:
            return explicit
        return self._latest.get(tool_id, fallback)

    def stamp(self, tool_id: str, payload: dict, fallback: str | None = None) -> dict:
        """Add round identity when known and keep legacy events otherwise unchanged."""
        key = self.key(tool_id, payload, fallback)
        return {**payload, "round_key": key} if key else payload
