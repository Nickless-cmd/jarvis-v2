"""Continuity-v1: kontinuitet i den dynamiske hale af den synlige prompt.

Udskilt fra ``prompt_contract.py`` (Boy Scout-regel: filen er langt over 2000 linjer, og ændringen
tilføjede logik). Samler de tre trin der hører sammen: FORBEREDELSE (wake-up-digest og den
flag-styrede kontinuitets-blok, begge uden sideeffekt), INDSÆTTELSE i halen, og måling af hvad den
endelige tekst faktisk BAR (spec §5.1 «Included»), så en senere kvittering kun dækker det der kom med.

Ingen model- eller netværkskald. Hver forberedelse er self-safe: en fejl udelader blokken frem for at
vælte prompten.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class ContinuityTail:
    manifest: Any | None = None          # session_wakeup.WakeupManifest
    wakeup_text: str | None = None
    handoff_text: str | None = None


def prepare_continuity_tail(session_id: str | None, user_message: str) -> ContinuityTail:
    """Forbered uden sideeffekt. Wake-up-digesten rykker aldrig mærket her (kun et gyldigt afsluttet
    modelforsøg kvitterer); kontinuitets-blokken er bag flaget ``continuity_handoff_enabled`` (FRA)."""
    tail = ContinuityTail()
    try:
        from core.services.session_wakeup import prepare_wakeup
        tail.manifest = prepare_wakeup(session_id)
        tail.wakeup_text = tail.manifest.text if tail.manifest else None
    except Exception:  # en digest der ikke kunne forberedes udelades; prompten bygges stadig
        tail.manifest = tail.wakeup_text = None
    try:
        from core.services.prompt_sections.continuity_handoff import build_continuity_handoff_section
        tail.handoff_text = build_continuity_handoff_section(user_message)
    except Exception:  # samme: aldrig en grund til at en prompt ikke kan bygges
        tail.handoff_text = None
    return tail


def append_continuity_tail(dyn_tail: list[str], derived_inputs: list[str], tail: ContinuityTail) -> None:
    if tail.wakeup_text:
        dyn_tail.append(tail.wakeup_text)
        derived_inputs.append("wakeup digest (user-msg tail)")
    if tail.handoff_text:
        dyn_tail.append(tail.handoff_text)
        derived_inputs.append("continuity handoff (user-msg tail)")


def final_manifest(tail: ContinuityTail, assembled_text: str) -> Any | None:
    """Manifestet med inklusionen målt på den endelige tekst efter budgettering og trunkering."""
    if tail.manifest is None:
        return None
    return tail.manifest.with_inclusion(
        tail.manifest.text is None or tail.manifest.text in assembled_text
    )
