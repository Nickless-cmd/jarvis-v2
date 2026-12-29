"""Bounded opening snapshots using existing notification and preference state."""
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo
import logging

from core.runtime.db_core import connect
from core.services.chat_flow_preferences import get_chat_flow_state

logger = logging.getLogger(__name__)


def _last_seen(conn, principal: str) -> datetime | None:
    row = conn.execute('SELECT presence_last_seen_at FROM chat_flow_preferences WHERE principal_id=?', (principal,)).fetchone()
    return datetime.fromisoformat(row[0]) if row and row[0] else None


def _fresh(previous: datetime | None, now: datetime) -> bool:
    return previous is not None and now - previous < timedelta(minutes=1)


def _touch_presence(conn, principal: str, now: datetime) -> None:
    previous = _last_seen(conn, principal)
    if _fresh(previous, now):
        return
    returned = bool(previous and now-previous >= timedelta(minutes=30))
    conn.execute("""UPDATE chat_flow_preferences SET presence_last_seen_at=?,
        presence_return_at=CASE WHEN ? THEN ? ELSE presence_return_at END WHERE principal_id=?""",
        (now.isoformat(),returned,now.isoformat(),principal))


def note_foreground_presence(user_id: str, *, now: datetime | None = None) -> None:
    """Ride existing device pings; one durable write/minute, no new polling."""
    if not user_id:
        return
    principal = f'user:{user_id}'
    get_chat_flow_state(principal)
    now = now or datetime.now(UTC)
    with connect() as conn:
        if _fresh(_last_seen(conn, principal), now):
            return
        conn.execute('BEGIN IMMEDIATE')
        # Recheck under the writer lock in case another device just updated it.
        _touch_presence(conn, principal, now)
        conn.commit()


def claim_opening(*, user_id: str, busy: bool = False, composing: bool = False,
                  now: datetime | None = None) -> dict:
    """One daily/meaningful-return claim across clients; no model or new task."""
    if not user_id:
        return {'shown': False, 'reason': 'unauthenticated'}
    principal = f'user:{user_id}'
    get_chat_flow_state(principal)
    now = now or datetime.now(UTC)
    with connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        _touch_presence(conn,principal,now)
        prefs = conn.execute('SELECT * FROM chat_flow_preferences WHERE principal_id=?', (principal,)).fetchone()
        reason = ''
        if not prefs['presence_enabled']:
            reason = 'disabled'
        elif busy or composing:
            reason = 'attention'
        elif conn.execute("SELECT 1 FROM visible_runs WHERE user_id=? AND status='running' AND finished_at='' LIMIT 1", (user_id,)).fetchone():
            reason = 'active_turn'
        local = now.astimezone(ZoneInfo(prefs['presence_timezone']))
        start, end = prefs['quiet_start'], prefs['quiet_end']
        quiet = (start <= local.hour < end) if start < end else (local.hour >= start or local.hour < end) if start != end else False
        if not reason and quiet:
            reason = 'quiet_hours'
        last = prefs['last_opening_at']
        same_day = False
        if not reason and last:
            previous = datetime.fromisoformat(last.replace('Z','+00:00'))
            same_day = previous.astimezone(ZoneInfo(prefs['presence_timezone'])).date() == local.date()
            returned = prefs['presence_return_at']
            meaningful_return = bool(returned and datetime.fromisoformat(returned) > previous)
            if same_day and (now-previous < timedelta(hours=4) or not meaningful_return):
                reason = 'deduplicated'
        if reason:
            conn.commit()
            return {'shown': False, 'reason': reason}
        conn.execute('UPDATE chat_flow_preferences SET last_opening_at=? WHERE principal_id=?', (now.isoformat(),principal))
        conn.commit()
    # The existing feed hydrates source records and rejects stale approvals.
    pending = None
    try:
        from core.services.notifikationer_hydrering import feed
        pending = sum(p['slags'] != 'run_done' for p in feed(user_id, er_owner=False))
    except Exception:
        logger.warning('opening notification snapshot unavailable', exc_info=True)
    hello = 'Godmorgen' if local.hour < 12 else 'God eftermiddag' if local.hour < 18 else 'God aften'
    return {'shown': True, 'greeting': 'Velkommen tilbage' if same_day else hello,
            'pending': pending, 'observed_at': now.isoformat(),
            'source': 'notifikationer_hydrering.feed',
            'resource_status': 'unknown', 'model_calls': 0}
