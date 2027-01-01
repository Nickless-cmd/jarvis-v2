"""Verify a fully archived user_hensyn source on the API worker.

Only terminal rows qualify. No rule text, selections, or counters survive the
idle pass. A live or ambiguous source always takes the ordinary reader.
"""
from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass

from core.runtime import state_store
from core.services.central_inbox_sources import _current, _version

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class _Index:
    generation: tuple[int, ...]
    digest: bytes | None


_ready: _Index | None = None


def prepare() -> bool:
    """Check stored terminal statuses only, never expire a rule by wall clock."""
    global _ready
    try:
        from core.services import assembly_prewarm, user_hensyn as rules
        from core.services.visible_stream_gate import visible_streaming

        if not assembly_prewarm.brain_index_prewarm_enabled():
            _ready = None
            return False
        if visible_streaming():
            return False
        path = state_store._path(rules._STATE_KEY)
        version = _version(path.lstat())
        if _ready and version == _ready.generation:
            return _ready.digest is not None
        with path.open("rb") as src:
            if not _current(path, src, version):
                return False
            raw = src.read(version[2] + 1)
            if len(raw) != version[2] or visible_streaming():
                return False
            data = json.loads(raw.decode("utf-8"))
            rows = data.get("items") if isinstance(data, dict) else data
            # opdater() can retire a rule but cannot reactivate it. An
            # active row below today's weight cutoff still requires the live path.
            terminal = isinstance(rows, list) and bool(rows) and all(
                isinstance(row, dict) and rules.Hensyn.from_dict(row).status in (rules.UDLOEBET, rules.STOEJ)
                for row in rows
            )
            if visible_streaming() or not _current(path, src, version):
                return False
        _ready = _Index(version, hashlib.sha256(raw).digest() if terminal else None)
        if terminal:
            _log.info("central-hensyn archived source verified")
        return terminal
    except Exception as exc:
        _ready = None
        _log.debug("central-hensyn skipped (%s)", type(exc).__name__)
        return False


def archived() -> bool:
    """Verify the exact live file before omitting a no-op read in a visible build."""
    ready = _ready
    if ready is None or ready.digest is None:
        return False
    try:
        from core.services import assembly_prewarm, user_hensyn as rules
        from core.services.prompt_assembly_runtime import visible_prompt_assembly_active

        if not visible_prompt_assembly_active() or not assembly_prewarm.brain_index_prewarm_enabled():
            return False
        path = state_store._path(rules._STATE_KEY)
        if _version(path.lstat()) != ready.generation:
            return False
        with path.open("rb") as src:
            if not _current(path, src, ready.generation):
                return False
            digest = hashlib.sha256(src.read(ready.generation[2] + 1)).digest()
            return (digest == ready.digest and _current(path, src, ready.generation)
                    and _ready is ready)
    except Exception as exc:
        _log.debug("central-hensyn full read (%s)", type(exc).__name__)
        return False
