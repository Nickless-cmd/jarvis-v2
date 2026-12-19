"""Owner-scoped native card evidence, bound to the session instance.

Only registered native handlers may call ``remember_native`` from their actual
execution binding. The bounded in-process handoff holds classified text only.
Persistent cards carry a MAC derived from the existing per-user key, so old or
foreign frames cannot promote arbitrary tool results to presentation data.
"""
from __future__ import annotations

from collections import OrderedDict
import hashlib
import hmac
import json
import re
import threading
import time
import uuid

_lock = threading.Lock()
_pending: OrderedDict[tuple[str, str, str, str], tuple[float, dict]] = OrderedDict()
_grants: OrderedDict[str, tuple[float, object]] = OrderedDict()
_LIMIT, _TTL = 1024, 600.0


def _scope(session_id: str):
    from core.identity.workspace_context import current_user_id, current_workspace_name
    from core.runtime import config
    from core.runtime.db_core import connect
    from core.services.attachment_authorization import current_verified_principal, require_session_owner
    from core.services.keyring_store import read_existing_headless_user_key

    try:
        principal = current_verified_principal()
        workspace = str(current_workspace_name() or '')
        if not principal or principal != current_user_id() or not workspace:
            return None
        require_session_owner(session_id, principal)
        with connect() as conn:
            row = conn.execute('SELECT id FROM chat_sessions WHERE session_id=?', (session_id,)).fetchone()
            key = read_existing_headless_user_key(principal, conn=conn, settings_file=config.SETTINGS_FILE)
        if not row or not isinstance(key, bytes) or len(key) != 32:
            return None
        return principal, workspace, int(row[0]), hmac.digest(key, b'jarvis:registered-tool-card:v1', 'sha256')
    except Exception:  # noqa: BLE001 — fail-closed: enhver fejl i principal/ejer/ngøgle giver «intet kort», aldrig en undtagelse ud i værktøjskørslen
        return None


def _encoded(card: dict, scope: tuple) -> bytes:
    principal, workspace, epoch, _ = scope
    fields = [principal, workspace, epoch, card['session_id'], card['run_id'], card['id'],
              card['tool'], card['text'], card.get('schema')]
    return json.dumps(fields, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def remember_native(tool: str, raw: object) -> None:
    from core.services.flade_ui_kill_switch import is_active as _ui_kill_active
    from core.services.tool_execution_trace import current_execution_scope
    from core.services.tool_presentation_registry import REFUSAL, descriptor, is_trivial, project, schema_hash
    from core.services.tool_client_projection import _enabled
    from core.tools.tool_scoping import current_tool_scope

    bound = current_execution_scope()
    declared = descriptor(tool)
    if (not _enabled() or _ui_kill_active() or not bound or current_tool_scope() not in {'chat', 'code'}
            or declared is None or not declared.label):
        return
    run, session_id, call_id, actual_tool = bound
    if (actual_tool != tool or not call_id or len(call_id) > 200
            or not re.fullmatch(r'visible-[0-9a-f]{32}', run or '')):
        return
    scope = _scope(session_id)
    if not scope or not isinstance(raw, dict) or raw.get('status') != 'ok':
        return
    if is_trivial(tool, raw):
        return  # række 06: tomt/trivielt resultat → intet kort, tekstsvaret står alene
    text = project(tool, raw, principal=scope[0])
    if text is None or text == REFUSAL:
        return
    card = {'type': 'registered_tool_card', 'version': declared.version, 'schema': schema_hash(declared),
            'id': uuid.uuid4().hex, 'session_id': session_id, 'run_id': run, 'tool': tool, 'text': text}
    card['proof'] = hmac.new(scope[3], _encoded(card, scope), hashlib.sha256).hexdigest()
    from core.services.flade_surface_provenance import stream_capability
    capability = stream_capability.get()
    now = time.monotonic()
    with _lock:
        while _pending and (next(iter(_pending.values()))[0] <= now or len(_pending) >= _LIMIT):
            _pending.popitem(last=False)
        _pending[(scope[0], session_id, run, call_id)] = (now + _TTL, card)
        while _grants and (next(iter(_grants.values()))[0] <= now or len(_grants) >= _LIMIT):
            _grants.popitem(last=False)
        if capability is not None:
            _grants[card['id']] = (now + _TTL, capability)


def lookup_native(*, session_id: str, run_id: str, call_id: str) -> dict | None:
    scope = _scope(session_id)
    if not scope:
        return None
    with _lock:
        item = _pending.get((scope[0], session_id, run_id, call_id))
        card = dict(item[1]) if item and item[0] > time.monotonic() else None
    return card if card and verify_card(card, session_id=session_id) else None


def verify_card(card: object, *, session_id: str) -> bool:
    if not isinstance(card, dict) or set(card) != {'type', 'version', 'schema', 'id', 'session_id', 'run_id', 'tool', 'text', 'proof'}:
        return False
    from core.services.tool_presentation_registry import descriptor, schema_hash

    declared = descriptor(card['tool'])
    if (card['type'] != 'registered_tool_card' or declared is None
            or card['schema'] != schema_hash(declared)
            or type(card['version']) is not int or card['version'] != declared.version
            or card['session_id'] != session_id
            or not isinstance(card['id'], str) or not re.fullmatch(r'[0-9a-f]{32}', card['id'])
            or not isinstance(card['run_id'], str) or not re.fullmatch(r'visible-[0-9a-f]{32}', card['run_id'])
            or not isinstance(card['text'], str) or len(card['text']) > 4000
            or not isinstance(card['proof'], str) or not re.fullmatch(r'[0-9a-f]{64}', card['proof'])):
        return False
    scope = _scope(session_id)
    if not scope:
        return False
    expected = hmac.new(scope[3], _encoded(card, scope), hashlib.sha256).hexdigest()
    return hmac.compare_digest(card['proof'], expected)


def seal_delivery(card: object, *, index: int, run_id: str) -> dict | None:
    if (type(index) is not int or not 0 <= index < 1000000 or not isinstance(card, dict)
            or card.get('run_id') != run_id or not verify_card(card, session_id=card.get('session_id', ''))):
        return None
    scope = _scope(card['session_id'])
    if not scope:
        return None
    from core.services.flade_surface_provenance import stream_capability
    capability = stream_capability.get()
    with _lock:
        grant = _grants.get(card['id'])
        if not grant or grant[0] <= time.monotonic() or capability is None or grant[1] is not capability:
            return None
        _grants.pop(card['id'], None)
    data = f"delivery:v1:{index}:{card['proof']}".encode('ascii')
    signature = hmac.new(scope[3], data, hashlib.sha256).hexdigest()
    return {'card': card, 'index': index, 'proof': signature}


def verify_delivery(value: object, *, session_id: str, run_id: str) -> bool:
    if not isinstance(value, dict) or set(value) != {'card', 'index', 'proof'}:
        return False
    index, card, proof = value['index'], value['card'], value['proof']
    if (type(index) is not int or not 0 <= index < 1000000 or not isinstance(card, dict)
            or card.get('run_id') != run_id or not isinstance(proof, str)
            or not re.fullmatch(r'[0-9a-f]{64}', proof) or not verify_card(card, session_id=session_id)):
        return False
    scope = _scope(session_id)
    if not scope:
        return False
    expected = hmac.new(scope[3], f"delivery:v1:{index}:{card['proof']}".encode('ascii'), hashlib.sha256).hexdigest()
    return hmac.compare_digest(proof, expected)
