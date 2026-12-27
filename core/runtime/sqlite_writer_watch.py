"""Observe the main SQLite WAL writer without touching the database or logging SQL.

Linux owns the PID attribution. A successful DML/BEGIN IMMEDIATE through
db_core adds a source location, never the text or arguments. Other clients,
cursor-only writes and long statements still in progress can be PID-only.
Samples do not prove an unbroken transaction between observations.
"""
from __future__ import annotations

import logging
import os
import re
from pathlib import Path
import sqlite3
import sys
import threading
import time
import weakref

_log = logging.getLogger("uvicorn.error")
# SQLite Unix VFS: WAL_WRITE_LOCK is slot 0, at the SHM lock base (120).
_WAL_WRITE = 120
_watch_path: str | None = None
_active = weakref.WeakValueDictionary()


def _site(frame) -> str:
    name = Path(frame.f_code.co_filename).name
    func = frame.f_code.co_name
    if not re.fullmatch(r"[a-zA-Z0-9_]+[.]py", name) or not func.isidentifier():
        return "unknown"
    return f"{name}:{frame.f_lineno}:{func}"[:144]


class ObservedConnection(sqlite3.Connection):
    """Preserve native transaction semantics and the existing SQLite authorizer."""

    _watch_db = None
    _write_site = None

    def _after_statement(self, sql):
        # Never mistake an attempted or blocked UPDATE for the holder.
        if not self.in_transaction:
            self._write_site = None
        elif self._write_site is None:
            prefix = sql[:64].lstrip().upper().split()
            if prefix and (prefix[0] in ("INSERT", "UPDATE", "DELETE", "REPLACE")
                           or prefix[:2] in (["BEGIN", "IMMEDIATE"], ["BEGIN", "EXCLUSIVE"])):
                try:
                    self._write_site = (threading.get_ident(), threading.get_native_id(),
                                        _site(sys._getframe(2)), time.monotonic())
                    _active[id(self)] = self
                except Exception:  # Frame inspection may be unavailable under an audit hook.
                    self._write_site = None

    def execute(self, sql, parameters=(), /):
        result = super().execute(sql, parameters)
        if _watch_path is not None and self._watch_db == _watch_path:
            self._after_statement(sql)
        return result

    def executemany(self, sql, parameters, /):
        result = super().executemany(sql, parameters)
        if _watch_path is not None and self._watch_db == _watch_path:
            self._after_statement(sql)
        return result

    def executescript(self, sql_script, /):
        self._write_site = None  # sqlite3 can implicitly commit the previous transaction.
        return super().executescript(sql_script)

    def close(self):
        super().close()
        self._write_site = None

    def commit(self):
        super().commit()
        self._write_site = None

    def rollback(self):
        super().rollback()
        self._write_site = None

    def __exit__(self, *args):
        try:
            return super().__exit__(*args)
        finally:
            self._write_site = None


def _owner(lines, device: int, inode: int) -> int | None:
    for line in lines:
        fields = line.split()
        if len(fields) != 8 or fields[1:4] != ["POSIX", "ADVISORY", "WRITE"]:
            continue  # Exclude blocked waiters (->) and reader/checkpoint locks.
        try:
            major, minor, ino = fields[5].split(":")
            if (int(ino) == inode and int(major, 16) == os.major(device)
                    and int(minor, 16) == os.minor(device)
                    and int(fields[6]) <= _WAL_WRITE
                    and (fields[7] == "EOF" or int(fields[7]) >= _WAL_WRITE)):
                return int(fields[4])
        except ValueError:  # Skip a malformed kernel record, never guess its PID.
            continue
    return None


def _read_owner(shm: Path):
    try:
        info = shm.stat()
    except FileNotFoundError:  # No WAL connection yet, or the database was replaced.
        return None
    with open("/proc/locks", encoding="ascii") as fh:
        pid = _owner(fh, info.st_dev, info.st_ino)
    return (info.st_ino, pid) if pid and pid > 0 else None


_SQL_CALLS = {ObservedConnection.execute.__code__, ObservedConnection.executemany.__code__,
              ObservedConnection.executescript.__code__}


def _caller(frame) -> str:
    if frame and frame.f_code in _SQL_CALLS:
        frame = frame.f_back
    return _site(frame) if frame else "unknown"


def _inflight() -> str:
    # Slow first statements have no confirmed write site yet. Other threads
    # here may be readers or waiting writers, so never report them as owners.
    sites = set()
    for frame in sys._current_frames().values():
        while frame:
            if frame.f_code in _SQL_CALLS:
                sites.add(_caller(frame))
                break
            frame = frame.f_back
    return ",".join(sorted(sites)[:8]) or "none"


def _details(pid: int, now: float) -> str:
    if pid != os.getpid():
        return "site=external"
    writers = []
    for conn in list(_active.values()):
        site = conn._write_site
        if site and conn._watch_db == _watch_path:
            writers.append(site)
    if len(writers) != 1:
        return f"site=unknown candidates={len(writers)} inflight={_inflight()}"
    ident, tid, origin, entered = writers[0]
    frame = sys._current_frames().get(ident)
    # A sampled frame helps identify blocking work performed after the write.
    return (f"tid={tid} write_at={origin} current={_caller(frame)} "
            f"since_write_s={max(0.0, now - entered):.2f}")


def _observe(shm: Path, stop: threading.Event) -> None:
    last = None
    first = due = 0.0
    while not stop.wait(1.0):
        try:
            owner = _read_owner(shm)
            now = time.monotonic()
            if not owner or owner != last:
                last, first, due = owner, now, now + 2.0
                continue
            if now >= due:
                pid = owner[1]
                _log.info("sqlite_writer pid=%s sampled_s=%.2f %s", pid, now - first, _details(pid, now))
                due = now + 15.0
        except Exception as exc:  # Diagnostics must not interrupt service or spin on unsupported hosts.
            _log.warning("sqlite_writer monitor unavailable: %s", type(exc).__name__)
            return


def start(db_path: Path):
    """One sampler per API/runtime lifespan. Return its shutdown callback."""
    global _watch_path
    stop = threading.Event()
    thread = threading.Thread(target=_observe, args=(Path(str(db_path) + "-shm"), stop),
                              daemon=True, name="sqlite-writer-watch")
    thread.start()
    _watch_path = str(db_path)
    _log.info("sqlite_writer monitor started pid=%s interval_s=1", os.getpid())

    def shutdown():
        global _watch_path
        _watch_path = None
        stop.set()
        thread.join(timeout=1.5)

    return shutdown
