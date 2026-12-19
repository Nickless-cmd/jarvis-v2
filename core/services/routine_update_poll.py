"""Read only fenced routine assistant results for a verified session owner."""
from __future__ import annotations

import base64
import json
from hashlib import sha256

from fastapi import HTTPException

_MAX_LEGACY_ACCOUNTS = 128


def _legacy_key(principal: str, workspace: str, stamp: bytes) -> str:
    from core.services.encryption import decrypt
    from core.services import keyring_store
    from core.identity import users as registry
    from core.runtime.db_core import connect
    from core.runtime.config import SETTINGS_FILE
    try:
        # This lane can prove key availability only for the headless backend;
        # do not fall back to a key-creating lookup or an unverified OS store.
        if keyring_store._keyring() is not None or not stamp:
            return ''
        matching_accounts = []
        with connect() as conn:
            principal_key = keyring_store.read_existing_headless_user_key(principal, conn=conn, settings_file=SETTINGS_FILE)
            if not principal_key:
                return ''
            alias = decrypt(stamp, principal_key).decode('utf-8')
            accounts = conn.execute('SELECT user_id, discord_id_enc FROM users WHERE deleted_at IS NULL LIMIT ?',
                                    (_MAX_LEGACY_ACCOUNTS + 1,)).fetchall()
            if len(accounts) > _MAX_LEGACY_ACCOUNTS:
                return ''
            for account in accounts:
                encrypted = account[1]
                if encrypted:
                    key = keyring_store.read_existing_headless_user_key(str(account[0]), conn=conn, settings_file=SETTINGS_FILE)
                    if not key:
                        return ''
                    candidate = decrypt(bytes(encrypted), key).decode('utf-8')
                    if candidate == alias:
                        matching_accounts.append(str(account[0]))
        # The normal registry reader skips malformed rows and may create a
        # missing file. Neither behavior establishes unique identity proof.
        with registry._LOCK:
            with registry._users_file().open('rb') as source:
                raw = source.read(262145)
        if len(raw) > 262144:
            return ''
        data = json.loads(raw)
        users = data.get('users') if isinstance(data, dict) else None
        if not isinstance(users, list) or len(users) > _MAX_LEGACY_ACCOUNTS:
            return ''
        if any(not isinstance(u, dict) or not all(isinstance(u.get(k), str) and u[k].strip() for k in ('discord_id', 'name', 'workspace', 'role'))
               or u['role'].strip().lower() not in ('owner', 'member', 'partner', 'guest') for u in users):
            return ''
        matching = [u for u in users if u['role'].strip().lower() != 'owner' and u['workspace'].strip() == workspace]
        same_id = [u for u in users if u['discord_id'].strip() == alias]
        if (alias and matching_accounts == [principal]
                and len(matching) == 1 and len(same_id) == 1 and matching[0]['discord_id'].strip() == alias):
            return alias
    except Exception:
        pass
    return ''


def capture_scope_generation(session_id: str, principal: str, account_generation: int) -> int:
    """Capture the session incarnation before reading any result."""
    from core.runtime.db_core import connect
    with connect() as conn:
        row = conn.execute('''SELECT s.id FROM chat_sessions s JOIN users u ON u.user_id=s.owner_user_id
                              WHERE s.session_id=? AND u.user_id=? AND u.id=? AND u.deleted_at IS NULL''',
                           (session_id, principal, account_generation)).fetchone()
    if not row or type(row[0]) is not int or row[0] <= 0:
        raise HTTPException(status_code=403, detail='Access denied')
    return row[0]


def confirm_scope(session_id: str, principal: str, role: str, workspace: str, stamp: bytes, legacy_alias: str,
                  *, account_generation: int, session_generation: int) -> None:
    """Recheck account, routine and session after preparing the response."""
    from core.runtime.db_core import connect
    if not session_id.startswith('routine-'):
        raise HTTPException(status_code=403, detail='Access denied')
    with connect() as conn:
        row = conn.execute(
            "SELECT s.owner_user_id, COALESCE(s.kind,'chat'), u.role, u.deleted_at, r.owner_user_id, r.deleted_at, u.workspace, u.discord_id_enc, u.id, s.id "
            "FROM chat_sessions s JOIN users u ON u.user_id=s.owner_user_id "
            "JOIN routines r ON r.routine_id=? WHERE s.session_id=?",
            (session_id[len('routine-'):], session_id),
        ).fetchone()
    if not row or row[0] != principal or row[1] != 'chat' or row[2] != role or row[3] or row[4] != principal or row[5] or str(row[6] or '') != workspace or bytes(row[7] or b'') != stamp or row[8] != account_generation or row[9] != session_generation:
        raise HTTPException(status_code=403, detail='Access denied')
    if legacy_alias and _legacy_key(principal, workspace, stamp) != legacy_alias:
        raise HTTPException(status_code=403, detail='Access denied')


def _read_encrypted_content(encoded: str, key_id: str) -> str | None:
    from core.runtime.config import SETTINGS_FILE
    from core.runtime.db_core import connect
    from core.services import keyring_store
    from core.services.encryption import decrypt
    try:
        if keyring_store._keyring() is not None:
            return None
        with connect() as conn:
            key = keyring_store.read_existing_headless_user_key(key_id, conn=conn, settings_file=SETTINGS_FILE)
        if not key:
            return None
        return decrypt(base64.b64decode(encoded, validate=True), key).decode('utf-8')
    except Exception:
        return None


def read_updates(session_id: str, principal: str) -> tuple[list[dict], str, str, bytes, str]:
    from core.runtime.db_core import connect
    from core.services import chat_crypto
    from core.services.tool_client_projection import _enabled as projection_enabled

    with connect() as conn:
        conn.execute('BEGIN')
        try:
            row = conn.execute("SELECT s.owner_user_id, u.role, u.workspace, u.deleted_at, COALESCE(s.kind, 'chat'), u.discord_id_enc FROM chat_sessions s JOIN users u ON u.user_id=s.owner_user_id WHERE s.session_id=?", (session_id,)).fetchone()
            if not row or row[0] != principal or row[3] or row[4] != 'chat' or row[1] not in ('owner', 'member', 'partner', 'guest'):
                raise HTTPException(status_code=403, detail='Access denied')
            if not session_id.startswith('routine-'):
                raise HTTPException(status_code=403, detail='Access denied')
            routine = conn.execute('SELECT owner_user_id, deleted_at FROM routines WHERE routine_id=?', (session_id[len('routine-'):],)).fetchone()
            if not routine or routine[0] != principal or routine[1]:
                raise HTTPException(status_code=403, detail='Access denied')
            role, workspace, stamp = str(row[1]), str(row[2] or ''), bytes(row[5] or b'')
            rows = conn.execute(
                "SELECT m.message_id, m.content, m.created_at, m.run_id, m.workspace_name, r.routine_id "
                "FROM chat_messages m JOIN routine_runs rr ON rr.run_id=m.run_id "
                "JOIN routines r ON r.routine_id=rr.routine_id "
                "WHERE m.session_id=? AND m.user_id=? AND m.role='assistant' "
                "AND rr.owner_user_id=? AND r.owner_user_id=? AND rr.status='succeeded' AND r.deleted_at IS NULL "
                "ORDER BY m.id DESC LIMIT 100", (session_id, principal, principal, principal),
            ).fetchall()
        finally:
            conn.rollback()
    result = []
    legacy_alias = ''
    legacy_checked = False
    for message_id, content, created_at, run_id, ws, routine_id in reversed(rows):
        expected = 'message-routine-' + sha256(f'{run_id}\0assistant'.encode()).hexdigest()
        if session_id != 'routine-' + str(routine_id) or message_id != expected or str(ws or '') != workspace:
            continue
        content = str(content or '')
        if role != 'owner':
            # Canonical ciphertext binds the owner in the value. Legacy v1
            # requires a matching, unambiguous canonical-to-alias mapping.
            if content.startswith('enc:v2:' + principal + ':'):
                encoded = content[len('enc:v2:' + principal + ':'):]
                key = principal
            elif content.startswith('enc:v1:'):
                if not legacy_checked:
                    legacy_alias = _legacy_key(principal, workspace, stamp)
                    legacy_checked = True
                key = legacy_alias
                if not key:
                    continue
                encoded = content[len('enc:v1:'):]
            else:
                continue
            plaintext = _read_encrypted_content(encoded, key)
            if plaintext is None:
                continue
            content = plaintext
        elif chat_crypto.er_krypteret(content):
            continue
        # A routine's stored model result has no producer-owned field
        # classification or surface release proof. The projection pilot must
        # not expose that unclassified content through this new lane. Even
        # with the pilot off, do not release an uncertified UI block.
        if projection_enabled() or 'jarvis-ui' in content.lower():
            content = 'Rutinesvaret kan ikke vises sikkert i denne visning.'
        result.append({'id': message_id, 'role': 'assistant', 'content': content,
                       'created_at': created_at, 'run_id': run_id})
    return result, role, workspace, stamp, legacy_alias
