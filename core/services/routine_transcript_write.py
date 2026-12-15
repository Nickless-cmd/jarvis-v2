"""Fenced routine transcript preparation and connection-owned publication."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from typing import Any

from core.services import chat_crypto


@dataclass
class PreparedRoutineTranscript:
    run_id: str
    holder: str
    generation: int
    session_id: str
    owner: str
    role: str
    workspace: str
    discord_stamp: bytes
    member: str | None
    instruction: str
    result: str
    timestamp: str
    events: list[dict[str, Any]]
    keys: dict[str, bytes]
    members: list[str]
    prepared_contents: list[str]
    handle: Any
    written: bool = False
    ledger_written: int = 0
    ledger_seq: int = 0
    mode: str = ""

    def write(self, conn) -> None:
        """Validate both leases and the owner inside the success transaction."""
        from core.runtime.db_session_ledger import append_prepared_events, storage_mode
        from core.services.routine_attachment_authority import _claim
        from core.services.routine_session import routine_session_id
        from core.services.chat_message_write import insert_prepared_legacy_row

        owner, routine_id = _claim(conn, self.run_id, self.holder, self.generation)
        account = conn.execute('SELECT role, workspace, deleted_at, discord_id_enc FROM users WHERE user_id=?', (owner,)).fetchone()
        session = conn.execute('SELECT owner_user_id FROM chat_sessions WHERE session_id=?', (self.session_id,)).fetchone()
        if (owner != self.owner or routine_session_id(routine_id) != self.session_id
                or not account or account[2] or str(account[0]) != self.role or str(account[1]) != self.workspace
                or bytes(account[3] or b'') != self.discord_stamp
                or not session or str(session[0] or '') != owner):
            raise ValueError('routine transcript ownership changed')
        current = chat_crypto.medlem_for_raekke(user_id=owner, workspace_name=self.workspace, conn=conn)
        if current != self.member:
            raise ValueError('routine transcript encryption identity changed')
        self.mode = storage_mode(self.session_id, conn=conn)
        for event in self.events:
            event_id = event['event_id']
            if conn.execute('SELECT 1 FROM chat_messages WHERE message_id=?', (event_id,)).fetchone():
                raise ValueError('routine transcript id collision')
            if conn.execute('SELECT 1 FROM session_events WHERE session_id=? AND event_id=?',
                            (self.session_id, event_id)).fetchone():
                raise ValueError('routine transcript event collision')
        if self.mode != 'ledger' and self.member is None and conn.execute(
            "SELECT 1 FROM chat_messages WHERE session_id=? AND role='assistant' AND content=? LIMIT 1",
            (self.session_id, self.result),
        ).fetchone():
            return
        # Validate the held session lease even where chat_messages is canonical.
        ledger_events = self.events if self.mode in {'ledger', 'shadow'} else []
        result = append_prepared_events(
            conn, self.session_id, owner=self.handle.owner, token=self.handle.token,
            events=ledger_events, keys=self.keys,
            members=self.members if ledger_events else [],
        )
        self.ledger_written, self.ledger_seq = result['written'], result['seq']
        if self.mode != 'ledger':
            # Encrypted messages are fenced by stable message ids for this run.
            for event, content in zip(self.events, self.prepared_contents):
                payload = event['payload']
                insert_prepared_legacy_row(
                    conn, message_id=event['event_id'], session_id=self.session_id,
                    role=payload['role'], content=content, user_id=owner, workspace_name=self.workspace,
                    reasoning_content='', content_json=None, created_at=self.timestamp,
                    encrypted=int(self.member is not None), run_id=self.run_id,
                )
            conn.execute('UPDATE chat_sessions SET updated_at=? WHERE session_id=?', (self.timestamp, self.session_id))
        self.written = bool(self.events)

    def finish(self) -> None:
        if self.written and self.mode == 'ledger':
            # Both operations are notifications of an already committed batch.
            # Keep failures independent and never log exception payloads.
            import logging
            log = logging.getLogger(__name__)
            try:
                from core.eventbus.bus import event_bus
                if self.ledger_written:
                    event_bus.publish('session.ledger.appended', {
                        'session_id': self.session_id, 'written': self.ledger_written,
                        'seq': self.ledger_seq,
                    })
            except Exception as exc:
                log.warning('routine ledger notification failed: %s', type(exc).__name__)
            try:
                from core.services.projection_chat_messages import register
                from core.services.projection_runtime import registered, run_for_session
                if 'chat_messages' not in registered():
                    register()
                run_for_session(self.session_id)
            except Exception as exc:
                log.warning('routine ledger projection failed: %s', type(exc).__name__)

    def close(self) -> None:
        self.handle.close()


def prepare(run_id: str, holder: str, generation: int, session_id: str,
            instruction: str, result: str) -> PreparedRoutineTranscript:
    """Prepare keys and session lease without nesting a connection in a transaction."""
    from core.identity.user_db import get_user
    from core.runtime.db_core import connect
    from core.runtime.session_handle import open_for_write
    from core.runtime.session_ledger_crypto import prepare_event_keys
    from core.services.routine_attachment_authority import _claim
    from core.services.routine_session import _tom_tekst, routine_session_id

    with connect() as conn:
        owner, routine_id = _claim(conn, run_id, holder, generation)
        row = conn.execute('SELECT owner_user_id FROM chat_sessions WHERE session_id=?', (session_id,)).fetchone()
        account = conn.execute('SELECT discord_id_enc FROM users WHERE user_id=?', (owner,)).fetchone()
    if not account:
        raise ValueError('routine account unavailable')
    discord_stamp = bytes(account[0] or b'')
    if session_id != routine_session_id(routine_id) or not row or str(row[0] or '') != owner:
        raise ValueError('routine transcript session unverified')
    user = get_user(owner)
    if not user or user.get('deleted_at'):
        raise ValueError('routine transcript account unavailable')
    role, workspace = str(user.get('role') or ''), str(user.get('workspace') or '')
    with connect() as conn:
        current = conn.execute('SELECT discord_id_enc FROM users WHERE user_id=?', (owner,)).fetchone()
    if not current or bytes(current[0] or b'') != discord_stamp:
        raise ValueError('routine account changed during preparation')
    member = chat_crypto.medlem_for_raekke(user_id=owner, workspace_name=workspace)
    if role == 'owner':
        if member is not None:
            raise ValueError('routine owner encryption identity ambiguous')
    elif role in {'member', 'partner', 'guest'}:
        if member != 'canonical:' + owner and (not member or member != str(user.get('discord_id') or '')):
            raise ValueError('routine member encryption identity unverified')
    else:
        raise ValueError('routine account role unverified')
    text = str(result or '').strip() or _tom_tekst('succeeded')
    entries = [('user', str(instruction or '').strip()), ('assistant', text)]
    entries = [(r, t) for r, t in entries if t]
    ts = datetime.now(UTC).isoformat()
    events = []
    for r, t in entries:
        mid = 'message-routine-' + sha256(f'{run_id}\0{r}'.encode()).hexdigest()
        events.append({'event_id': mid, 'kind': 'message', 'payload': {
            'message_id': mid, 'role': r, 'content': t, 'created_at': ts,
            'user_id': owner, 'workspace_name': workspace, 'run_id': run_id,
        }})
    prepared_contents = [chat_crypto.krypter(t, member) if member else t for _, t in entries]
    keys, members = prepare_event_keys(session_id, events)
    handle = open_for_write(session_id, owner=f'routine:{run_id}')
    if not handle.writable:
        handle.close()
        raise ValueError('routine transcript session lease unavailable')
    return PreparedRoutineTranscript(run_id, holder, generation, session_id, owner, role, workspace,
                                     discord_stamp, member, str(instruction or ''), text, ts, events, keys, members,
                                     prepared_contents, handle)
