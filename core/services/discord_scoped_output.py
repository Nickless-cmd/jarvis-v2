"""Process-local, server-created authority for one Discord DM run.

Losing this state on restart intentionally makes old output unavailable.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from itertools import count
from threading import Lock

from core.services.discord_dm_authority import DMSession


@dataclass(eq=False)
class Ticket:
    dm: DMSession
    sequence: int
    run_id: str = ''
    terminal: bool = False


_lock = Lock()
_active: OrderedDict[str, Ticket] = OrderedDict()
_MAX_ACTIVE = 1024
_sequences = count(1)
UNAVAILABLE = 'Svaret kan endnu ikke vises sikkert i denne Discord-samtale.'


def begin(dm: DMSession) -> Ticket:
    with _lock:
        return Ticket(dm, next(_sequences))


def start(ticket: Ticket, run_id: str) -> bool:
    with _lock:
        current_ticket = _active.get(ticket.dm.session_id)
        if (ticket.run_id or not run_id
                or (current_ticket is not None and current_ticket.sequence > ticket.sequence)
                or (current_ticket is None and len(_active) >= _MAX_ACTIVE)):
            return False
        ticket.run_id = str(run_id)
        _active[ticket.dm.session_id] = ticket
        _active.move_to_end(ticket.dm.session_id)
        return True


def current(session_id: str, run_id: str) -> Ticket | None:
    with _lock:
        ticket = _active.get(session_id)
        return ticket if ticket and ticket.run_id and ticket.run_id == run_id else None


def claim_terminal(ticket: Ticket) -> bool:
    with _lock:
        if _active.get(ticket.dm.session_id) is not ticket or ticket.terminal:
            return False
        ticket.terminal = True
        return True


def valid(ticket: Ticket) -> bool:
    if not isinstance(ticket, Ticket) or not isinstance(ticket.dm, DMSession):
        return False
    with _lock:
        active = _active.get(ticket.dm.session_id) is ticket and bool(ticket.run_id)
    if not active:
        return False
    from core.services import attachment_authorization, discord_dm_authority
    verified = bool(attachment_authorization.pilot_enabled() and discord_dm_authority.pilot_enabled()
                    and discord_dm_authority.validate(ticket.dm))
    with _lock:
        return verified and _active.get(ticket.dm.session_id) is ticket


def is_scoped_session(session_id: str) -> bool:
    """Never route a stamped DM through the legacy session-only path."""
    with _lock:
        if session_id in _active:
            return True
    from core.runtime.db_core import connect
    try:
        with connect() as conn:
            columns = {row[1] for row in conn.execute('PRAGMA table_info(chat_sessions)')}
            if not columns:
                return True
            if 'discord_dm_binding' not in columns:
                return False
            row = conn.execute('SELECT discord_dm_binding FROM chat_sessions WHERE session_id=?', (session_id,)).fetchone()
        # A missing session can be a deleted scoped DM; never fall back to
        # legacy channel routing for it.
        return row is None or bool(row[0])
    except Exception:
        # A failed check cannot prove the legacy path is safe.
        return True
