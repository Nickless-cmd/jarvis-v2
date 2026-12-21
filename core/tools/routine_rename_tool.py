"""Compatibility export for the canonical scoped routine-management adapter."""
from core.tools.routine_operation_tools import ROUTINE_CHANGE_DEFINITION as DEFINITION
from core.tools.routine_operation_tools import routine_change


def rename_routine(arguments: dict) -> dict:
    """Preserve the registered public handler while sharing canonical validation."""
    return routine_change(arguments)
