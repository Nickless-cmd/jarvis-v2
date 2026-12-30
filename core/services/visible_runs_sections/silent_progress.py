"""Vis kun optællinger i Desk. Modellens egne ord bliver på tekstkanalen."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Sequence

from core.services.visible_followup_events import (
    FollowupDelta, FollowupDone, FollowupEvent, ToolResult, er_fejlstatus,
)

PAUSE_NOTE = (
    "Giv en kort mellemstatus i din egen stemme på brugerens sprog. "
    "Skriv synlig tekst om ét konkret fund eller hvad der stadig mangler at blive afklaret. "
    "Hold dig til det du ved, uden interne overvejelser, værktøjskald eller slutmarkør. "
    "Du kan fortsætte arbejdet efter denne status."
)


@dataclass
class SilentProgress:
    """Tæl reelle resultater én gang, uafhængigt af løkkens budget og promptens historik."""

    run_id: str
    silent_rounds: int = 0
    results: int = 0
    errors: int = 0
    advised: bool = False

    def observe(self, text: str, results: Sequence[ToolResult]) -> None:
        self.results += len(results)
        self.errors += sum(er_fejlstatus(r.status) or r.status == "guard_blocked" for r in results)
        if (text or "").strip():
            self.silent_rounds = 0
            self.advised = False
        elif results:
            self.silent_rounds += 1
        # En tom syntesepause er hverken et nyt resultat eller synlig tekst.

    def step(self, round_number: int, step: int) -> dict[str, str | int]:
        action = "thinking"
        detail = f"Tænker videre · runde {round_number}"
        if self.silent_rounds >= 2:
            action = "progress"
            detail = f"{self.results} værktøjsresultater indtil nu"
            if self.errors:
                detail += f" · {self.errors} med fejl eller afbrydelse"
        return {
            "type": "working_step", "run_id": self.run_id, "step": step,
            "status": "running", "action": action, "detail": detail,
        }


@dataclass
class PauseText:
    """Vent på første synlige tegn i en statuspause. Bevar indrykning og metadata."""

    prefix: str = ""
    started: bool = False

    def feed(self, event: FollowupEvent) -> FollowupEvent | None:
        if self.started:
            return event
        if isinstance(event, FollowupDelta):
            if not (event.delta or "").strip():
                self.prefix += event.delta or ""
                return None
            self.started = True
            return replace(event, delta=self.prefix + event.delta) if self.prefix else event
        if isinstance(event, FollowupDone) and event.text and not event.text.strip():
            # Done kan have hele teksten, selv når ingen delta er kommet igennem.
            return replace(event, text="")
        return event
