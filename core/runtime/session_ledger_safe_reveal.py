"""Read scoped ledger ciphertext without creating replacement keys."""
from __future__ import annotations

import base64
import json


def reveal_stamped_event(session_id, event):
    if event.get('kind') != 'message':
        return event
    from core.runtime.config import SETTINGS_FILE
    from core.runtime.db import connect
    from core.services import chat_crypto
    from core.services.encryption import decrypt
    from core.services.keyring_store import read_existing_headless_user_key

    payload = event.get('payload') or {}
    fields = ('content', 'reasoning_content', 'content_json')
    encrypted = [field for field in fields if chat_crypto.er_krypteret(payload.get(field))]
    if not encrypted:
        return event
    owner, workspace = event.get('session_owner'), event.get('session_workspace')
    if (not isinstance(owner, str) or not owner or not isinstance(workspace, str) or not workspace
            or payload.get('user_id') != owner or payload.get('workspace_name') != workspace):
        raise RuntimeError('session key unavailable')
    try:
        with connect() as conn:
            account = conn.execute('SELECT workspace,deleted_at FROM users WHERE user_id=?', (owner,)).fetchone()
            if not account or account[0] != workspace or account[1] is not None:
                raise ValueError('account unavailable')
            key = read_existing_headless_user_key(owner, conn=conn, settings_file=SETTINGS_FILE)
        if key is None:
            raise ValueError('missing key')
        result = dict(payload)
        for field in encrypted:
            value = payload[field]
            if value.startswith('enc:v2:'):
                key_id, encoded = value[len('enc:v2:'):].split(':', 1)
                if key_id != owner:
                    raise ValueError('key owner mismatch')
            elif value.startswith('enc:v1:'):
                encoded = value[len('enc:v1:'):]
            else:
                raise ValueError('unsupported ciphertext')
            plain = decrypt(base64.b64decode(encoded, validate=True), key).decode('utf-8')
            if chat_crypto.er_krypteret(plain):
                raise ValueError('ambiguous ciphertext')
            if field == 'content_json':
                try:
                    plain = json.loads(plain)
                except (TypeError, ValueError):
                    pass
            result[field] = plain
        return {**event, 'payload': result}
    except Exception:
        raise RuntimeError('session key unavailable') from None
