"""Producent for rutine create/edit-succeskort (acceptrække 01/03/04).

Tager det en rutine-handler faktisk gjorde (RoutineView fra RoutineService) og bygger
et lukket-enum resultat til registret. ``verified`` sættes KUN når rutinen er læst
tilbage (read-back) og matcher det rapporterede; ellers er udfaldet ``reported``.
Ingen rutinefelter ud over ``name`` forlader producenten.
"""
from __future__ import annotations

from typing import Any

TOOL = 'routine_change'
_PENDING_STATUSES = {'draft'}


def build_result(view: Any, *, readback: Any = None, read_back_attempted: bool = True) -> dict:
    """Rapporteret udfald → registerets enum-konvolut. Fail-closed: manglende view → status error."""
    name = getattr(view, 'name', None)
    if view is None or not isinstance(name, str) or not name.strip():
        return {'status': 'error'}
    outcome = 'pending' if getattr(view, 'status', None) in _PENDING_STATUSES else 'ok'
    verified = False
    if read_back_attempted and readback is not None:
        same = (getattr(readback, 'routine_id', None) == getattr(view, 'routine_id', object())
                and getattr(readback, 'name', None) == name
                and getattr(readback, 'version', None) == getattr(view, 'version', object()))
        if same:
            verified = True
        elif outcome == 'ok':
            outcome = 'partial'   # noget blev gemt, men aflæsningen matcher ikke det rapporterede
    return {'status': 'ok', 'name': ' '.join(name.split())[:160], 'outcome': outcome, 'verified': verified}


def present_routine_change(view: Any, *, actor: Any = None) -> dict:
    """Læs tilbage via RoutineService, byg resultat og aflever til kortvejen. Returnerer resultatet."""
    readback = None
    attempted = actor is not None
    if attempted:
        try:
            from core.services.routine_service import RoutineService
            readback = RoutineService(actor).get(getattr(view, 'routine_id', ''))
        except Exception:  # noqa: BLE001 — ingen aflæsning = kun «reported»
            readback = None
    result = build_result(view, readback=readback, read_back_attempted=attempted)
    try:
        from core.services.registered_tool_cards import remember_native
        remember_native(TOOL, result)
    except Exception:  # noqa: BLE001 — kortbevis kan aldrig ændre handlerens resultat
        pass
    return result
