"""Bounded, process-local state for the default-off client render pilot.

Authenticated API connections use it for short-lived tickets. Active recovery
can consume explicit failure evidence only when the producer and subscriber
share this process; missing or cross-process evidence remains unknown. A report
is a client claim, not proof of DOM contents or a backend action.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
import secrets
import threading
import time
from typing import Callable, Literal

_STATE_KEY = "flade_render_ack_pilot"
_MAX_DEADLINE_SECONDS = 2.0
_OUTCOMES = frozenset({"rendered", "interactive_ready", "render_failed"})


def _read_flag() -> object | None:
    from core.services.flade_ui_kill_switch import is_active
    if is_active():
        return False
    from core.runtime.db import get_runtime_state_value

    return get_runtime_state_value(_STATE_KEY)


def enabled() -> bool:
    """Offer ACK only when login can issue the generation claim ACK requires."""
    try:
        value = _read_flag()
        if value is None or str(value).strip().lower() not in {"on", "1", "true", "yes"}:
            return False
        from core.services.canonical_token_authority import writer_enabled

        from core.services.flade_render_login import selection
        return writer_enabled() or selection() is not None
    except Exception:  # flag-filen kan ikke læses: piloten er slukket, aldrig tændt ved en fejl
        return False


def _identifier(value: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 200 or value != value.strip():
        raise ValueError("a non-empty bounded identifier is required")
    return value


def canonical_principal(raw: str) -> str:
    """Kanonisk ``users.user_id`` for et eksternt identitetstoken (fx Discord-id).

    ``RunScope.principal`` skal være det kanoniske id: ``chat_sessions.
    owner_user_id`` er migreret til ``users.user_id``, og ``capture_generation``
    + ``record_scoped`` joiner på det. Et token der ikke kan henføres til én
    aktiv konto giver ``""`` (fail-closed) — så afviser kæden selv.
    """
    token = str(raw or "").strip()
    if not token or len(token) > 200:
        return ""
    try:
        from core.services.routine_migration import resolve_canonical_identity

        kanonisk = resolve_canonical_identity(token)
    except Exception:  # opslag utilgængeligt → ingen principal, aldrig et gæt
        return ""
    return str(kanonisk or "").strip() if isinstance(kanonisk, str) else ""


@dataclass(frozen=True, slots=True)
class RunScope:
    principal: str
    workspace: str
    session: str
    run: str

    def __post_init__(self) -> None:
        for value in (self.principal, self.workspace, self.session, self.run):
            _identifier(value)


@dataclass(frozen=True, slots=True)
class Ticket:
    surface_id: str
    revision: int
    nonce: str = field(repr=False)


class CapacityExceeded(RuntimeError):
    """A per-run memory bound would be exceeded."""


class RenderAckRun:
    """Run-owned evidence; closing a run permanently rejects further reports.

    No waiting, repair, persistence, SSE, or model invocation happens here.
    The owner must use a monotonic clock and discard the object after the run.
    """

    def __init__(self, scope: RunScope, *, enabled: bool, clock: Callable[[], float] = time.monotonic,
                 max_surfaces: int = 32, max_connections: int = 8) -> None:
        if not isinstance(scope, RunScope) or max_surfaces < 1 or max_connections < 1:
            raise ValueError("invalid scope or capacity")
        self._scope = scope
        self._enabled = enabled is True
        self._clock = clock
        self._max_surfaces = min(max_surfaces, 32)
        self._max_connections = min(max_connections, 8)
        self._surfaces: dict[str, dict] = {}
        self._connections: set[str] = set()
        self._disconnected: set[str] = set()
        self._closed = False
        self._lock = threading.Lock()

    def create_surface(self) -> str | None:
        with self._lock:
            if not self._enabled or self._closed:
                return None
            if len(self._surfaces) >= self._max_surfaces:
                raise CapacityExceeded("surface capacity reached")
            surface_id = secrets.token_urlsafe(24)
            self._surfaces[surface_id] = {"revision": 1, "offers": {}}
            return surface_id

    def bind_surface(self, surface_id: str, revision: int) -> bool:
        """Bind a server-verified release, never an id from a client report."""
        _identifier(surface_id)
        if type(revision) is not int or revision != 1:
            raise ValueError("unsupported initial surface revision")
        with self._lock:
            if not self._enabled or self._closed:
                raise ValueError("run unavailable")
            existing = self._surfaces.get(surface_id)
            if existing is not None:
                if existing["revision"] != revision:
                    raise ValueError("surface revision mismatch")
                return False
            if len(self._surfaces) >= self._max_surfaces:
                raise CapacityExceeded("surface capacity reached")
            self._surfaces[surface_id] = {"revision": revision, "offers": {}}
            return True

    def revise(self, surface_id: str) -> int:
        with self._lock:
            if not self._enabled or self._closed or surface_id not in self._surfaces:
                raise ValueError("surface unavailable")
            surface = self._surfaces[surface_id]
            surface["revision"] += 1
            surface["offers"].clear()
            return surface["revision"]

    def offer(self, surface_id: str, connection_id: str, *, deadline_seconds: float) -> Ticket:
        _identifier(connection_id)
        if not isinstance(deadline_seconds, (int, float)) or isinstance(deadline_seconds, bool) or not math.isfinite(deadline_seconds) or not 0 < deadline_seconds <= _MAX_DEADLINE_SECONDS:
            raise ValueError("deadline must be between zero and two seconds")
        with self._lock:
            if not self._enabled or self._closed or surface_id not in self._surfaces:
                raise ValueError("surface unavailable")
            if connection_id in self._disconnected:
                raise ValueError("connection is closed")
            if connection_id not in self._connections and len(self._connections) >= self._max_connections:
                raise CapacityExceeded("connection capacity reached")
            surface = self._surfaces[surface_id]
            offers = surface["offers"]
            if connection_id in offers:
                return offers[connection_id]["ticket"]  # never extends a deadline
            if len(offers) >= self._max_connections:
                raise CapacityExceeded("connection capacity reached")
            ticket = Ticket(surface_id, surface["revision"], secrets.token_urlsafe(32))
            self._connections.add(connection_id)
            offers[connection_id] = {"ticket": ticket, "deadline": self._clock() + deadline_seconds,
                                     "status": "server_accepted"}
            return ticket

    def _find(self, scope: RunScope, connection_id: str, ticket: Ticket) -> dict | None:
        if scope != self._scope or not isinstance(ticket, Ticket) or not isinstance(connection_id, str):
            return None
        if not isinstance(ticket.surface_id, str) or not isinstance(ticket.nonce, str) or type(ticket.revision) is not int:
            return None
        if len(ticket.surface_id) > 200 or len(ticket.nonce) > 200 or not ticket.nonce.isascii():
            return None
        surface = self._surfaces.get(ticket.surface_id)
        offer = surface["offers"].get(connection_id) if surface else None
        if not offer or ticket.revision != surface["revision"]:
            return None
        if not secrets.compare_digest(ticket.nonce, offer["ticket"].nonce):
            return None
        return offer

    def record(self, scope: RunScope, connection_id: str, ticket: Ticket,
               outcome: Literal["rendered", "interactive_ready", "render_failed"], *, defer_failure: bool = False,
               before_publish=None) -> str:
        with self._lock:
            offer = self._find(scope, connection_id, ticket)
            if not self._enabled or offer is None or not isinstance(outcome, str) or outcome not in _OUTCOMES:
                return "rejected"
            if self._closed:
                return "closed"
            if self._clock() >= offer["deadline"]:
                return "expired"
            previous = offer["status"]
            if defer_failure and outcome == 'render_failed' and previous != 'render_failed':
                return 'pending_terminal'
            if previous == outcome:
                if before_publish is not None:
                    before_publish()
                return "duplicate"
            if previous == "render_failed" or (previous == "interactive_ready" and outcome != "render_failed"):
                return "rejected"
            if previous == "server_accepted" and outcome == "interactive_ready":
                return "rejected"
            if before_publish is not None:
                before_publish()
            offer["status"] = outcome
            return "accepted"

    def status(self, scope: RunScope, connection_id: str, ticket: Ticket) -> str:
        """Return closed for an authenticated ticket once terminal; no reopening."""
        with self._lock:
            offer = self._find(scope, connection_id, ticket)
            if not self._enabled or offer is None:
                return "rejected"
            if self._closed:
                return "closed"
            if offer["status"] == "server_accepted" and self._clock() >= offer["deadline"]:
                return "ack_timeout"
            return offer["status"]

    def failed_offer(self, scope: RunScope, connection_id: str,
                     surface_ids: set[str]) -> tuple[str, int] | None:
        """Read explicit failure evidence WITHOUT consuming it.

        Evidence only for a live connection and producer-owned identities; a
        missing, closed, or foreign connection stays unknown. Reading never
        marks the run as recovered or final.
        """
        with self._lock:
            if not self._enabled or self._closed or scope != self._scope or connection_id in self._disconnected:
                return None
            # Iterate this connection's bounded offers, not the potentially
            # much larger producer set accumulated across follow-up rounds.
            for sid in sorted(self._surfaces):
                if sid not in surface_ids:
                    continue
                surface = self._surfaces.get(sid)
                offer = surface['offers'].get(connection_id) if surface else None
                if offer is not None and offer['status'] == 'render_failed':
                    return sid, surface['revision']
            return None

    def confirmed_offer(self, scope: RunScope, connection_id: str,
                        surface_ids: set[str]) -> tuple[str, int] | None:
        """Read explicit positive render evidence WITHOUT consuming anything.

        Only a live connection in this process and producer-owned identities
        count. A missing, late, or cross-process report is unknown, never
        success.
        """
        with self._lock:
            if not self._enabled or self._closed or scope != self._scope or connection_id in self._disconnected:
                return None
            for sid in sorted(self._surfaces):
                if sid not in surface_ids:
                    continue
                surface = self._surfaces.get(sid)
                offer = surface['offers'].get(connection_id) if surface else None
                if offer is not None and offer['status'] in ('rendered', 'interactive_ready'):
                    return sid, surface['revision']
            return None

    def observed_outcomes(self, scope: RunScope, connection_id: str,
                          surface_ids: set[str]) -> dict[str, tuple[str, int]]:
        """Per-flade udfald uden at forbruge noget. Kun eksplicit klient-evidens."""
        with self._lock:
            if not self._enabled or self._closed or scope != self._scope or connection_id in self._disconnected:
                return {}
            ud: dict[str, tuple[str, int]] = {}
            for sid in sorted(self._surfaces):
                if sid not in surface_ids:
                    continue
                surface = self._surfaces[sid]
                offer = surface["offers"].get(connection_id)
                if offer is not None and offer["status"] in ("rendered", "interactive_ready", "render_failed"):
                    ud[sid] = (offer["status"], surface["revision"])
            return ud

    def failed_surface(self, scope: RunScope, connection_id: str, surface_ids: set[str]) -> str | None:
        """Evidence only for a live connection and producer-owned identities."""
        found = self.failed_offer(scope, connection_id, surface_ids)
        return found[0] if found else None

    def close(self) -> None:
        with self._lock:
            self._closed = True

    def disconnect(self, connection_id: str) -> None:
        """Revoke a known connection without allowing its identity to be reused."""
        with self._lock:
            if connection_id not in self._connections:
                return
            self._disconnected.add(connection_id)
            for surface in self._surfaces.values():
                surface["offers"].pop(connection_id, None)
