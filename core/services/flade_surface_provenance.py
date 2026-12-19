"""Bounded process-local proof from producer gate to exact public v2 release.

This registry is not shared across processes: missing proof always means unknown.
It stores hashes and positions, never the source text or connection nonces.
"""
from __future__ import annotations

import hashlib
import re
from contextvars import ContextVar
import threading
import time
from typing import Callable

stream_capability: ContextVar[object | None] = ContextVar('flade_stream_capability', default=None)


class SurfaceProvenance:
    def __init__(self, *, clock: Callable[[], float] = time.monotonic, capacity: int = 4096, ttl: float = 600):
        self._clock = clock
        self._capacity = min(max(1, capacity), 4096)
        self._ttl = min(max(1.0, ttl), 600.0)
        self._issued: dict[tuple[str, str], tuple[bytes, float]] = {}
        self._bindings: dict[tuple[str, str], tuple[str, tuple[int, int, int, int]]] = {}
        self._wire: dict[tuple[str, str], tuple[tuple[str, str], tuple[int, int, int, int]]] = {}
        self._streams: dict[tuple[str, str], object] = {}
        self._lock = threading.Lock()

    def _prune(self):
        now = self._clock()
        for key, (_, deadline) in list(self._issued.items()):
            if now >= deadline:
                self._issued.pop(key, None)
                self._streams.pop(key, None)
                binding = self._bindings.pop(key, None)
                if binding:
                    self._wire.pop((binding[0], key[1]), None)

    def remember(self, run: str, surface: str, text: str) -> bool:
        if (not isinstance(run, str) or not run or len(run) > 200 or not isinstance(surface, str)
                or not surface or len(surface) > 200 or not isinstance(text, str) or not 0 < len(text) <= 20000):
            return False
        key = (run, surface)
        digest = hashlib.sha256(text.encode('utf-8')).digest()
        with self._lock:
            self._prune()
            old = self._issued.get(key)
            if old:
                return old[0] == digest
            if len(self._issued) >= self._capacity:
                return False
            self._issued[key] = (digest, self._clock() + self._ttl)
            capability = stream_capability.get()
            if capability is not None:
                self._streams[key] = capability
            return True

    def bind(self, producer_run: str, wire_run: str, source: str, raw: object, mapped: object) -> bool:
        if (not isinstance(producer_run, str) or not producer_run or not isinstance(wire_run, str)
                or not wire_run or len(wire_run) > 200 or not isinstance(source, str)
                or len(source) > 1_000_000 or not isinstance(raw, list) or not isinstance(mapped, list)
                or not 0 < len(raw) == len(mapped) <= 32):
            return False
        checked = []
        try:
            seen = set()
            for origin, target in zip(raw, mapped):
                sid = origin['surface_id']
                revision, start, end = origin['revision'], origin['start'], origin['end']
                idx, out_start, out_end = target['block_index'], target['start'], target['end']
                if (not isinstance(sid, str) or sid in seen or target['surface_id'] != sid
                        or type(revision) is not int or revision != 1 or target['revision'] != revision
                        or any(type(x) is not int for x in (start, end, idx, out_start, out_end))
                        or not 0 <= start < end <= len(source) or idx < 0 or not 0 <= out_start < out_end
                        or out_end - out_start != len(source[start:end].encode('utf-16-le')) // 2):
                    return False
                seen.add(sid)
                digest = hashlib.sha256(source[start:end].encode('utf-8')).digest()
                checked.append(((producer_run, sid), digest, (wire_run, (revision, idx, out_start, out_end))))
        except (KeyError, TypeError, UnicodeError):  # Ufuldstændig proveniens må kun afvises.
            return False
        with self._lock:
            self._prune()
            for key, digest, binding in checked:
                if key not in self._issued or self._issued[key][0] != digest:
                    return False
                if key in self._bindings and self._bindings[key] != binding:
                    return False
                existing = self._wire.get((binding[0], key[1]))
                if existing and existing != (key, binding[1]):
                    return False
            for key, _, binding in checked:
                self._bindings[key] = binding
                self._wire[(binding[0], key[1])] = (key, binding[1])
            return True

    def verify(self, wire_run: str, surfaces: object) -> bool:
        if not isinstance(wire_run, str) or not isinstance(surfaces, list) or not 0 < len(surfaces) <= 32:
            return False
        try:
            expected = []
            seen = set()
            for item in surfaces:
                sid = item['surface_id']
                values = (item['revision'], item['block_index'], item['start'], item['end'])
                if not isinstance(sid, str) or sid in seen or any(type(x) is not int for x in values):
                    return False
                seen.add(sid)
                expected.append((sid, values))
        except (KeyError, TypeError):  # En ukomplet klientbeskrivelse er ikke bevis.
            return False
        with self._lock:
            self._prune()
            return all((entry := self._wire.get((wire_run, sid))) is not None and entry[1] == values
                       for sid, values in expected)

    def verified_digest(self, wire_run: str, surface: object, *, producer_run: str | None = None) -> str | None:
        """Return the digest for exact coordinates and, if supplied, producer."""
        if not isinstance(wire_run, str) or not isinstance(surface, dict):
            return None
        try:
            sid = surface['surface_id']
            values = tuple(surface[key] for key in ('revision', 'block_index', 'start', 'end'))
            if not isinstance(sid, str) or any(type(value) is not int for value in values):
                return None
            with self._lock:
                self._prune()
                bound = self._wire.get((wire_run, sid))
                if not bound or bound[1] != values or (producer_run is not None and bound[0][0] != producer_run):
                    return None
                issued = self._issued.get(bound[0])
                return issued[0].hex() if issued else None
        except (KeyError, TypeError):  # Ukendte koordinater må aldrig give et digest.
            return None

    def locate(self, wire_run: str, surface_id: str, revision: int) -> dict | None:
        """Resolve one already-bound identity to its exact public coordinates."""
        if (not isinstance(wire_run, str) or not wire_run or not isinstance(surface_id, str)
                or not surface_id or type(revision) is not int or revision < 1):
            return None
        with self._lock:
            self._prune()
            entry = self._wire.get((wire_run, surface_id))
            if entry is None or entry[1][0] != revision:
                return None
            _, block_index, start, end = entry[1]
            return {'surface_id': surface_id, 'revision': revision,
                    'block_index': block_index, 'start': start, 'end': end}

    def public_identities(self, wire_run: str) -> list[dict]:
        """Return only previously bound identities for an authorized run."""
        with self._lock:
            self._prune()
            return [
                {'surface_id': sid, 'revision': values[0]}
                for (run, sid), (_, values) in self._wire.items()
                if run == wire_run and re.fullmatch(r'[A-Za-z0-9_-]{32}', sid)
            ]

    def verify_stream(self, wire_run: str, surfaces: object, capability: object) -> bool:
        if capability is None or not self.verify(wire_run, surfaces):
            return False
        with self._lock:
            self._prune()
            return all((entry := self._wire.get((wire_run, item['surface_id']))) is not None
                       and entry[1] == (item['revision'], item['block_index'], item['start'], item['end'])
                       and self._streams.get(entry[0]) is capability for item in surfaces)


provenance = SurfaceProvenance()
