"""Crash recovery for owner file deletion. No authority from filename patterns.

The existing per-owner lock serializes reset, final delete and restore. Persist
a move intent in runtime_state_kv before touching the directory. A missing file
after a crash means either the move never happened or cleanup already completed.
A replaced or unverifiable file must stay untouched and cause a partial result.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat
import uuid
from datetime import UTC, datetime

from core.runtime.db_core import connect


def _prefix(owner: str) -> str:
    if not owner.strip():
        raise ValueError("quarantine owner required")
    return "delete-move:v1:" + hashlib.sha256(owner.strip().encode()).hexdigest() + ":"


def _identity(path: Path) -> list[int]:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise OSError("not a regular file")
    return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns]


def _forget(key: str, raw: str) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM runtime_state_kv WHERE key=? AND value_json=?", (key, raw))
        conn.commit()


def _quarantine(path: Path, operation: str) -> Path:
    return path.with_name(f".{path.name}.slettes-{operation}")


def remove(owner: str, path: str | os.PathLike, expected: str | None, *, final: bool) -> str:
    """Reserve this exact file and operation, then verify the file actually moved."""
    from core.services.deletion_undo import file_fingerprint, _restore_quarantine
    p = Path(path).absolute()
    if not final and expected is None:
        return "kept"
    operation = uuid.uuid4().hex
    key = _prefix(owner) + operation
    q = _quarantine(p, operation)
    try:
        version = _identity(p)
    except FileNotFoundError:  # Nothing to remove at this exact path.
        return "absent"
    if os.path.lexists(q):
        return "failed"
    raw = json.dumps({"target": str(p), "version": version, "expected": expected,
                      "final": final, "quarantine": str(q)}, sort_keys=True)
    with connect() as conn:
        conn.execute("INSERT INTO runtime_state_kv(key,value_json,updated_at) VALUES (?,?,?)",
                     (key, raw, datetime.now(UTC).isoformat()))
        conn.commit()
    try:
        os.rename(p, q)
    except FileNotFoundError:  # Nothing to remove at this exact path.
        _forget(key, raw)
        return "absent"
    except OSError:  # Rename failed without moving the original.
        _forget(key, raw)
        return "failed"
    try:
        if _identity(q) != version or (not final and file_fingerprint(q) != expected):
            status = _restore_quarantine(str(q), str(p))
            if status != "kept" or os.path.lexists(q):
                return "kept_quarantine"
        else:
            os.remove(q)
            status = "deleted"
    except OSError:  # Retry only through the durable owner record.
        return "failed"
    _forget(key, raw)
    return status


def recover(owner: str, *, final: bool = False) -> int:
    """Return unresolved operation count. Never discover files by scanning a directory."""
    from core.services.account_data_controls import _identity_paths
    from core.services.deletion_undo import _restore_quarantine, file_fingerprint
    prefix = _prefix(owner)
    with connect() as conn:
        records = conn.execute("SELECT key,value_json FROM runtime_state_kv WHERE key GLOB ?",
                               (prefix + "*",)).fetchall()
    if not records:
        return 0
    roots = {Path(p).absolute() for p in _identity_paths(owner)}
    allowed = roots | {p.with_name(p.name + ".enc") for p in roots}
    daily = {p.parent / "memory" / "daily" for p in roots}
    failed = 0
    for key, raw in records:
        try:
            op = key[len(prefix):]
            record = json.loads(raw)
            p = Path(record["target"])
            q = _quarantine(p, op)
            if (uuid.UUID(hex=op).hex != op or str(q) != record["quarantine"]
                    or (p not in allowed and p.parent not in daily)
                    or p.parent.resolve() != p.parent or type(record["final"]) is not bool):
                raise ValueError("unverified move")
            try:
                current = _identity(q)
            except FileNotFoundError:  # Nothing to remove at this exact path.
                _forget(key, raw)
                continue
            if current != record["version"]:
                raise ValueError("quarantine file replaced")
            if final or record["final"] or (
                    record["expected"] and file_fingerprint(q) == record["expected"]):
                os.remove(q)
            elif _restore_quarantine(str(q), str(p)) != "kept" or os.path.lexists(q):
                raise OSError("cannot restore moved file")
            _forget(key, raw)
        except (ValueError, KeyError, TypeError, OSError):  # Retain exact intent for review and retry.
            failed += 1
    return failed
