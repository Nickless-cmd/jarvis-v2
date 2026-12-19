"""Private object-identity evidence for an authoritative terminal frame.

Wire bytes and event names never confer trust. Origin is constructed only by
an authenticated route or native run owner after verifying the producer object.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
import threading
import time


@dataclass(frozen=True, slots=True)
class _Origin:
    run: str
    session: str
    capability: object
    producer_run: str = ''


class _ProducerTerminal(str):
    pass


class _DeliveredTerminal(str):
    pass


_lock = threading.Lock()
_source: OrderedDict[int, tuple[object, _Origin, float]] = OrderedDict()
_delivered: OrderedDict[int, tuple[object, str, str, object, float]] = OrderedDict()
_detached: OrderedDict[str, tuple[_Origin, float]] = OrderedDict()
_LIMIT, _TTL = 4096, 600.0


def _put(registry, key, value, now):
    while registry and (next(iter(registry.values()))[-1] <= now or len(registry) >= _LIMIT):
        registry.popitem(last=False)
    registry[key] = value


def origin(run: str, session: str, capability: object, *, producer_run: str = '') -> _Origin:
    if (not isinstance(run, str) or not 1 <= len(run) <= 200 or run != run.strip()
            or not isinstance(session, str) or not 1 <= len(session) <= 200 or session != session.strip()
            or capability is None or not isinstance(producer_run, str) or len(producer_run) > 200):
        raise ValueError('invalid terminal origin')
    return _Origin(run, session, capability, producer_run)


def register_detached(source: _Origin) -> None:
    if not isinstance(source, _Origin) or not source.producer_run:
        raise ValueError('verified producer required')
    now = time.monotonic()
    with _lock:
        _put(_detached, source.run, (source, now + _TTL), now)


def detached_origin(run: str, session: str) -> _Origin | None:
    """Resolve only the verified producer alias belonging to this live log."""
    from core.services import run_event_log as relay
    now = time.monotonic()
    with _lock:
        candidates = [entry[0] for entry in _detached.values() if entry[1] > now and entry[0].session == session]
    for source in candidates:
        if run not in (source.run, source.producer_run):
            continue
        if relay.ramme_ejerskab(run, source.run) == relay.EJERSKAB_OWNED:
            return source
    return None


def producer_terminal(frame: str, source: _Origin, *, outcome: str) -> str:
    if (not isinstance(source, _Origin) or outcome != 'completed' or not isinstance(frame, str)
            or frame != 'event: message_stop\ndata: {"type": "message_stop"}\n\n'):
        return frame
    result = _ProducerTerminal(frame)
    now = time.monotonic()
    with _lock:
        _put(_source, id(result), (result, source, now + _TTL), now)
    return result


def transfer(frame: str, source: _Origin, producer_capability: object, subscriber_capability: object, *, destination_run: str = '') -> str:
    """Transfer only the intact producer object to one subscriber capability."""
    if (not isinstance(frame, _ProducerTerminal) or not isinstance(source, _Origin)
            or producer_capability is not source.capability or subscriber_capability is None):
        return frame
    target_run = destination_run or source.run
    if target_run != source.run and detached_origin(target_run, source.session) is not source:
        return str(frame)
    now = time.monotonic()
    with _lock:
        entry = _source.get(id(frame))
        if not entry or entry[0] is not frame or entry[1] is not source or entry[2] <= now:
            return str(frame)
        result = _DeliveredTerminal(frame)
        _put(_delivered, id(result), (result, target_run, source.session, subscriber_capability, now + _TTL), now)
    return result


def delivered(frame: object, run: str, session: str, subscriber_capability: object) -> bool:
    if not isinstance(frame, _DeliveredTerminal) or subscriber_capability is None:
        return False
    now = time.monotonic()
    with _lock:
        entry = _delivered.pop(id(frame), None)
        return bool(entry and entry[0] is frame and entry[1] == run and entry[2] == session
                    and entry[3] is subscriber_capability and entry[4] > now)
