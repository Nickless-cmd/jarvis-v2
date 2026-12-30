"""Continuity-v1 inkrement 3: lokal, skrivebeskyttet forespørgsel («read-only owner queries»).

``LocalVoice.answer`` samler visning, ordforråd og sætninger til ét svar på dansk — uden en
sprogmodel, uden netværk og UDEN at skrive noget: at spørge ændrer aldrig lageret. Er den
publicerede tilstand forældet (tilbagekaldelse), svarer den ikke ud fra den gamle.

Et kendt spørgsmål uden noget at sige giver «det kan jeg ikke afgøre lokalt» frem for en
påstand om at intet er sket: en tom liste er ikke bevis for stilhed (spec §3, §4).
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from core.services.continuity_records import Audience
from core.services.continuity_store import ContinuityStore
from core.services.continuity_switches import Switches
from core.services.continuity_views import authorized_view_current
from core.services.continuity_vocabulary import Vocabulary
from core.services.continuity_voice import (
    Clause,
    LocalAnswer,
    change_clauses,
    obligation_clauses,
    pending_clause,
    status_clause,
    uncertainty_clauses,
    unknown_clause,
)

KINDS = ("status", "changes", "obligations", "uncertainty", "summary")


class LocalVoice:
    def __init__(
        self, store: ContinuityStore, vocabulary: Vocabulary, *,
        clock: Callable[[], datetime], partition: str = "shared", switches: Switches | None = None,
    ) -> None:
        self.switches = switches
        self.store = store
        self.vocabulary = vocabulary
        self._clock = clock
        self.partition = partition

    def visible_subjects(self, audience: Audience) -> set[str]:
        """Emner publikummet selv kan se: de eneste et alias må knyttes til."""
        view = authorized_view_current(self.store, self.partition, audience)
        subjects = {ep["subject"] for ep in view["episodes"]}
        subjects |= {gap["source"] for gap in view["unknown_intervals"]}
        subjects |= set(view["last_good"])
        return subjects

    def answer(
        self, audience: Audience, kind: str, *,
        provider_status: str | None = None, available_actions: tuple[str, ...] = (),
    ) -> LocalAnswer:
        if self.switches is not None and not self.switches.is_on("local_voice"):
            # Rollback/standard FRA: ingen lokale svar, og det siges. Intet læses og intet gættes.
            return LocalAnswer((Clause("disabled", "Lokale svar er slået fra.", (), {}),))
        view = authorized_view_current(self.store, self.partition, audience)
        if view["status"] != "ok":
            return LocalAnswer((pending_clause(view),))
        label = self.vocabulary.label_for(audience.owner_id)
        now = self._clock()
        clauses: list[Clause] = []
        if kind in ("status", "summary"):
            status = status_clause(view, provider_status=provider_status, now=now)
            clauses += [status] if status else []
        if kind in ("changes", "summary"):
            clauses += change_clauses(view, label=label)
        if kind in ("obligations", "summary"):
            clauses += obligation_clauses(view, label=label, now=now)
        if kind in ("uncertainty", "summary"):
            clauses += uncertainty_clauses(view, label=label)
        if kind not in KINDS or not clauses:
            clauses.append(unknown_clause(available_actions=available_actions))
        return LocalAnswer(tuple(clauses))
