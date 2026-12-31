"""Background byte index for the open side-task source of the visible inbox.

Only positions in the current state_store generation survive preparation. No
text, decisions or ownership data are retained. The scoped collector still
resolves every candidate against the live source. None requests its ordinary
full read, including the existing error reporting and coverage rules.
"""
from __future__ import annotations

import json
import logging
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.runtime import state_store
from core.services.side_task_lifecycle import OPEN_STATUSES, VALID_STATUSES

_log = logging.getLogger(__name__)
_MAX_BYTES = 32 * 1024 * 1024
_WS = re.compile(r"[ \t\r\n]*")


@dataclass(frozen=True)
class _Index:
    generation: tuple[int, ...]
    spans: tuple[tuple[int, int], ...]


_ready: _Index | None = None


def _version(info: os.stat_result) -> tuple[int, ...]:
    # state_store.save_json_strict publishes by atomic replacement. Include
    # ctime too, so restoring mtime or replacing an equal-sized file is safe.
    if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= _MAX_BYTES:
        raise ValueError("not a bounded regular file")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _current(path: Path, src, version: tuple[int, ...]) -> bool:
    return _version(os.fstat(src.fileno())) == version == _version(path.lstat())


def valid_task_row(row: Any) -> bool:
    """Check structure before filtering by status on both read paths."""
    return isinstance(row, dict) and row.get("status") in VALID_STATUSES


def _array_records(raw: bytes):
    """Yield every array element and its UTF-8 range. Each source validates its own rows."""
    text = raw.decode("utf-8")
    decoder = json.JSONDecoder()
    pos = _WS.match(text).end()
    if text[pos:pos + 1] != "[":
        raise ValueError("expected JSON array")
    pos = _WS.match(text, pos + 1).end()
    offset = pos  # Only ASCII whitespace and the opening bracket so far.
    if text[pos:pos + 1] != "]":
        while True:
            row, end = decoder.raw_decode(text, pos)
            size = len(text[pos:end].encode("utf-8"))
            yield row, offset, size
            after = _WS.match(text, end).end()
            if text[after:after + 1] != ",":
                pos = after
                break
            pos = _WS.match(text, after + 1).end()
            offset += size + (pos - end)
    if text[pos:pos + 1] != "]" or _WS.match(text, pos + 1).end() != len(text):
        raise ValueError("invalid end of task array")


def _spans(raw: bytes) -> tuple[tuple[int, int], ...]:
    """Decode one complete JSON array, retaining only open elements' UTF-8 ranges."""
    spans = []
    for row, start, size in _array_records(raw):
        if not valid_task_row(row):
            raise ValueError("invalid side task record")
        if row["status"] in OPEN_STATUSES:
            spans.append((start, size))
    return tuple(spans)


def _enabled() -> bool:
    from core.services import assembly_prewarm, central_xproc
    return (os.environ.get("JARVIS_CENTRAL_INBOX_INDEX", "1") != "0"
            and central_xproc.process_role() == "api"
            and assembly_prewarm.assembly_prewarm_enabled())


def prepare() -> bool:
    """Single API prewarm loop publishes one complete immutable generation."""
    global _ready
    try:
        if not _enabled():
            _ready = None
            return False
        path = state_store._path("side_tasks")
        version = _version(path.lstat())
        if _ready is not None and _ready.generation == version:
            return True
        with path.open("rb") as src:
            if not _current(path, src, version):
                return False
            spans = _spans(src.read(version[2] + 1))
            if not _current(path, src, version):
                return False
        _ready = _Index(version, spans)
        _log.info("central-inbox-index ready")
        return True
    except Exception as exc:  # background preparation must never interrupt the prewarm loop
        _ready = None
        _log.debug("central-inbox-index skipped (%s)", type(exc).__name__)
        return False


def open_rows() -> list[dict[str, Any]] | None:
    """Read fresh candidates, never wait on background work or return partial data."""
    ready = _ready
    if ready is None:
        return None
    try:
        from core.services.prompt_assembly_runtime import visible_prompt_assembly_active
        if not visible_prompt_assembly_active() or not _enabled():
            return None
        path = state_store._path("side_tasks")
        if _version(path.lstat()) != ready.generation:
            return None
        rows = []
        with path.open("rb") as src:
            if not _current(path, src, ready.generation):
                return None
            for offset, size in ready.spans:
                src.seek(offset)
                row = json.loads(src.read(size).decode("utf-8"))
                if not isinstance(row, dict) or row.get("status") not in OPEN_STATUSES:
                    return None
                rows.append(row)
            if _current(path, src, ready.generation):
                return rows
    except Exception as exc:  # fall through to the original source reader
        _log.debug("central-inbox-index fallback (%s)", type(exc).__name__)
    return None
