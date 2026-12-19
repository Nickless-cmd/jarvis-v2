"""Process-local, bounded handoff of one native routine field source.

This is not a replay token or a client/model disclosure authority. A missing
handoff always leaves the existing neutral model projection in place.
"""
from __future__ import annotations

from collections import OrderedDict
from threading import Lock
import json
import hashlib
import hmac
import os
import re
import time
import weakref

_LOCK = Lock()
_SOURCES = OrderedDict()
_BOUND = OrderedDict()
_LIMIT = 512
_TTL = 300.0
_FINGERPRINT_KEY = os.urandom(32)


class _NativeResult(dict):
    """The native result supports a weak, occurrence-specific handoff."""


class _BoundSource:
    """Opaque identity for one occurrence; source data stays in the registry."""


def prepare_result(result: dict) -> dict:
    from core.services.flade_surface_provenance import stream_capability
    if _binding() and stream_capability.get() is not None and _enabled():
        return _NativeResult(result)
    return result


def _binding():
    from core.services.tool_execution_trace import current_execution_scope
    from core.tools.tool_scoping import current_tool_scope
    binding = current_execution_scope()
    if not binding or current_tool_scope() != 'chat':
        return None
    run, session, call, tool = binding
    if (tool != 'list_my_routines' or not re.fullmatch(r'visible-[0-9a-f]{32}', run or '')
            or not isinstance(session, str) or not session or not isinstance(call, str) or not 1 <= len(call) <= 200):
        return None
    return binding


def _enabled():
    try:
        from core.runtime.db_core import connect
        with connect() as conn:
            row = conn.execute("SELECT value_json FROM runtime_state_kv WHERE key='routine_classified_source_pilot'").fetchone()
        return bool(row and json.loads(row[0]) is True)
    except Exception:
        return False


def _fingerprint(result: object) -> bytes:
    raw = json.dumps(result, sort_keys=True, ensure_ascii=True, separators=(',', ':'), allow_nan=False).encode()
    return hmac.digest(_FINGERPRINT_KEY, raw, hashlib.sha256)


def remember(routine_id: str, result: object) -> None:
    binding = _binding()
    from core.services.flade_surface_provenance import stream_capability
    capability = stream_capability.get()
    if not binding or capability is None or not _enabled():
        return
    from core.services.routine_classified_fields import capture, resolve
    source = capture(binding[1], routine_id)
    fields = resolve(source)
    # The list and the capture use separate transactions. Never certify a
    # stale first row with a newer generation captured after a concurrent edit.
    items = result.get('items') if isinstance(result, dict) else None
    expected = {'name': ' '.join(fields['name'].split())[:160], 'status': fields['status']}
    if not isinstance(items, list) or not items or items[0] != expected:
        return
    fingerprint = _fingerprint(result)
    def clear(ref):
        with _LOCK:
            item = _SOURCES.get(binding)
            if item and item[3] is ref:
                _SOURCES.pop(binding, None)
    result_ref = weakref.ref(result, clear)
    now = time.monotonic()
    with _LOCK:
        while _SOURCES and (next(iter(_SOURCES.values()))[0] <= now or len(_SOURCES) >= _LIMIT):
            _SOURCES.popitem(last=False)
        _SOURCES[binding] = (now + _TTL, source, capability, result_ref, fingerprint)


def current_source(*, result: object) -> dict | None:
    binding = _binding()
    from core.services.flade_surface_provenance import stream_capability
    capability = stream_capability.get()
    if not binding or capability is None or not _enabled():
        return None
    with _LOCK:
        item = _SOURCES.get(binding)
        try:
            source = dict(item[1]) if (item and item[0] > time.monotonic() and item[2] is capability
                                       and item[3]() is result and item[4] == _fingerprint(result)) else None
        except (TypeError, ValueError):
            source = None
    if source:
        try:
            from core.services.routine_classified_fields import resolve
            resolve(source)
            return source
        except Exception:
            return None
    return None


def take_source(*, session_id: str, run_id: str, call_id: str, result: object) -> object | None:
    """Consume only a handoff made in this exact process-local stream."""
    from core.services.flade_surface_provenance import stream_capability
    capability = stream_capability.get()
    if capability is None or not _enabled():
        return None
    key = (run_id, session_id, call_id, 'list_my_routines')
    with _LOCK:
        item = _SOURCES.get(key)
        if not item or item[0] <= time.monotonic() or item[2] is not capability or item[3]() is not result:
            return None
        try:
            if item[4] != _fingerprint(result):
                return None
        except (TypeError, ValueError):
            return None
        _SOURCES.pop(key, None)
        source = dict(item[1])
    try:
        from core.services.routine_classified_fields import resolve
        resolve(source)
        bound = _BoundSource()
        source_bytes = json.dumps(source, sort_keys=True, ensure_ascii=True, separators=(',', ':'), allow_nan=False).encode()
        # Do not keep the bound object alive through its weakref callback.
        identity = id(bound)
        def release(ref):
            with _LOCK:
                current = _BOUND.get(identity)
                if current and current[3] is ref:
                    _BOUND.pop(identity, None)
        ref = weakref.ref(bound, release)
        with _LOCK:
            now = time.monotonic()
            while _BOUND and (next(iter(_BOUND.values()))[0] <= now or len(_BOUND) >= _LIMIT):
                _BOUND.popitem(last=False)
            _BOUND[identity] = (now + _TTL, key, capability, ref, source_bytes)
        return bound
    except Exception:
        return None


def claim_bound_source(source: object, *, session_id: str, run_id: str) -> dict:
    """Consume a proven handoff only in the same live stream capability."""
    from core.services.flade_surface_provenance import stream_capability
    capability = stream_capability.get()
    if not isinstance(source, _BoundSource) or capability is None or not _enabled():
        raise PermissionError('classified source unavailable')
    with _LOCK:
        entry = _BOUND.get(id(source))
        try:
            valid = (entry and entry[0] > time.monotonic() and entry[1][:2] == (run_id, session_id)
                     and entry[2] is capability and entry[3]() is source)
        except (TypeError, ValueError):
            valid = False
        if not valid:
            raise PermissionError('classified source unavailable')
        _BOUND.pop(id(source), None)
        return json.loads(entry[4])
