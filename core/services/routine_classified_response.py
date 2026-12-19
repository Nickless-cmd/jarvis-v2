"""Experimental response envelope; history/export reauthorize existing envelopes.

No active chat producer persists or streams this experimental model output.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from contextlib import closing

from core.services import routine_classified_fields as fields
from core.services import routine_pause_transaction as pause
from core.services.encryption import decrypt, encrypt

PREFIX = 'routine-response-v1:'
_LIMIT = 16_000


def _key(owner_key: bytes) -> bytes:
    return hmac.digest(owner_key, b'jarvis:routine-classified-response:v1', hashlib.sha256)


def seal(source: dict, text: str) -> str:
    if not isinstance(text, str) or not text or len(text.encode('utf-8')) > _LIMIT:
        raise PermissionError('classified response unavailable')
    claims = pause._claims()
    with closing(pause._connect()) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        _, owner_key = fields._checked(conn, claims, source)
        payload = json.dumps({'version': 1, 'source': source, 'text': text},
                             ensure_ascii=True, separators=(',', ':')).encode()
        result = PREFIX + base64.urlsafe_b64encode(encrypt(payload, _key(owner_key))).decode('ascii')
        if time.time() >= claims[3]:
            raise PermissionError('classified response unavailable')
        return result


def read(envelope: str, *, session_id: str) -> str:
    if (not isinstance(envelope, str) or not envelope.startswith(PREFIX)
            or len(envelope) > 80_000 or not isinstance(session_id, str) or not session_id):
        raise PermissionError('classified response unavailable')
    claims = pause._claims()
    from core.runtime import config
    from core.services import keyring_store
    try:
        with closing(pause._connect()) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            if keyring_store._keyring() is not None:
                raise ValueError('headless key required')
            key = keyring_store.read_existing_headless_user_key(claims[0], conn=conn, settings_file=config.SETTINGS_FILE)
            if not isinstance(key, bytes) or len(key) != 32:
                raise ValueError('key unavailable')
            raw = base64.b64decode(envelope[len(PREFIX):], altchars=b'-_', validate=True)
            payload = json.loads(decrypt(raw, _key(key)))
            if (not isinstance(payload, dict) or set(payload) != {'version', 'source', 'text'}
                    or type(payload['version']) is not int or payload['version'] != 1
                    or not isinstance(payload['source'], dict) or payload['source'].get('session_id') != session_id
                    or not isinstance(payload['text'], str) or not payload['text']
                    or len(payload['text'].encode('utf-8')) > _LIMIT):
                raise ValueError('invalid envelope')
            fields._checked(conn, claims, payload['source'])
            if time.time() >= claims[3]:
                raise ValueError('credential expired')
            return payload['text']
    except Exception:
        raise PermissionError('classified response unavailable') from None
