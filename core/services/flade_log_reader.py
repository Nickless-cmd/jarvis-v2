"""Read the current and previous bounded JSONL telemetry files."""
from __future__ import annotations

import logging
import os
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from pathlib import Path

logger = logging.getLogger(__name__)


def log_lines(path: Path, *, on_error: Callable[[], None] | None = None,
              on_absent: Callable[[], None] | None = None) -> Iterator[str]:
    """Read a stable pair of file identities, retrying concurrent rotations.

    Open descriptors survive a rename in another process. A change between
    opening and validation requires a retry before any lines are emitted.
    Appends are not a transactional snapshot and may be observed while reading.
    """
    candidates = (path.with_suffix('.jsonl.1'), path)
    for _ in range(3):
        with ExitStack() as stack:
            handles = []
            missing = []
            for candidate in candidates:
                try:
                    handles.append((candidate, stack.enter_context(
                        candidate.open('r', encoding='utf-8', errors='replace')
                    )))
                except FileNotFoundError:
                    missing.append(candidate)
                except OSError:
                    if on_error:
                        on_error()
                    logger.debug('flade-log: could not read retained log')
            try:
                changed = any(candidate.exists() for candidate in missing)
                for candidate, handle in handles:
                    opened = os.fstat(handle.fileno())
                    current = candidate.stat()
                    if (opened.st_dev, opened.st_ino) != (current.st_dev, current.st_ino):
                        changed = True
                        break
            except OSError:
                changed = True
            if changed:
                continue
            if len(missing) == len(candidates) and on_absent:
                on_absent()
            for _, handle in handles:
                try:
                    yield from handle
                except OSError:
                    if on_error:
                        on_error()
                    logger.debug('flade-log: could not read retained log')
            return
    if on_error:
        on_error()
    logger.warning('flade-log: retained logs changed repeatedly during read')
