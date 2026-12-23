"""Rundens rådgivende noter i en agentisk tur — udskilt fra `visible_runs.py`.

Boy Scout-udskillelse (6/12-2026): budget-varslet stod inline i den agentiske
løkke. Det flyttes hertil som én enhed sammen med den nye Nexus-note, fordi
begge er samme slags: en `RAADGIVNING` i halen, der rider med på en runde der
sker alligevel og aldrig selv er grunden til at turen fortsætter
(`run_trailing`-docstringen forklarer hvorfor den skelnen koster runder).

## Nexus-noten

Bjørn 6/12-2026: «hvis han er i et run skal den lægge besked om han skal læse
sin nexus post, om det er i rummet eller nexus inbox». En besked der ankommer
midt i et run ligger i indbakken, men indbakke-sektionen bygges ved turens
start — den når ham først i næste tur. Noten siger det i den runde der kommer.

Den bruger IKKE styrings-kanalen (`append_visible_run_steer`): den afbryder
modellen midt i strømmen og bliver vist som en brugerbesked. En Nexus-besked
må ikke kunne stoppe hans arbejde — se `nexus_attention`'s grænse mellem
vækning og gating.

Kun i code-scope: det er dér `nexus_post` findes, og en note om et værktøj han
ikke har, er en note han ikke kan handle på.
"""
from __future__ import annotations

import logging
import time
from typing import Any

logger = logging.getLogger(__name__)

#: Beskeder fra lige før runnet startede er allerede i indbakke-sektionen.
#: Vinduet dækker dem der ankom mens prompten blev bygget.
_FOER_START_SEKUNDER = 60
#: Antal runs hvis noter huskes i processen. Et run lever minutter, ikke timer.
_MAKS_RUNS = 64

# run_id -> (tidspunkt for første runde, besked-id'er der allerede er nævnt)
_set_i_run: dict[str, tuple[float, set[str]]] = {}


def _nexus_note(run_id: str) -> str:
    from core.services import nexus_inbox
    from core.services.nexus_attention import DATA_MAERKE, ulaeste_til_jarvis

    nu = time.time()
    if run_id not in _set_i_run:
        if len(_set_i_run) >= _MAKS_RUNS:
            _set_i_run.pop(next(iter(_set_i_run)))
        _set_i_run[run_id] = (nu - _FOER_START_SEKUNDER, set())
    start, naevnt = _set_i_run[run_id]
    nye = [r for r in ulaeste_til_jarvis(nexus_inbox._load(), siden=start)
           if str(r.get("message_id") or "") not in naevnt]
    if not nye:
        return ""
    naevnt.update(str(r.get("message_id") or "") for r in nye)
    linjer = []
    for r in nye[:5]:
        hvor = "rummet" if r.get("room_id") else "din Nexus-indbakke"
        afsender = str(r.get("sender_principal") or "?").removeprefix("external:")
        resume = " ".join(str(r.get("summary") or "").split())[:140]
        linjer.append(f"- {r.get('message_id')} i {hvor} fra {afsender} "
                      f"({r.get('message_type')}): {resume}")
    if len(nye) > 5:
        linjer.append(f"- … og {len(nye) - 5} til")
    return ("Ny Nexus-post mens du arbejder:\n" + "\n".join(linjer)
            + "\nLæs den med `nexus_post` når du når et naturligt stop, og svar dér "
              f"hvis den spørger dig om noget. {DATA_MAERKE}")


def laeg_rundens_noter(
    tur_hale: Any, *, round_index: int, max_rounds: int, run_id: str, tool_scope: str,
) -> None:
    """Læg rundens rådgivende noter i halen. Kaldes ikke på den afsluttende runde.

    Self-safe: en note der ikke kan bygges, udelades — den må aldrig vælte turen.
    """
    try:
        from core.services.round_budget_notice import round_budget_notice

        varsel = round_budget_notice(round_index=round_index, max_rounds=max_rounds)
    except Exception:  # noqa: BLE001 — budget-varslet er rådgivning; uden det kører turen videre
        varsel = ""
    if varsel:
        tur_hale.tilfoej_runde(varsel)

    try:
        from core.services.execution_budget_projection import note_for_round
        proj_note = note_for_round(
            run_id=run_id, round_index=round_index, max_rounds=max_rounds,
        )
    except Exception as exc:  # noqa: BLE001 — projektionen er rådgivning, aldrig en fejl i turen
        logger.warning("round_advisory_notes: budgetprojektionen kunne ikke bygges for %s: %s", run_id, exc)
        proj_note = ""
    if proj_note:
        tur_hale.tilfoej_runde(proj_note)

    if str(tool_scope or "").strip().lower() != "code" or not run_id:
        return
    try:
        note = _nexus_note(run_id)
    except Exception as exc:  # noqa: BLE001 — Nexus-noten er rådgivning, aldrig en fejl i turen
        logger.warning("round_advisory_notes: Nexus-noten kunne ikke bygges for %s: %s", run_id, exc)
        note = ""
    if note:
        tur_hale.tilfoej_runde(note)


__all__ = ["laeg_rundens_noter"]
