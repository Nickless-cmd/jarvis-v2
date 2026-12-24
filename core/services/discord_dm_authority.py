"""Server-owned identity and random-generation session binding for private DMs."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from contextvars import ContextVar
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

_binding = ContextVar('discord_dm_binding', default=None)
_MAX_USERS = 128


def pilot_enabled() -> bool:
    try:
        from core.runtime.db_core import connect
        with connect() as conn:
            row = conn.execute('SELECT value_json FROM runtime_state_kv WHERE key=?', ('discord_dm_scope_pilot',)).fetchone()
        return bool(row and json.loads(row[0]) is True)
    except Exception:
        return False


@dataclass(frozen=True)
class DMSession:
    session_id: str
    principal: str
    role: str
    workspace: str
    bot_id: str
    channel_id: str
    author_id: str
    channel_binding: str


def _binding_secret() -> bytes:
    from core.runtime.secrets import read_runtime_key
    # Match the auth reader's environment precedence, without its fallback
    # that generates a transient or new secret during a read.
    env = os.environ.get('JARVISX_AUTH_SECRET', '')
    value = str(read_runtime_key('jarvisx_auth_secret', env_override='JARVISX_AUTH_SECRET' if len(env) >= 32 else None) or '')
    if len(value) < 32:
        raise ValueError('DM binding secret unavailable')
    return value.encode()


def _principal_for_author(author_id: str, *, conn=None) -> tuple[str, str, str]:
    from core.identity import users
    from core.runtime.config import SETTINGS_FILE
    from core.runtime.db_core import connect
    from core.services import keyring_store
    from core.services.encryption import decrypt
    author = str(author_id or '').strip()
    if not author or keyring_store._keyring() is not None:
        raise ValueError('DM identity unavailable')
    with (nullcontext(conn) if conn is not None else connect()) as db:
        rows = db.execute('SELECT user_id, role, workspace, discord_id_enc FROM users WHERE deleted_at IS NULL LIMIT ?', (_MAX_USERS + 1,)).fetchall()
        if len(rows) > _MAX_USERS:
            raise ValueError('DM identity limit')
        matches = []
        for uid, role, workspace, encrypted in rows:
            if not encrypted:
                continue
            key = keyring_store.read_existing_headless_user_key(str(uid), conn=db, settings_file=SETTINGS_FILE)
            if not key:
                raise ValueError('DM identity key unavailable')
            value = decrypt(bytes(encrypted), key).decode('utf-8')
            if value == author:
                matches.append((str(uid), str(role or '').lower(), str(workspace or '')))
    if len(matches) != 1:
        raise ValueError('DM identity ambiguous')
    uid, role, workspace = matches[0]
    with users._LOCK:
        with users._users_file().open('rb') as source:
            raw = source.read(262145)
    if len(raw) > 262144:
        raise ValueError('DM registry limit')
    data = json.loads(raw)
    entries = data.get('users') if isinstance(data, dict) else None
    if not isinstance(entries, list) or len(entries) > _MAX_USERS:
        raise ValueError('DM registry unavailable')
    if any(not isinstance(item, dict) or not all(isinstance(item.get(k), str) and item[k].strip() for k in ('discord_id', 'name', 'workspace', 'role')) for item in entries):
        raise ValueError('DM registry invalid')
    matches_registry = [item for item in entries if item['discord_id'].strip() == author]
    workspace_registry = [item for item in entries if item['workspace'].strip() == workspace]
    if (len(matches_registry) != 1 or len(workspace_registry) != 1
            or matches_registry[0]['workspace'].strip() != workspace
            or matches_registry[0]['role'].strip().lower() != role
            or role not in ('owner', 'member', 'partner', 'guest')):
        raise ValueError('DM registry mismatch')
    return uid, role, workspace


def _tag(bot_id: str, channel_id: str, author_id: str, principal: str) -> str:
    values = [str(x or '').strip() for x in (bot_id, channel_id, author_id, principal)]
    if any(not x for x in values):
        raise ValueError('DM binding fields missing')
    return hmac.new(_binding_secret(), json.dumps(['discord-dm-v1', *values], separators=(',', ':')).encode(), hashlib.sha256).hexdigest()


def reserve_dm_session(*, bot_id: str, channel_id: str, author_id: str) -> DMSession:
    from core.runtime.db_core import connect
    from core.runtime.db import _ensure_chat_session_workspace_columns
    from core.services.chat_sessions import _sikr_flag_kolonner
    principal, role, workspace = _principal_for_author(author_id)
    tag = _tag(bot_id, channel_id, author_id, principal)
    with connect() as conn:
        _ensure_chat_session_workspace_columns(conn)
        _sikr_flag_kolonner(conn)
        conn.commit()
        conn.execute('BEGIN IMMEDIATE')
        columns = {row[1] for row in conn.execute('PRAGMA table_info(chat_sessions)')}
        if 'discord_dm_binding' not in columns:
            conn.execute('ALTER TABLE chat_sessions ADD COLUMN discord_dm_binding TEXT')
        conn.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_chat_discord_dm_binding ON chat_sessions(discord_dm_binding) WHERE discord_dm_binding IS NOT NULL')
        row = conn.execute('SELECT session_id, owner_user_id, COALESCE(kind,\'chat\') FROM chat_sessions WHERE discord_dm_binding=?', (tag,)).fetchone()
        if row:
            if row[1] != principal or row[2] != 'chat':
                raise ValueError('DM session owner mismatch')
            sid = str(row[0])
        else:
            sid = 'chat-' + uuid4().hex
            now = datetime.now(UTC).isoformat()
            from core.services import session_owner as _so
            if _so.kanonisk_session_ejer(principal) != principal:   # invariant: kanonisk ejer ved persistens
                raise ValueError('DM session owner is not canonical')
            conn.execute("INSERT INTO chat_sessions (session_id, title, created_at, updated_at, owner_user_id, kind, discord_dm_binding) VALUES (?, 'New chat', ?, ?, ?, 'chat', ?)", (sid, now, now, principal, tag))
        conn.commit()
    # Registry/identity is not in this transaction.  Recheck before granting.
    if _principal_for_author(author_id) != (principal, role, workspace):
        raise ValueError('DM identity changed')
    return DMSession(sid, principal, role, workspace, str(bot_id), str(channel_id), str(author_id), tag)


def bind(session: DMSession):
    return _binding.set(session)


def reset(token) -> None:
    _binding.reset(token)


def bound_session() -> str:
    value = _binding.get()
    return value.session_id if value else ''


def bound_identity() -> DMSession | None:
    """Return the server-created binding, not a caller-supplied identity."""
    return _binding.get()


def principal() -> str | None:
    value = _binding.get()
    if value is None:
        return None
    try:
        from core.identity.workspace_context import current_role, current_session_id, current_workspace_name
        if (not pilot_enabled() or current_session_id() != value.session_id
                or current_role() != value.role or current_workspace_name() != value.workspace
                or not validate(value)):
            return ''
        return value.principal
    except Exception:
        return ''


def validate(value: DMSession, *, conn=None) -> bool:
    try:
        from core.runtime.db_core import connect
        if (_principal_for_author(value.author_id, conn=conn) != (value.principal, value.role, value.workspace)
                or _tag(value.bot_id, value.channel_id, value.author_id, value.principal) != value.channel_binding):
            return False
        with (nullcontext(conn) if conn is not None else connect()) as db:
            row = db.execute('SELECT owner_user_id, discord_dm_binding, COALESCE(kind,\'chat\') FROM chat_sessions WHERE session_id=?', (value.session_id,)).fetchone()
        return bool(row and row[0] == value.principal and row[1] == value.channel_binding and row[2] == 'chat')
    except Exception:
        return False


def delete_owned_dm_session(session_id: str, owner: str) -> bool:
    """Delete one scoped DM only while its canonical owner stamp still matches."""
    from core.runtime.db_core import connect
    sid, uid = str(session_id or '').strip(), str(owner or '').strip()
    if not sid or not uid:
        return False
    with connect() as conn:
        row = conn.execute("SELECT 1 FROM chat_sessions WHERE session_id=? AND owner_user_id=? AND discord_dm_binding IS NOT NULL AND discord_dm_binding<>''", (sid, uid)).fetchone()
    if not row:
        # A previous attempt may already have deleted the session while a
        # durable file-cleanup job remains. The helper rechecks owner/state.
        from core.services.discord_dm_attachments import delete_session
        return delete_session(sid, uid)
    try:
        from core.services import lifecycle_hooks
        if 'SessionEnd' in lifecycle_hooks.WIRED_EVENTS and lifecycle_hooks.hooks_for('SessionEnd'):
            if lifecycle_hooks.fire('SessionEnd', {'session_id': sid}).get('action') == 'block':
                return False
    except Exception:
        pass
    from core.services.discord_dm_attachments import delete_session
    return delete_session(sid, uid)
