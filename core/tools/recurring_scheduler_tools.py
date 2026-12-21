"""Recurring scheduler tools — Jarvis can schedule repeating tasks."""
from __future__ import annotations

from typing import Any

def _exec_schedule_recurring(args: dict[str, Any]) -> dict[str, Any]:
    from core.tools.routine_operation_tools import schedule_recurring
    return schedule_recurring(args)


def _exec_list_recurring(args: dict[str, Any]) -> dict[str, Any]:
    from core.tools.routine_operation_tools import list_recurring
    return list_recurring(args)


def _exec_cancel_recurring(args: dict[str, Any]) -> dict[str, Any]:
    from core.tools.routine_operation_tools import cancel_recurring
    return cancel_recurring(args)


from core.tools.routine_operation_tools import canonical_recurring_definitions

# Advertised surface is canonical only (schedule/list/cancel). The retired set_recurring_*
# definitions are no longer advertised; their handlers return a typed retirement.
RECURRING_TOOL_DEFINITIONS: list[dict[str, Any]] = canonical_recurring_definitions()


def _exec_set_recurring_channel(args: dict[str, Any]) -> dict[str, Any]:
    from core.tools.routine_operation_tools import retired_legacy
    return retired_legacy('set_recurring_channel')


def _exec_set_recurring_weekday_times(args: dict[str, Any]) -> dict[str, Any]:
    from core.tools.routine_operation_tools import retired_legacy
    return retired_legacy('set_recurring_weekday_times')


def _exec_set_recurring_weekdays(args: dict[str, Any]) -> dict[str, Any]:
    from core.tools.routine_operation_tools import retired_legacy
    return retired_legacy('set_recurring_weekdays')
