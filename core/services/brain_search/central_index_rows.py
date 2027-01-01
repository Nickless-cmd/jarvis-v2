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
    facts: tuple | None = None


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


def refresh_if_changed() -> None:
    """Probe the idle worker's open observer without waking other sources."""
    from core.services.visible_stream_gate import visible_streaming

    if visible_streaming() or not _guard.acquire(False):
        return
    try:
        snapshot = _ready
        if snapshot is None or index_rows._version(snapshot.observer) == snapshot.generation[1]:
            return
    except sqlite3.Error:
        return  # The regular worker pass will verify or discard the observer.
    finally:
        _guard.release()
    prepare()


def _text_size(rows):
    return sum(len(x) for row in rows for x in row if isinstance(x, (str, bytes)))


def _scan(conn):
    return _scan_rows(conn, None)


def _scan_rows(conn, kinds):
    from core.services.visible_stream_gate import visible_streaming
    sql, params = index_rows._select(kinds, None, False)
    cursor = conn.execute(sql, params)
    result = []
    size = 0
    try:
        while chunk := cursor.fetchmany(512):
            if visible_streaming() or len(result) + len(chunk) > _MAX_ROWS:
                return None
            size += _text_size(chunk)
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
        identity = _identity(path)
        with _guard:
            same_source = (_ready is not None and owner == _ready.owner
                           and identity == _ready.generation[0])
            if same_source and _ready.facts is not None and _generation(_ready.observer, path) == _ready.generation:
                return True
        # A visible build can interrupt _scan. Keep the same owner's observer
        # available for repair. current() still rejects its obsolete generation.
        if not same_source:
            _publish(None)
        conn = sqlite3.connect(identity[0].as_uri() + "?mode=ro", uri=True,
                               timeout=0, check_same_thread=False)
        before = _generation(conn, path)
        if before[0] != identity:
            return False
        rows = _scan(conn)
        # The kind index may enumerate rows in a different order. Run the exact
        # filtered SELECT while idle. Keep references into the immutable full scan.
        facts = None
        if rows and not visible_streaming():
            subset = _scan_rows(conn, ["fakta"])
            if subset is not None:
                by_id = {row[0]: row for row in rows}
                if all(by_id.get(row[0]) == row for row in subset):
                    facts = tuple(by_id[row[0]] for row in subset)
        if visible_streaming():
            return False
        if (not rows or not _enabled() or owner != registry._owner_binding(reader=False)
                or before != _generation(conn, jarvis_brain.index_db_path())):
            _publish(None)  # Retry failed or oversized scans at the normal cadence.
            return False
        _publish(_Snapshot(conn, before, owner, rows, facts))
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


def current(connect_index, db_path, identity, *, facts=False):
    """Offer raw rows only to the stock reader inside a verified owner lookup."""
    try:
        from core.identity import workspace_context as wc
        from core.services import central_injection_registry as registry, jarvis_brain
        from core.services.prompt_sections import central_prompt_recall as central

        if (_ready is None or connect_index is not jarvis_brain.connect_index
                or db_path is not jarvis_brain.index_db_path or not _enabled()
                or facts != central.reading_facts()
                or wc.current_role() != "owner" or not central.verified_read_binding(index=True)):
            return None
        owner = registry._owner_binding(reader=True)
        # Two prompt consumers can arrive together. Only the version probe
        # and pointer swap use this lock, never the scan or its writer lock.
        if not owner or not _guard.acquire(timeout=0.005):
            return None
        try:
            snapshot = _ready
            if (snapshot and snapshot.owner == owner and snapshot.generation[0] == identity
                    and _generation(snapshot.observer, db_path()) == snapshot.generation):
                return snapshot.facts if facts else snapshot.rows
        finally:
            _guard.release()
    except Exception as exc:
        _log.debug("central-brain-rows unavailable (%s)", type(exc).__name__)
    return None


def refresh_from_scan(connect_index, db_path, scope, before, rows):
    """Repair a changed generation from an already necessary full live read.

    The build observer spans the SELECT and the sampling of the long-lived
    observer. Each connection is compared only to its own data_version.
    Never transfer an owner's rows to a different owner, epoch or file.
    """
    global _ready
    if not rows or len(rows) > _MAX_ROWS or not _writer.acquire(False):
        return
    try:
        from core.identity import workspace_context as wc
        from core.services import central_injection_registry as registry, jarvis_brain

        snapshot = _ready
        if (snapshot is None or snapshot.generation[0] != before.identity
                or connect_index is not jarvis_brain.connect_index
                or db_path is not jarvis_brain.index_db_path or not _enabled()
                or wc.current_role() != "owner"
                or snapshot.owner != registry._owner_binding(reader=True)):
            return
        if not _guard.acquire(False):
            return
        try:
            generation = _generation(snapshot.observer, db_path())
        finally:
            _guard.release()
        if (generation == snapshot.generation or generation[0] != before.identity
                or _text_size(rows) > _MAX_TEXT
                or before != index_rows._checked_stamp(scope, db_path, before.ceiling)):
            return
        refreshed = _Snapshot(snapshot.observer, generation, snapshot.owner, tuple(rows))
        if not _guard.acquire(False):
            return
        try:
            _ready = refreshed
        finally:
            _guard.release()
        _log.info("central-brain-rows refreshed from verified full read")
    except Exception as exc:
        _log.debug("central-brain-rows refresh skipped (%s)", type(exc).__name__)
    finally:
        _writer.release()
