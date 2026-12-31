"""Locate wakeup records for prompt rebuilds without storing their contents.

The collector still enumerates and sorts the live source. Its M1 resolver used
to decode the whole array again for every candidate. Only that search uses the
index. Both the row and its authority are read afresh, including terminal rows.
"""
from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping

from core.runtime import state_store
from core.services.central_inbox_sources import _array_records, _current, _enabled, _version

_log = logging.getLogger("uvicorn.error")


@dataclass(frozen=True)
class _Index:
    generation: tuple[int, ...]
    offsets: Mapping[bytes, tuple[int, int]]


_ready: _Index | None = None


def _key(source_id, occurrence_id):
    return hashlib.sha256(json.dumps([source_id, occurrence_id]).encode("ascii")).digest()


def _identity(row):
    wid = row.get("wakeup_id") or ""
    return str(wid), str(row.get("occurrence_id") or wid)


def prepare() -> bool:
    """Prepare offsets while idle on the existing API prewarm worker."""
    global _ready
    try:
        from core.services.visible_stream_gate import visible_streaming

        if not _enabled():
            _ready = None
            return False
        path = state_store._path("self_wakeups")
        generation = _version(path.lstat())
        if _ready and generation == _ready.generation:
            return True
        if visible_streaming():
            return False
        offsets = {}
        with path.open("rb") as src:
            if not _current(path, src, generation):
                return False
            for row, start, size in _array_records(src.read(generation[2] + 1)):
                # Match self_wakeup._load, including wakeup-specific terminal states.
                if not isinstance(row, dict):
                    continue
                # next(...) in the full resolver selects the first duplicate.
                offsets.setdefault(_key(*_identity(row)), (start, size))
            if not _current(path, src, generation) or visible_streaming():
                return False
        _ready = _Index(generation, MappingProxyType(offsets))
        _log.info("central-wakeup-index ready")
        return True
    except Exception as exc:
        _ready = None
        _log.debug("central-wakeup-index unavailable (%s)", type(exc).__name__)
        return False


def read_row(source_id: str, occurrence_id: str) -> dict | None:
    """Read the exact current candidate or defer to the normal full scan."""
    ready = _ready
    if ready is None:
        return None
    try:
        from core.services.prompt_assembly_runtime import visible_prompt_assembly_active

        if not visible_prompt_assembly_active() or not _enabled():
            return None
        span = ready.offsets.get(_key(source_id, occurrence_id))
        if span is None:
            return None
        path = state_store._path("self_wakeups")
        if _version(path.lstat()) != ready.generation:
            return None
        with path.open("rb") as src:
            if not _current(path, src, ready.generation):
                return None
            src.seek(span[0])
            data = src.read(span[1])
            if len(data) != span[1]:
                return None
            row = json.loads(data.decode("utf-8"))
            if (isinstance(row, dict) and _identity(row) == (source_id, occurrence_id)
                    and _current(path, src, ready.generation)):
                return row
    except Exception as exc:
        _log.debug("central-wakeup-index fallback (%s)", type(exc).__name__)
    return None
