"""Lease and dispatch one explicitly autonomous side task while Jarvis is idle."""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

logger = logging.getLogger(__name__)

_MIN_IDLE_SECONDS = 15 * 60
_DAILY_LIMIT = 2
_BUDGET_KEY = "autonomous_side_task_daily_budget"


def _daily_budget_allows() -> bool:
    """At most two idle side-task starts per local runtime day; fail closed."""
    try:
        from core.runtime.db_core import get_runtime_state_value
        from core.util.timezone import dk_now

        day = dk_now().date().isoformat()
        state = get_runtime_state_value(_BUDGET_KEY, {}) or {}
        count = int(state.get("count") or 0) if str(state.get("day") or "") == day else 0
        return count < _DAILY_LIMIT
    except Exception:  # unreadable accounting must fail closed
        return False


def _note_daily_start(task_id: str) -> None:
    from core.runtime.db_core import get_runtime_state_value, set_runtime_state_value
    from core.util.timezone import dk_now

    day = dk_now().date().isoformat()
    state = get_runtime_state_value(_BUDGET_KEY, {}) or {}
    count = int(state.get("count") or 0) if str(state.get("day") or "") == day else 0
    set_runtime_state_value(_BUDGET_KEY, {
        "day": day, "count": count + 1, "last_task_id": str(task_id or "")[:120],
        "last_started_at": datetime.now(UTC).isoformat(),
    })


def _idle_long_enough() -> bool:
    """Fail closed when recent human activity cannot be measured."""
    try:
        from core.services.assembly_prewarm import _seconds_since_last_user_activity

        age = _seconds_since_last_user_activity()
        return age is not None and age >= _MIN_IDLE_SECONDS
    except Exception:  # unknown activity must fail closed
        return False


def _something_running() -> bool:
    try:
        from core.services.inbox_idle_waker import _noget_koerer

        return bool(_noget_koerer())
    except Exception:  # unknown run state must fail closed
        return True


def _session_for_task(task: dict[str, Any]) -> str:
    """Compatibility read only: no fallback, relocation or session creation."""
    from core.services import inbox_binding, side_task_inbox_adapter
    decision = inbox_binding.evaluate_authority('side_task', task.get('side_task_id', ''),
                                                side_task_inbox_adapter.occurrence(task))
    return decision.authority.scope.session_id if decision.allowed else ''


def _directive(task: dict[str, Any]) -> str:
    task_id = str(task.get("side_task_id") or "")
    mode = str(task.get("autonomy_mode") or "inspect")
    return (
        f"[AUTONOM SIDE-OPGAVE — {task_id}]\n"
        f"Titel: {task.get('title') or '(uden titel)'}\n"
        f"Opgave: {task.get('prompt') or '(uden beskrivelse)'}\n\n"
        f"RAMME: mode={mode}; højst {int(task.get('max_minutes') or 20)} minutter; "
        f"højst {int(task.get('max_tool_calls') or 12)} værktøjskald. Brug kun de "
        "værktøjer denne origin allerede har fået. Forsøg aldrig at udvide tilladelserne.\n"
        "STOPREGLER:\n"
        "- Et isoleret fund registreres med flag_side_task og arbejdet fortsætter kun, hvis det er sikkert.\n"
        "- En blokering stopper denne opgave; rapportér årsag og bevar evidensen.\n"
        "- En kritisk/integritetstruende fejl stopper straks uden flere mutationer.\n"
        f"- Er opgaven verificeret løst, luk den med dismiss_side_task(side_task_id=\"{task_id}\", "
        "decision=\"completed\", bevis=\"<konkret bevis>\").\n"
        "- Kan den ikke løses inden for rammen, lad den stå åben og forklar præcist hvorfor."
    )


def _report_exhausted() -> None:
    from core.services import side_tasks
    from core.services.background_attention import report_background_outcome

    for task in side_tasks.unreported_exhausted_autonomy():
        task_id = str(task.get("side_task_id") or "")
        result = report_background_outcome(
            source_kind="side-task", source_id=task_id,
            status="blocked", severity="high",
            summary=(
                f"Side-opgaven {task.get('title') or task_id} er stadig åben "
                f"efter {int(task.get('autonomy_attempts') or 0)} autonome forsøg."
            ),
            suggested_next_step="Gennemgå evidensen og vælg: ny ramme, manuel løsning eller afvisning.",
            requires_attention=True, safe_to_continue=False,
            session_id=str(task.get("arbejds_session") or task.get("session_id") or ""),
        )
        if result.get("inbox") == "ok":
            side_tasks.mark_autonomy_exhausted_reported(task_id)


def dispatch_one() -> dict[str, Any]:
    """Register one exact-source occurrence; the canonical waker owns starts."""
    from core.services import side_tasks, side_task_inbox_adapter
    try:
        _report_exhausted()
        for task in side_tasks.list_open():
            if task.get('autonomy_mode') not in {'inspect', 'local_write'}:
                continue
            if task.get('status') not in {'pending', 'queued'} or side_tasks.sovende(task):
                continue
            result = side_task_inbox_adapter.submit(task['side_task_id'])
            if result.get('status') in {'queued', 'deduped'}:
                return {'status': 'ok', 'started': 0, 'queued': 1,
                        'side_task_id': task['side_task_id'], 'reason': 'canonical-inbox'}
        return {'status': 'ok', 'started': 0, 'queued': 0, 'reason': 'no-authorized-source'}
    except Exception:
        logger.warning('autonomous_side_task: source registration deferred', exc_info=True)
        return {'status': 'error', 'started': 0, 'queued': 0, 'reason': 'source-unavailable'}


__all__ = ['dispatch_one']
