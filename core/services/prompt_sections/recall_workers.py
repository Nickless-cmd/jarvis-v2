"""Keep a source's SQLite schema open only between reads of one verified prompt.

Every submission gets a fresh context. There are no saved results, cursors,
transactions or permissions. Overlapping readers never queue behind one another.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os

from core.runtime import db_core


def _identity():
    path = db_core.DB_PATH
    try:
        st = path.stat()
    except (AttributeError, OSError):  # No file identity means one-shot readers only.
        return None
    return path, st.st_dev, st.st_ino


class Readers:
    def __init__(self, state, key, names):
        self.state = state
        self.key = key
        self.pools = {name: ThreadPoolExecutor(1, thread_name_prefix="prompt-recall-" + name)
                      for name in names}

    def close(self):
        for pool in self.pools.values():
            # Queued on the owning thread, including behind a late read. Never
            # join a stalled source or cancel the cleanup task at the deadline.
            try:
                pool.submit(db_core.close_pooled_connection)
            except RuntimeError:  # Interpreter shutdown.
                pass
            finally:
                pool.shutdown(wait=False)

    def release(self, complete):
        if complete and _identity() == self.key[1]:
            with self.state.lock:
                if not self.state.closed and self.state.workers is None:
                    self.state.workers = self
                    return
        self.close()


def acquire(names):
    from core.services.prompt_sections import central_prompt_recall as central

    if (not central.reading() or os.getenv("JARVIS_CENTRAL_RECALL_WORKERS") == "0"
            or not 1 <= len(names) <= 6 or len(set(names)) != len(names)):
        return None
    current = central._read.get()
    identity = _identity()
    if not identity or not central.verified_read_binding():
        return None
    key = current.key, identity, tuple(names)
    state = current.state
    with state.lock:
        if current.done or state.closed or current.dispatched:
            return None
        current.dispatched = True
        readers, state.workers = state.workers, None
    if readers is not None:
        if readers.key == key:
            return readers
        readers.close()
    return Readers(state, key, names)
