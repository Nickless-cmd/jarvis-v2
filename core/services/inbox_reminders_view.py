"""Read-only reminder projection into the existing scoped inbox collector."""
from dataclasses import replace

from core.services import reminder_inbox_adapter


def read_scoped_reminders(scope):
    from core.services.inbox_view_scope import (
        _failed_source, _filter_raw_rows,
    )

    result = reminder_inbox_adapter.view_reader(scope, limit=None)
    if result.get("status") == "unknown":
        return _failed_source("planlagte", result.get("reason") or "source_error")
    rows = [dict(row, id=row["task_id"], beskrivelse=row["focus"])
            for row in result.get("items", [])]
    filtered = _filter_raw_rows(
        "planlagte", rows, scope, default_kind="reminder", id_keys=("id",),
    )
    if not result.get("count_exact", False) and filtered.coverage is not None:
        filtered.coverage = replace(
            filtered.coverage, status="partial", complete=False,
            exhaustive=False, count_exact=False, has_unresolved=True,
            reason="unresolved_authority",
        )
    return filtered
