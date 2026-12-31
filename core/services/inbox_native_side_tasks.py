"""Translate native work records into inbox candidates, never into grants."""
from __future__ import annotations

from core.runtime import state_store


def _version():
    try:
        s = state_store._path("side_tasks").stat()
    except FileNotFoundError:  # no side tasks have been created yet
        return None
    return s.st_dev, s.st_ino, s.st_ctime_ns, s.st_mtime_ns, s.st_size


def _candidates(rows):
    from core.services import side_task_inbox_adapter as adapter
    seen = set()
    for row in rows:
        sid = row.get("side_task_id")
        if not isinstance(sid, str) or not sid.strip() or sid != sid.strip() or sid in seen:
            yield {}  # unresolved, never manufacture a binding
            continue
        seen.add(sid)
        if any(k in row for k in ("occurrence_id", "binding", "source_kind", "source_id")):
            # Records already carrying a binding go through normal validation.
            if row.get("source_kind", "side_task") != "side_task":
                yield {}
            else:
                yield row
            continue
        # The authoritative *work* list is wider than this source. As in
        # side_task_inbox_adapter.authority_for, no grant means this work
        # has no inbox delivery. Never infer one from session_id or title.
        if "authorization" not in row and row.get("created_at"):
            continue
        grant = row.get("authorization")
        if isinstance(grant, dict) and grant.get("inbox_authorized") is False:
            continue
        if not isinstance(grant, dict) or grant.get("inbox_authorized") is not True:
            yield {}
            continue
        attempts = row.get("autonomy_attempts", 0)
        if type(attempts) is not int or attempts < 0:
            yield {}
            continue
        # The resolver re-reads the source, mandate, content and scope.
        yield dict(row, occurrence_id=adapter.occurrence(row))


def _read_unindexed():
    """Keep uncertainty alongside valid candidates. list_open drops malformed rows."""
    from core.services.central_inbox_sources import valid_task_row
    from core.services.side_task_lifecycle import OPEN_STATUSES

    raw = state_store.load_json("side_tasks", None)
    if not isinstance(raw, list):
        raise ValueError("unreadable side task source")
    for row in raw:
        if not valid_task_row(row):
            # A missing id is unresolved. Never pass through unvalidated content.
            yield {}
        elif row["status"] in OPEN_STATUSES:
            yield row


def read(scope):
    from core.services import inbox_view_scope as view
    from core.services.central_inbox_sources import open_rows
    version = _version()
    rows = open_rows()
    if rows is None:
        rows = _read_unindexed() if version is not None else []
    result = view._filter_raw_rows(
        "side_opgaver", list(_candidates(rows)), scope,
        default_kind="side_task", id_keys=("side_task_id",),
    )
    if version != _version():
        return view._failed_source("side_opgaver", "source_changed")
    return result
