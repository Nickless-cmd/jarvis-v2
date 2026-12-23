"""Bounded process-local evidence for authenticated live stream connections.

The API must authenticate and authorize the session before opening/reporting.
Only server-owned release events may be offered; client reports never bind ids.
This registry is not a cross-process router or recovery coordinator.
"""
from __future__ import annotations

import secrets
import threading
import time
from typing import Callable

from core.services.flade_render_ack_state import CapacityExceeded, RenderAckRun, RunScope, Ticket


def _same_producer_scope(wire: RunScope, producer: RunScope) -> bool:
    if wire == producer:
        return True
    if (wire.principal, wire.workspace, wire.session) != (producer.principal, producer.workspace, producer.session):
        return False
    try:
        from core.services.flade_terminal_provenance import detached_origin
        source = detached_origin(wire.run, wire.session)
        other = detached_origin(producer.run, producer.session)
        if source is not None and other is not None:
            return source is other
        return ((source is not None and source.producer_run == producer.run)
                or (other is not None and other.producer_run == wire.run))
    except Exception:  # herkomst kan ikke afgoeres (import eller opslag fejlede) — så er parterne ikke samme producer
        return False


class AckConnections:
    def __init__(self, *, clock: Callable[[], float] = time.monotonic, max_connections: int = 256):
        if type(max_connections) is not int or max_connections < 1:
            raise ValueError('invalid connection capacity')
        self._clock = clock
        self._max_connections = min(max_connections, 256)
        self._connections: dict[str, tuple[RunScope, RenderAckRun, float]] = {}
        self._recovered: dict[RunScope, float] = {}
        self._finalized: dict[RunScope, float] = {}
        self._reserved: dict[RunScope, tuple[float, str, Ticket]] = {}
        self._lock = threading.Lock()

    def _prune(self) -> None:
        now = self._clock()
        for scope, (expires, _, _) in list(self._reserved.items()):
            if now >= expires:
                del self._reserved[scope]
        for scope, expires in list(self._finalized.items()):
            if now >= expires:
                del self._finalized[scope]
        for scope, expires in list(self._recovered.items()):
            if now >= expires:
                del self._recovered[scope]
        for connection, (_, state, expires) in list(self._connections.items()):
            if now >= expires:
                state.disconnect(connection)
                state.close()
                del self._connections[connection]

    def open(self, scope: RunScope) -> str | None:
        if not isinstance(scope, RunScope):
            return None
        with self._lock:
            self._prune()
            if len(self._connections) >= self._max_connections:
                return None
            connection = secrets.token_urlsafe(24)
            self._connections[connection] = (scope, RenderAckRun(scope, enabled=True, clock=self._clock,
                                                                 max_connections=1), self._clock() + 600)
            return connection

    def offer(self, connection: str, surface_id: str, revision: int) -> Ticket | None:
        """Only a verified server-release event may supply this identity."""
        with self._lock:
            self._prune()
            entry = self._connections.get(connection)
            if entry is None:
                return None
            state = entry[1]
            try:
                state.bind_surface(surface_id, revision)
                return state.offer(surface_id, connection, deadline_seconds=2)
            except (ValueError, CapacityExceeded):  # ugyldig id eller fuld kapacitet: intet tilbud, aldrig en undtagelse ud af registret
                return None

    def record(self, scope: RunScope, connection: str, ticket: Ticket, outcome: str, *, before_publish=None) -> str:
        with self._lock:
            self._prune()
            entry = self._connections.get(connection)
            if entry is None or entry[0] != scope:
                return 'rejected'
            finalized = any(_same_producer_scope(scope, candidate) for candidate in self._finalized)
            if outcome == 'render_failed' and len(self._finalized) >= 256 and not finalized:
                return 'rejected'
            reservation = next((entry for candidate, entry in self._reserved.items() if _same_producer_scope(scope, candidate)), None)
            reserved = reservation is not None
            recovered = any(_same_producer_scope(scope, candidate) for candidate in self._recovered)
            if outcome == 'render_failed' and recovered and entry[1].status(scope, connection, ticket) != 'render_failed':
                return 'rejected'
            if outcome == 'render_failed' and reservation and (reservation[1] != connection or reservation[2] != ticket):
                return 'rejected'
            if outcome == 'render_failed' and not finalized and not reserved and not recovered and len(self._reserved) + len(self._recovered) >= 256:
                return 'rejected'
            result = entry[1].record(scope, connection, ticket, outcome, defer_failure=finalized,
                                     before_publish=before_publish)
            if outcome == 'render_failed' and result in ('accepted', 'duplicate') and not finalized and not reserved and not recovered:
                self._reserved[scope] = (self._clock() + 600, connection, ticket)
            return result

    def close(self, connection: str) -> None:
        with self._lock:
            for scope, (_, reserved_connection, _) in list(self._reserved.items()):
                if reserved_connection == connection:
                    del self._reserved[scope]
            entry = self._connections.pop(connection, None)
            if entry is not None:
                entry[1].disconnect(connection)
                entry[1].close()

    def was_recovered(self, scope: RunScope) -> bool:
        """Whether the active producer already consumed its one recovery."""
        with self._lock:
            self._prune()
            return isinstance(scope, RunScope) and any(_same_producer_scope(scope, recovered) for recovered in self._recovered)

    def observed_failure(self, scope: RunScope, surface_ids: set[str]) -> tuple[str, int] | None:
        """Read explicit failure evidence WITHOUT consuming the one recovery.

        Same evidence rules as ``consume_failure``: only a live, authenticated
        connection in this process counts. Missing, late, or cross-process
        evidence stays unknown. Reading never marks the run recovered or final,
        so the terminal delivery can still read the same outcome.
        """
        if not isinstance(scope, RunScope) or not isinstance(surface_ids, set) or not surface_ids:
            return None
        with self._lock:
            self._prune()
            for connection, (candidate, state, _) in self._connections.items():
                if not _same_producer_scope(candidate, scope):
                    continue
                found = state.failed_offer(candidate, connection, surface_ids)
                if found:
                    return found
            return None

    def confirmed_render(self, scope: RunScope, surface_ids: set[str]) -> tuple[str, int] | None:
        """Read explicit positive render evidence without consuming anything.

        Missing, late, or cross-process evidence stays unknown — never success.
        """
        if not isinstance(scope, RunScope) or not isinstance(surface_ids, set) or not surface_ids:
            return None
        with self._lock:
            self._prune()
            for connection, (candidate, state, _) in self._connections.items():
                if not _same_producer_scope(candidate, scope):
                    continue
                found = state.confirmed_offer(candidate, connection, surface_ids)
                if found:
                    return found
            return None

    def observed_outcomes(self, scope: RunScope, surface_ids: set[str]) -> dict[str, tuple[str, int]]:
        """Read per-surface outcomes without consuming anything.

        A newer revision wins over an older one, and for the same revision a
        positive report beats an earlier failure — old failure evidence must
        not overshadow a newer success. Missing or cross-process evidence is
        absent (unknown), never success.
        """
        if not isinstance(scope, RunScope) or not isinstance(surface_ids, set) or not surface_ids:
            return {}
        with self._lock:
            self._prune()
            ud: dict[str, tuple[str, int]] = {}
            positive = ("rendered", "interactive_ready")
            for connection, (candidate, state, _) in self._connections.items():
                if not _same_producer_scope(candidate, scope):
                    continue
                found = state.observed_outcomes(candidate, connection, surface_ids)
                for sid, (outcome, revision) in found.items():
                    prev = ud.get(sid)
                    if prev is None:
                        ud[sid] = (outcome, revision)
                    elif revision > prev[1]:
                        ud[sid] = (outcome, revision)
                    elif revision == prev[1] and outcome in positive and prev[0] == "render_failed":
                        ud[sid] = (outcome, revision)
            return ud

    def consume_failure(self, scope: RunScope, surface_ids: set[str], *, final: bool = False) -> str | None:
        """Claim at most one authenticated failure for this active run.

        Missing clients, dead connections and process-boundary misses are unknown.
        The caller must pass only identities created by its own producer gate.
        """
        if not isinstance(scope, RunScope) or not isinstance(surface_ids, set) or not surface_ids:
            return None
        with self._lock:
            self._prune()
            if final and scope not in self._finalized and len(self._finalized) < 256:
                self._finalized[scope] = self._clock() + 600
            reserved = [candidate for candidate in self._reserved if _same_producer_scope(candidate, scope)]
            if scope in self._recovered or len(self._recovered) >= 256:
                for candidate in reserved:
                    del self._reserved[candidate]
                return None
            for connection, (candidate, state, _) in self._connections.items():
                failed = state.failed_surface(candidate, connection, surface_ids) if _same_producer_scope(candidate, scope) else None
                if failed:
                    for candidate in reserved:
                        del self._reserved[candidate]
                    self._recovered[scope] = self._clock() + 600
                    return failed
            if final:
                for candidate in reserved:
                    del self._reserved[candidate]
            return None


connections = AckConnections()
