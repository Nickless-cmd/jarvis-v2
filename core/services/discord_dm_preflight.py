"""Read-only inventory; no result attests the required OS writer fence."""
from __future__ import annotations

import os
from pathlib import Path
import re
import sqlite3
import stat

_SESSION = re.compile(r'^chat-[a-zA-Z0-9_-]{1,128}$')


def inspect(database: Path, uploads: Path, *, owner: str, session: str) -> dict:
    """Count possible legacy remnants, without exposing names, paths or content.

    This is an inventory only: ownership of individual legacy files is unknown.
    Caller-supplied values never constitute an OS-fence attestation.
    """
    if not owner or not _SESSION.fullmatch(session):
        return {'status': 'blocked', 'reason': 'scope_unverified'}
    try:
        uri = Path(database).resolve().as_uri() + '?mode=ro'
        with sqlite3.connect(uri, uri=True) as conn:
            conn.execute('PRAGMA query_only=ON')
            row = conn.execute('SELECT owner_user_id, discord_dm_binding FROM chat_sessions WHERE session_id=?', (session,)).fetchone()
            if not row or row[0] != owner or not row[1]:
                return {'status': 'blocked', 'reason': 'scope_unverified'}
            rows = conn.execute('SELECT local_path FROM channel_attachments WHERE session_id=?', (session,)).fetchall()
            shared = sum(bool(conn.execute('SELECT 1 FROM channel_attachments WHERE session_id<>? AND local_path=? LIMIT 1', (session, row[0])).fetchone()) for row in rows if row[0])
    except (OSError, sqlite3.Error, ValueError):
        return {'status': 'blocked', 'reason': 'database_unavailable'}
    root_fd = session_fd = None
    try:
        root_fd = os.open(uploads, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        session_fd = os.open(session, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=root_fd)
        entries = symlinks = hardlinks = 0
        with os.scandir(session_fd) as scan:
            for entry in scan:
                info = entry.stat(follow_symlinks=False)
                entries += 1
                symlinks += stat.S_ISLNK(info.st_mode)
                hardlinks += stat.S_ISREG(info.st_mode) and info.st_nlink > 1
    except OSError:
        return {'status': 'blocked', 'reason': 'storage_unavailable'}
    finally:
        if session_fd is not None:
            os.close(session_fd)
        if root_fd is not None:
            os.close(root_fd)
    return {'status': 'blocked', 'reason': 'os_writer_fence_not_verified',
            'session_metadata_rows': len(rows), 'shared_path_rows': shared,
            'file_entries': entries, 'symlink_entries': symlinks, 'hardlink_entries': hardlinks}
