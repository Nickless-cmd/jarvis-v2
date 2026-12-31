"""One owner-bound, immutable projection of the active Brain index in API memory.

The worker scans the same columns as the foreground, without embedding blobs.
No messages, entry bodies, queries, decisions, rankings or prompts are stored.
A single read-only SQLite observer proves every use against its own generation.
"""
from __future__ import annotations

import logging
import os
import sqlite3
from contextlib import suppress
from dataclasses import dataclass
from threading import Lock

from core.services.brain_search import index_rows

_log = logging.getLogger(__name__)
_writer = Lock()
_guard = Lock()
_MAX_ROWS = 65536
_MAX_TEXT = 64 * 1024**2


@dataclass(frozen=True)
class _Snapshot:
    observer: sqlite3.Connection
    generation: tuple
    owner: str
    rows: tuple


_ready: _Snapshot | None = None


def _enabled():
    from core.services.assembly_prewarm import brain_index_prewarm_enabled
    return (os.getenv("JARVIS_CENTRAL_BRAIN_ROWS") != "0"
            and os.getenv("JARVIS_CENTRAL_PROMPT_RECALL") != "0"
            and brain_index_prewarm_enabled())


def _identity(path):
    path = path.resolve(strict=True)
    st = path.stat()
    return path, st.st_dev, st.st_ino


def _generation(conn, path):
    if conn.in_transaction:
        raise ValueError("observer has a transaction")
    version = index_rows._version(conn)
    if type(version) is not int:
        raise ValueError("unknown index generation")
    return _identity(path), version


def _publish(snapshot):
    global _ready
    with _guard:
        old, _ready = _ready, snapshot
    if old:
        with suppress(sqlite3.Error):
            old.observer.close()


def clear():
    """Drop the projection and release its observer, including during shutdown."""
    with _writer:
        _publish(None)


def _scan(conn):
    from core.services.visible_stream_gate import visible_streaming
    sql, params = index_rows._select(None, None, False)
    cursor = conn.execute(sql, params)
    result = []
    size = 0
    try:
        while chunk := cursor.fetchmany(512):
            if visible_streaming() or len(result) + len(chunk) > _MAX_ROWS:
                return None
            size += sum(len(x) for row in chunk for x in row if isinstance(x, (str, bytes)))
            if size > _MAX_TEXT:
                return None
            result.extend(chunk)
        return tuple(result)
    finally:
        cursor.close()


def prepare() -> bool:
    """Refresh while idle. Never hold the publication lock over a scan."""
    if not _writer.acquire(False):
        return False
    conn = None
    try:
        from core.services import central_injection_registry as registry, jarvis_brain
        from core.services.visible_stream_gate import visible_streaming

        if not _enabled():
            _publish(None)
            return False
        if visible_streaming():
            return False
        owner = registry._owner_binding(reader=False)
        if not owner:
            _publish(None)
            return False
        path = jarvis_brain.index_db_path()
        with _guard:
            if (_ready and owner == _ready.owner
                    and _generation(_ready.observer, path) == _ready.generation):
                return True
        _publish(None)
        identity = _identity(path)
        conn = sqlite3.connect(identity[0].as_uri() + "?mode=ro", uri=True,
                               timeout=0, check_same_thread=False)
        before = _generation(conn, path)
        if before[0] != identity:
            return False
        rows = _scan(conn)
        if (not rows or visible_streaming() or not _enabled()
                or owner != registry._owner_binding(reader=False)
                or before != _generation(conn, jarvis_brain.index_db_path())):
            return False
        _publish(_Snapshot(conn, before, owner, rows))
        conn = None
        _log.info("central-brain-rows ready")
        return True
    except Exception as exc:
        _publish(None)
        _log.debug("central-brain-rows skipped (%s)", type(exc).__name__)
        return False
    finally:
        _writer.release()
        if conn is not None:
            with suppress(sqlite3.Error):
                conn.close()


def current(connect_index, db_path, identity):
    """Offer raw rows only to the stock reader inside a verified owner lookup."""
    try:
        from core.identity import workspace_context as wc
        from core.services import central_injection_registry as registry, jarvis_brain
        from core.services.prompt_sections import central_prompt_recall as central

        if (_ready is None or connect_index is not jarvis_brain.connect_index
                or db_path is not jarvis_brain.index_db_path or not _enabled()
                or wc.current_role() != "owner" or not central.verified_read_binding(index=True)):
            return None
        owner = registry._owner_binding(reader=True)
        if not owner or not _guard.acquire(False):
            return None
        try:
            snapshot = _ready
            if (snapshot and snapshot.owner == owner and snapshot.generation[0] == identity
                    and _generation(snapshot.observer, db_path()) == snapshot.generation):
                return snapshot.rows
        finally:
            _guard.release()
    except Exception as exc:
        _log.debug("central-brain-rows unavailable (%s)", type(exc).__name__)
    return None
