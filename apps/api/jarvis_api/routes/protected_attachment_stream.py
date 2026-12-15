"""Opt-in attachment delivery with bounded, repeated authority checks.

This cannot recall bytes already delivered, fence legacy workers, or make a
check atomic with the subsequent network send. It is not enabled by default.
"""
from __future__ import annotations

import json
import os
import sqlite3
import stat
from dataclasses import dataclass

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

router = APIRouter()
CHUNK_SIZE = 32768
_MAX_SIZE = 200 * 1024 * 1024


class StreamAuthorityLost(Exception):
    pass


@dataclass(frozen=True)
class _Binding:
    principal: str
    account_generation: int
    session: str
    generation: int
    workspace: str
    role: str
    path: str
    size: int
    device: int
    inode: int
    mtime_ns: int
    ctime_ns: int


def _flag(conn, name: str) -> bool:
    row = conn.execute('SELECT value_json FROM runtime_state_kv WHERE key=?', (name,)).fetchone()
    return bool(row and json.loads(row[0]) is True)


def _principal(bearer: str) -> tuple[str, int]:
    from core.services.attachment_authorization import bind_verified_principal, current_verified_principal, reset_verified_principal
    from core.runtime.jarvisx_auth import verify_token
    token = bind_verified_principal(bearer)
    try:
        principal = current_verified_principal()
    finally:
        reset_verified_principal(token)
    claims = verify_token(bearer)
    generation = claims.get('canonical_generation')
    if not principal or claims.get('sub') != principal or type(generation) is not int or generation <= 0:
        raise StreamAuthorityLost()
    return principal, generation


def _binding(attachment_id: str, bearer: str) -> _Binding:
    from core.runtime import db_core
    from core.services.attachment_authorization import require_session_attachments
    try:
        principal, account_generation = _principal(bearer)
        uri = db_core.DB_PATH.resolve().as_uri() + '?mode=ro'
        conn = sqlite3.connect(uri, uri=True)
        try:
            conn.execute('BEGIN')
            if not _flag(conn, 'protected_attachment_stream_pilot') or not _flag(conn, 'attachment_scope_pilot'):
                raise StreamAuthorityLost()
            row = conn.execute('''SELECT a.session_id, a.local_path, s.id, u.workspace, u.role, a.channel_type, a.mime_type
                FROM channel_attachments a JOIN chat_sessions s ON s.session_id=a.session_id
                JOIN users u ON u.user_id=s.owner_user_id
                WHERE a.attachment_id=? AND u.user_id=? AND u.id=? AND u.deleted_at IS NULL''',
                (attachment_id, principal, account_generation)).fetchone()
        finally:
            conn.close()
        if not row:
            raise StreamAuthorityLost()
        from .widget_delivery_guard import blocked_widget
        if blocked_widget(row[5], row[6]):
            raise StreamAuthorityLost()
        session, path, generation = str(row[0] or ''), str(row[1] or ''), int(row[2])
        require_session_attachments(session, principal, [attachment_id])
        info = os.stat(path, follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode) or info.st_size > _MAX_SIZE:
            raise StreamAuthorityLost()
        return _Binding(principal, account_generation, session, generation, str(row[3]), str(row[4]), path,
                        info.st_size, info.st_dev, info.st_ino,
                        info.st_mtime_ns, info.st_ctime_ns)
    except StreamAuthorityLost:
        raise
    except Exception:
        raise StreamAuthorityLost() from None


def _chunks(attachment_id: str, bearer: str, binding: _Binding):
    try:
        fd = os.open(binding.path, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, 'rb') as source:
            while True:
                if _binding(attachment_id, bearer) != binding:
                    raise StreamAuthorityLost()
                info = os.fstat(source.fileno())
                if (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns) != (
                    binding.device, binding.inode, binding.size, binding.mtime_ns, binding.ctime_ns
                ):
                    raise StreamAuthorityLost()
                chunk = source.read(CHUNK_SIZE)
                if not chunk:
                    return
                yield chunk
    except StreamAuthorityLost:
        raise
    except Exception:
        raise StreamAuthorityLost() from None


def open_checked_chunks(attachment_id: str, bearer: str):
    binding = _binding(attachment_id, bearer)
    return _chunks(attachment_id, bearer, binding)


@router.get('/protected/{attachment_id}')
def protected_attachment(attachment_id: str, request: Request):
    from core.services.attachment_authorization import verified_principal
    from core.runtime import db_core
    try:
        uri = db_core.DB_PATH.resolve().as_uri() + '?mode=ro'
        conn = sqlite3.connect(uri, uri=True)
        try:
            enabled = _flag(conn, 'protected_attachment_stream_pilot')
        finally:
            conn.close()
    except Exception:
        enabled = False
    if not enabled:
        raise HTTPException(status_code=404, detail='Not found')
    subject = verified_principal(request)
    header = request.headers.get('authorization', '')
    if not header.lower().startswith('bearer '):
        raise HTTPException(status_code=403, detail='Access denied')
    bearer = header[7:].strip()
    try:
        binding = _binding(attachment_id, bearer)
        if binding.principal != subject:
            raise StreamAuthorityLost()
    except StreamAuthorityLost:
        raise HTTPException(status_code=403, detail='Access denied') from None
    return StreamingResponse(_chunks(attachment_id, bearer, binding), media_type='application/octet-stream',
        headers={'Content-Length': str(binding.size), 'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'})
