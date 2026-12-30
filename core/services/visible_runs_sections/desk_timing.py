"""Mellemstatus på Desk uden at ændre valg af værktøjer, model eller runder."""
from __future__ import annotations

from core.services.run_trailing import RundeHale
from core.services.visible_run_types import VisibleRun
from core.services.visible_runs_sections.silent_progress import PAUSE_NOTE, SilentProgress
from core.services.visible_turn_accumulator import TurnAccumulator

QUIET_SECONDS = 12.0
TOOL_NOTE = (
    "Hvis du fortsætter med værktøjer og har et konkret nyt fund eller en hindring, "
    "så nævn det kort med dine egne ord før næste kald i samme runde. "
    "Hold dig til det du ved. Undgå gentagelser, interne overvejelser og en status alene. "
    "Er du klar til at svare, så giv svaret direkte."
)


def interactive_desk(run: VisibleRun) -> bool:
    return (getattr(run, "surface", "") == "desk" and not run.autonomous
            and not getattr(run, "local_tool_exec", False)
            and getattr(run, "origin", "") in ("", "interactive"))


def add_progress_note(tail: RundeHale, progress: SilentProgress, turn: TurnAccumulator,
                      run: VisibleRun, *, pause: bool, required: bool) -> None:
    """Bevar den eksisterende pause. Et tidligere vink er kun til en fri arbejdsrunde."""
    if run.autonomous:
        return
    if pause:
        tail.tilfoej_runde(PAUSE_NOTE)
        return
    if (required or not interactive_desk(run) or progress.advised or progress.silent_rounds < 2
            or turn.quiet_seconds() < QUIET_SECONDS or len(tail) != tail.raadgivning_i_runden):
        return
    tail.tilfoej_runde(TOOL_NOTE)
    progress.advised = True  # Først mere tekst fra modellen kan genåbne muligheden.


def tool_heartbeat(run_id, phase, extra, elapsed, beat):
    """Den eksisterende puls er uafhængig af om Desk viser ventetiden."""
    payload = {"type": "heartbeat", "run_id": run_id, "phase": phase}
    if extra:
        payload.update(extra)
    payload.update(elapsed_s=int(elapsed), beat=beat)
    return payload


def wait_step(run, round_key, elapsed, last, step):
    """Et tidsstempel på arbejdslinjen. Ingen påstand om hvor langt opgaven er nået."""
    if not interactive_desk(run) or elapsed - last < 10:
        return None
    return {
        "type": "working_step", "action": "progress", "run_id": run.run_id,
        "round_key": round_key, "step": step, "status": "running",
        "detail": f"Venter på værktøj · {int(elapsed)} s",
    }
