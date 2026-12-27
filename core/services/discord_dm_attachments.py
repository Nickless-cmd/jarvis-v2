"""Owner-stamped journal and fenced file storage for private Discord DMs.

This is not wired to Discord ingress until deletion and recovery are verified.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime
import fcntl
import json
import os
from pathlib import Path
import re
import unicodedata
from uuid import uuid4

_ID = re.compile(r'^[0-9a-f]{32}$')
_CLAIMED_TYPES = {'', 'application/octet-stream', 'application/pdf', 'text/plain',
                  'image/png', 'image/jpeg', 'image/gif', 'image/webp'}


def _root() -> Path:
    from core.services.attachment_service import _UPLOAD_ROOT
    return Path(_UPLOAD_ROOT) / 'discord-dm-scoped'


@contextmanager
def _locked():
    root = _root()
    root.mkdir(parents=True, mode=0o700, exist_ok=True)
    fd = os.open(root / '.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield root
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


@contextmanager
def _download_slot():
    """At most four concurrent buffered downloads across local processes."""
    root = _root()
    root.mkdir(parents=True, mode=0o700, exist_ok=True)
    for index in range(4):
        fd = os.open(root / f'.download-{index}.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            continue
        try:
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)
        return
    raise RuntimeError('download capacity exhausted')


def _ensure(conn) -> None:
    conn.execute('''CREATE TABLE IF NOT EXISTS discord_dm_attachment_journal (
        attachment_id TEXT PRIMARY KEY, session_id TEXT NOT NULL,
        owner_user_id TEXT NOT NULL, state TEXT NOT NULL,
        created_at TEXT NOT NULL)''')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_dm_attachment_owner ON discord_dm_attachment_journal(owner_user_id, session_id)')
    from core.runtime.db_runtime_misc import _ensure_channel_attachments_table
    _ensure_channel_attachments_table(conn)


def _flags_enabled(conn) -> bool:
    rows = conn.execute("SELECT key, value_json FROM runtime_state_kv WHERE key IN ('discord_dm_scope_pilot', 'attachment_scope_pilot')").fetchall()
    try:
        flags = {str(row[0]): json.loads(row[1]) for row in rows}
        return flags.get('discord_dm_scope_pilot') is True and flags.get('attachment_scope_pilot') is True
    except (ValueError, TypeError):
        return False


def _path(root: Path, attachment_id: str) -> Path:
    if not _ID.fullmatch(attachment_id):
        raise ValueError('invalid attachment id')
    return root / attachment_id


def _sync_dir(root: Path) -> None:
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _remove_pending(conn, root: Path, *, session_id: str, owner: str) -> bool:
    rows = conn.execute("SELECT attachment_id FROM discord_dm_attachment_journal WHERE session_id=? AND owner_user_id=? AND state='deleting'", (session_id, owner)).fetchall()
    complete = True
    for row in rows:
        aid = str(row[0])
        try:
            _path(root, aid).unlink(missing_ok=True)
            _sync_dir(root)
            conn.execute('DELETE FROM channel_attachments WHERE attachment_id=? AND session_id=? AND channel_type=?', (aid, session_id, 'discord-dm-scoped'))
            conn.execute("DELETE FROM discord_dm_attachment_journal WHERE attachment_id=? AND session_id=? AND owner_user_id=? AND state='deleting'", (aid, session_id, owner))
            conn.commit()
        except (OSError, ValueError):
            conn.rollback()
            complete = False
    return complete


def ingest(dm, *, url: str, filename: str, mime_type: str, size_bytes: int,
           session_id: str, channel_type: str, headers=None) -> dict:
    from core.runtime.db_core import connect
    from core.services import attachment_authorization, attachment_service, discord_dm_authority as authority
    if (session_id != dm.session_id or channel_type != 'discord' or not authority.pilot_enabled()
            or not attachment_authorization.pilot_enabled() or authority.principal() != dm.principal
            or not isinstance(size_bytes, int) or size_bytes < 0 or size_bytes > attachment_service.MAX_SIZE_BYTES):
        return {'status': 'error', 'reason': 'access_denied'}
    try:
        if not recover():
            return {'status': 'error', 'reason': 'recovery_incomplete'}
    except Exception:
        return {'status': 'error', 'reason': 'recovery_incomplete'}
    safe_name = str(filename or '')
    claimed_type = str(mime_type or '').lower().strip()
    if (not safe_name or len(safe_name) > 120 or len(safe_name.encode('utf-8', errors='replace')) > 240
            or '/' in safe_name or '\\' in safe_name or any(unicodedata.category(c).startswith('C') for c in safe_name)
            or claimed_type not in _CLAIMED_TYPES):
        return {'status': 'error', 'reason': 'invalid_metadata'}
    aid = uuid4().hex
    # Retain the process-wide slot until buffered bytes have been committed or
    # discarded, including while waiting for the storage lock.
    try:
        with _download_slot():
            try:
                data = attachment_service._http_download_bounded(url, headers)
                if len(data) > attachment_service.MAX_SIZE_BYTES:
                    raise ValueError('too large')
                try:
                    decoded = data.decode('utf-8')
                    safe_mime = 'text/plain' if '\x00' not in decoded else 'application/octet-stream'
                except UnicodeDecodeError:
                    safe_mime = 'application/octet-stream'
            except Exception:
                return {'status': 'error', 'reason': 'download_failed'}
            return _store_downloaded(dm, aid, data, safe_name, safe_mime, connect=connect)
    except RuntimeError:
        return {'status': 'error', 'reason': 'download_failed'}


def _store_downloaded(dm, aid, data, safe_name, safe_mime, *, connect):
    from core.services import discord_dm_authority as authority
    with _locked() as root:
        path = _path(root, aid)
        with connect() as conn:
            _ensure(conn)
            conn.commit()
            conn.execute('BEGIN IMMEDIATE')
            if not _flags_enabled(conn) or not authority.validate(dm, conn=conn):
                conn.rollback()
                return {'status': 'error', 'reason': 'access_denied'}
            conn.execute('INSERT INTO discord_dm_attachment_journal VALUES (?, ?, ?, ?, ?)',
                         (aid, dm.session_id, dm.principal, 'staging', datetime.now(UTC).isoformat()))
            conn.commit()
            try:
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, 'wb') as out:
                    out.write(data)
                    out.flush()
                    os.fsync(out.fileno())
                _sync_dir(root)
                conn.execute('BEGIN IMMEDIATE')
                if not _flags_enabled(conn) or not authority.validate(dm, conn=conn):
                    raise ValueError('authority changed')
                from core.runtime.db_runtime_misc import store_channel_attachment
                store_channel_attachment(conn=conn, attachment_id=aid, session_id=dm.session_id,
                    channel_type='discord-dm-scoped', filename=safe_name,
                    mime_type=safe_mime,
                    size_bytes=len(data), local_path=str(path), source_url='')
                conn.execute("UPDATE discord_dm_attachment_journal SET state='live' WHERE attachment_id=?", (aid,))
                conn.commit()
                return {'status': 'ok', 'attachment_id': aid}
            except Exception:
                conn.rollback()
                conn.execute("UPDATE discord_dm_attachment_journal SET state='deleting' WHERE attachment_id=?", (aid,))
                conn.commit()
                _remove_pending(conn, root, session_id=dm.session_id, owner=dm.principal)
                return {'status': 'error', 'reason': 'ingestion_failed'}


def delete_session(session_id: str, owner: str, *, expected_generation: int | None = None) -> bool:
    from core.runtime.db_core import connect
    with _locked() as root, connect() as conn:
        _ensure(conn)
        conn.commit()
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute("SELECT owner_user_id, discord_dm_binding, id FROM chat_sessions WHERE session_id=?", (session_id,)).fetchone()
        if expected_generation is not None and (type(expected_generation) is not int or expected_generation <= 0
                                                or not row or row[2] != expected_generation):
            conn.rollback()
            return False
        if row and (row[0] != owner or not row[1]):
            conn.rollback()
            return False
        if not row:
            pending = conn.execute("SELECT 1 FROM discord_dm_attachment_journal WHERE session_id=? AND owner_user_id=? AND state='deleting'", (session_id, owner)).fetchone()
            if not pending:
                conn.rollback()
                return False
        else:
            conn.execute("UPDATE discord_dm_attachment_journal SET state='deleting' WHERE session_id=? AND owner_user_id=?", (session_id, owner))
            from core.services.derived_data_erasure import erase_session_memory_links_locked

            erase_session_memory_links_locked(conn, session_id)
            conn.execute('DELETE FROM chat_messages WHERE session_id=?', (session_id,))
            conn.execute('DELETE FROM chat_sessions WHERE session_id=? AND owner_user_id=?', (session_id, owner))
        conn.commit()
        return _remove_pending(conn, root, session_id=session_id, owner=owner)


def recover() -> bool:
    """Resume interrupted stage/deletion jobs without touching legacy files."""
    from core.runtime.db_core import connect
    with connect() as conn:
        present = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='discord_dm_attachment_journal'").fetchone()
    if not present:
        return True
    with _locked() as root, connect() as conn:
        _ensure(conn)
        conn.commit()
        conn.execute('BEGIN IMMEDIATE')
        conn.execute("""UPDATE discord_dm_attachment_journal SET state='deleting'
            WHERE state='staging' OR (state='live' AND NOT EXISTS (
                SELECT 1 FROM chat_sessions s WHERE s.session_id=discord_dm_attachment_journal.session_id
                AND s.owner_user_id=discord_dm_attachment_journal.owner_user_id
                AND s.discord_dm_binding IS NOT NULL AND s.discord_dm_binding<>''))""")
        pending = conn.execute("SELECT DISTINCT session_id, owner_user_id FROM discord_dm_attachment_journal WHERE state='deleting'").fetchall()
        conn.commit()
        complete = True
        for sid, owner in pending:
            complete = _remove_pending(conn, root, session_id=str(sid), owner=str(owner)) and complete
        return complete


def purge_owner_and_call(owner: str, delete_account) -> bool:
    """Fence new DM files while purging this canonical owner's journal."""
    from core.runtime.db_core import connect
    uid = str(owner or '').strip()
    if not uid:
        return False
    with _locked() as root:
        with connect() as conn:
            _ensure(conn)
            conn.commit()
            conn.execute('BEGIN IMMEDIATE')
            conn.execute("UPDATE discord_dm_attachment_journal SET state='deleting' WHERE owner_user_id=?", (uid,))
            sessions = conn.execute('SELECT DISTINCT session_id FROM discord_dm_attachment_journal WHERE owner_user_id=?', (uid,)).fetchall()
            conn.commit()
            for row in sessions:
                if not _remove_pending(conn, root, session_id=str(row[0]), owner=uid):
                    return False
        return bool(delete_account())
