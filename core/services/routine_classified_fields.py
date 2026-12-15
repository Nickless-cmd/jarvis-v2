"""Experimental, revocable source references for two routine fields.

An isolated provider prototype and authenticated history/export tests consume
this contract. Active chat delivery is not connected. Every disclosure must
revalidate every source; the feature remains off pending full egress coverage.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import time
from contextlib import closing

from core.services import routine_mutation_generation as generations
from core.services import routine_pause_transaction as pause

_FIELDS = ('principal', 'workspace', 'session_id', 'session_epoch', 'authority_epoch', 'account_generation', 'routine_id', 'generation')
_STATES = frozenset({'draft', 'active', 'paused', 'stopped', 'archived'})


def _visible(conn, routine) -> bool:
    if routine['status'] not in _STATES:
        return False
    if routine['created_by'] != 'migration':
        return True
    return conn.execute("SELECT 1 FROM routine_legacy_links WHERE routine_id=? AND source_kind='autonomous_session'",
                        (routine['routine_id'],)).fetchone() is None


def _proof(key: bytes, source: dict) -> str:
    payload = json.dumps([1, *[source[field] for field in _FIELDS]],
                         ensure_ascii=True, separators=(',', ':')).encode()
    return hmac.new(key, b'jarvis:routine-classified-fields:v1\0' + payload, hashlib.sha256).hexdigest()


def _require_source_enabled(conn):
    row = conn.execute("SELECT value_json FROM runtime_state_kv WHERE key='routine_classified_source_pilot'").fetchone()
    try:
        if not row or json.loads(row[0]) is not True:
            raise ValueError('source disabled')
    except (ValueError, TypeError):
        raise PermissionError('classified source unavailable') from None


def capture(session_id: str, routine_id: str) -> dict:
    """Capture only server-derived scope and generation; no values are stored."""
    claims = pause._claims()
    if claims[1] != 'owner':
        raise PermissionError('classified source unavailable')
    with closing(pause._connect()) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        _require_source_enabled(conn)
        epoch = pause._authority(conn, claims, session_id)
        routine, key = pause._routine(conn, claims, routine_id)
        if not _visible(conn, routine):
            raise PermissionError('classified source unavailable')
        source = dict(principal=claims[0], workspace=claims[4], session_id=session_id,
                      session_epoch=epoch, authority_epoch=pause.authority_epoch.current(conn, session_id),
                      account_generation=claims[5], routine_id=routine_id,
                      generation=generations.current(conn, routine_id))
        if time.time() >= claims[3]:
            raise PermissionError('classified source unavailable')
        source['proof'] = _proof(key, source)
        return source


def _validate(source: object) -> None:
    if (not isinstance(source, dict) or set(source) != {*_FIELDS, 'proof'}
            or any(not isinstance(source[field], str) or not source[field] or len(source[field]) > 200 for field in ('principal', 'workspace', 'session_id', 'routine_id'))
            or not isinstance(source['proof'], str) or not re.fullmatch(r'[0-9a-f]{64}', source['proof'])
            or any(type(source[field]) is not int or source[field] < 1 for field in ('session_epoch', 'generation', 'account_generation'))
            or type(source['authority_epoch']) is not int or source['authority_epoch'] < 0):
        raise PermissionError('classified source unavailable')


def _checked(conn, claims, source: dict):
    _require_source_enabled(conn)
    _validate(source)
    if claims[1] != 'owner' or claims[0] != source['principal'] or claims[4] != source['workspace']:
        raise PermissionError('classified source unavailable')
    if (claims[5] != source['account_generation']
            or pause._authority(conn, claims, source['session_id']) != source['session_epoch']
            or pause.authority_epoch.current(conn, source['session_id']) != source['authority_epoch']):
        raise PermissionError('classified source unavailable')
    routine, key = pause._routine(conn, claims, source['routine_id'])
    if (not _visible(conn, routine) or generations.current(conn, source['routine_id']) != source['generation']
            or not hmac.compare_digest(source['proof'], _proof(key, source))):
        raise PermissionError('classified source unavailable')
    return routine, key


def resolve(source: object) -> dict:
    """Return only name/status after fresh identity, source and generation checks."""
    _validate(source)
    claims = pause._claims()
    from core.services.encryption import decrypt
    with closing(pause._connect()) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        routine, key = _checked(conn, claims, source)
        try:
            name = decrypt(bytes(routine['name_enc']), key).decode('utf-8')
            status = routine['status']
            if not isinstance(name, str) or not name.strip() or len(name) > 160 or status not in _STATES:
                raise ValueError('unclassified field')
        except Exception:
            raise PermissionError('classified source unavailable') from None
        if time.time() >= claims[3]:
            raise PermissionError('classified source unavailable')
        return {'name': name, 'status': status}
