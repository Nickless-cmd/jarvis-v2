"""Narrow proof of an interactive owner's presence solely for PTC project reads."""
from __future__ import annotations

from contextvars import ContextVar
from functools import lru_cache
import logging
import time
from datetime import UTC, datetime


@lru_cache(maxsize=64)
def _note(reason: str, minute: int) -> None:
    logging.getLogger(__name__).info("ptc-bash-read gate=%s", reason)


def note_gate(reason: str) -> None:
    """Fixed labels only, once per reason per minute. Never cache the decision."""
    _note(reason, int(time.monotonic() // 60))


# A V2 stream advances each frame in a separate task. Generic workspace trust
# is deliberately not restored here. Only the matching native Code producer
# can request a fresh check for PTC project reads.
_v2_binding: ContextVar[tuple[str, str, str, str] | None] = ContextVar(
    "ptc_owner_code_request", default=None,
)


def capture_request(request, sid: str, actor: str, *, enabled: bool):
    from core.identity import workspace_context
    from core.services.attachment_authorization import verified_principal

    bound = None
    if (enabled and request is not None and actor and sid
            and workspace_context.current_role() == "owner"
            and workspace_context.current_user_id() == actor
            and getattr(getattr(request, "state", None), "jarvis_role", "") == "owner"):
        try:
            subject = verified_principal(request)
        except Exception:
            note_gate("bearer_unverified")
        else:
            bound = (sid, actor, subject, "")
    elif enabled:
        note_gate("request_context")
    return _v2_binding.set(bound)


def reset_request(token) -> None:
    _v2_binding.reset(token)


def bind_producer(sid: str, actor: str, producer: str) -> None:
    """Consume the request marker in the detached worker's private context."""
    pending = _v2_binding.get()
    _v2_binding.set(None)
    if pending and not pending[3] and pending[:2] == (sid, actor) and producer:
        _v2_binding.set((*pending[:3], producer))
    elif pending:
        note_gate("producer_unbound")


def _unique_link(conn, canonical: str, actor: str) -> bool:
    """Require one direct account link. Neither workspace nor a cached identity is proof."""
    from core.runtime import config
    from core.services.encryption import decrypt
    from core.services.keyring_store import read_existing_headless_user_key

    rows = conn.execute(
        "SELECT user_id, muted, deleted_at, discord_id_enc FROM users "
        "WHERE coalesce(deleted_at,'')='' OR user_id IN (?,?) LIMIT 129",
        (actor, canonical),
    ).fetchall()
    if not rows or len(rows) > 128:
        return False
    matches = []
    for uid, muted, deleted, encrypted in rows:
        if uid == actor or (uid == canonical and (muted or deleted)):
            return False
        if not encrypted:
            continue
        key = read_existing_headless_user_key(uid, conn=conn, settings_file=config.SETTINGS_FILE)
        if not key:
            return False
        external = decrypt(bytes(encrypted), key).decode("utf-8")
        if external in (canonical, actor):
            matches.append((uid, external))
    return matches == [(canonical, actor)]


def _current_session(conn, run_id: str, session_id: str, actor: str) -> str:
    """Use only the current run, explicit owner stamp and newest user metadata."""
    from core.services.chat_crypto import er_krypteret
    from core.services.chat_sessions import parse_channel_from_session_title
    from core.services.wakeup_dispatcher import _BRUGER_KARANTAENE_S

    row = conn.execute(
        """SELECT s.owner_user_id, s.title FROM visible_runs r
           JOIN chat_sessions s ON r.session_id=s.session_id
           JOIN workspace_trust w ON w.user_id=r.user_id AND w.kind=s.workspace_kind
                                 AND w.root=s.workspace_root
           WHERE r.run_id=? AND r.session_id=? AND r.user_id=? AND r.status='running'
             AND r.finished_at='' AND r.tool_scope='code' AND s.kind='code' AND s.locked=0
             AND s.workspace_kind='container' AND s.workspace_root='repo'""",
        (run_id, session_id, actor),
    ).fetchone()
    if not row or not row[0] or row[0] == actor:
        note_gate("session_row")
        return ""
    title = str(row[1] or "").strip()
    if not title or er_krypteret(title) or parse_channel_from_session_title(title)[0] in ("discord", "telegram"):
        note_gate("session_kind")
        return ""
    msg = conn.execute(
        "SELECT user_id, created_at, encrypted FROM chat_messages "
        "WHERE session_id=? AND role='user' ORDER BY id DESC LIMIT 1", (session_id,),
    ).fetchone()
    if not msg or msg[0] != actor or msg[2]:
        note_gate("user_message")
        return ""
    age = (datetime.now(UTC) - datetime.fromisoformat(msg[1])).total_seconds()
    if not 0 <= age < _BRUGER_KARANTAENE_S:
        note_gate("message_age")
        return ""
    return row[0]


def verified_code_owner(session_id: str, *, require_v2: bool = False, prompt_only: bool = False) -> bool:
    """Recheck at discovery and dispatch without setting general user presence."""
    from core.identity import users, workspace_context
    from core.runtime import db, db_agent_lease
    from core.services import autonomous_sessions, run_autonomy_context as run

    actor = workspace_context.current_user_id()
    rid = run.current_run_id()
    binding = _v2_binding.get() if require_v2 else None
    if prompt_only and binding and not rid:
        rid = binding[3]
    if not actor or not rid or not session_id:
        note_gate("missing_run_context")
        return False
    if (run.is_autonomous() or run.current_origin() not in ("", "interactive")
            or autonomous_sessions.is_system_session(session_id)):
        note_gate("non_interactive")
        return False
    if db_agent_lease.er_i_agent_koersel() or db_agent_lease.current_lease():
        note_gate("agent")
        return False
    if require_v2:
        if not binding or binding[:2] != (session_id, actor) or binding[3] != rid:
            note_gate("request_missing" if not binding else "producer_mismatch")
            return False
    principals = users.load_users()
    if ([u.discord_id for u in principals if u.role == "owner"] != [actor]
            or sum(u.discord_id == actor for u in principals) != 1):
        note_gate("registry")
        return False
    with db.connect() as conn:
        if conn.in_transaction:
            note_gate("transaction")
            return False
        conn.execute("BEGIN")
        try:
            canonical = _current_session(conn, rid, session_id, actor)
            if not canonical:
                return False
            if require_v2 and binding[2] not in (canonical, actor):
                note_gate("principal_mismatch")
                return False
            if not _unique_link(conn, canonical, actor):
                note_gate("account_link")
                return False
            return True
        finally:
            conn.rollback()
