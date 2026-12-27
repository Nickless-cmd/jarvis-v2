"""Encrypt message-derived session metadata for registered non-owner users."""
from __future__ import annotations

from core.services import chat_crypto
from core.runtime.db import connect


def encrypt_session_text(
    text: str, session_id: str, *, user_id: str = "", workspace_name: str = "",
) -> str:
    if not text or chat_crypto.er_krypteret(text) or not chat_crypto.kryptering_slaaet_til():
        return text
    member = chat_crypto.medlem_for_raekke(
        user_id=user_id, workspace_name=workspace_name,
    ) or chat_crypto.medlem_for_session(session_id)
    if member and member.startswith(chat_crypto._CANONICAL_KEY) and not chat_crypto.canonical_v2_writes_enabled():
        raise PermissionError("canonical v2 writes are disabled")
    if not member:
        from core.identity.workspace_context import current_role
        if current_role() in {"member", "partner", "guest"}:
            raise RuntimeError("authenticated member key could not be resolved")
    return chat_crypto.krypter(text, member) if member else text


def _canonical_session_key(text: str, session_id: str, *, conn=None) -> str | None:
    if not text.startswith(chat_crypto._CANONICAL_PREFIX):
        return None
    uid = text[len(chat_crypto._CANONICAL_PREFIX):].split(":", 1)[0]
    if not uid:
        return None
    def lookup(c):
        return c.execute(
            "SELECT workspace_name FROM chat_messages WHERE session_id=? AND role='user' "
            "AND user_id=? LIMIT 1", (session_id, uid),
        ).fetchone()
    if conn is not None:
        row = lookup(conn)
        return chat_crypto._verified_canonical_member(uid, str(row[0] or ""), conn=conn) if row else None
    with connect() as c:
        row = lookup(c)
        return chat_crypto._verified_canonical_member(uid, str(row[0] or ""), conn=c) if row else None


def decrypt_session_text(text: str, session_id: str) -> str:
    if not chat_crypto.er_krypteret(text):
        return text
    member = (_canonical_session_key(text, session_id) if text.startswith(chat_crypto._CANONICAL_PREFIX)
              else chat_crypto.medlem_for_session(session_id))
    if not member and not text.startswith(chat_crypto._CANONICAL_PREFIX):
        from core.identity.workspace_context import current_user_id
        uid = current_user_id() or ""
        member = chat_crypto.medlem_for_raekke(user_id=uid)
    return chat_crypto.dekrypter(text, member) if member else text


def search_member_sessions(query: str, user_id: str, limit: int) -> list[dict[str, object]]:
    """Search ciphertext-backed member sessions after an indexed user scope."""
    from core.services.chat_sessions import _make_snippet

    with connect() as conn:
        sessions = conn.execute(
            "SELECT s.session_id, s.title, s.updated_at, s.kind FROM chat_sessions s "
            "WHERE EXISTS (SELECT 1 FROM chat_messages m WHERE m.session_id=s.session_id "
            "AND m.user_id=?) ORDER BY s.updated_at DESC LIMIT 500",
            (user_id,),
        ).fetchall()
        found = []
        for session in sessions:
            sid = str(session[0])
            member = chat_crypto.medlem_for_session(sid, conn=conn)
            def readable(value: str) -> str:
                key = _canonical_session_key(value, sid, conn=conn) if value.startswith(chat_crypto._CANONICAL_PREFIX) else member
                return chat_crypto.dekrypter(value, key) if key and chat_crypto.er_krypteret(value) else value
            title = readable(str(session[1]))
            snippet = title if query.casefold() in title.casefold() else ""
            message_id = None
            if not snippet:
                rows = conn.execute(
                    "SELECT content, message_id FROM chat_messages WHERE session_id=? AND user_id=? "
                    "AND role IN ('user','assistant') ORDER BY id DESC LIMIT 10000",
                    (sid, user_id),
                )
                for row in rows:
                    content = readable(str(row[0]))
                    if query.casefold() in content.casefold():
                        message_id = row[1]
                        snippet = content
                        break
            if snippet:
                found.append({"session_id": sid, "title": title,
                              "kind": session[3] or "chat", "message_id": message_id,
                              "snippet": _make_snippet(snippet, query),
                              "updated_at": session[2]})
                if len(found) >= limit:
                    break
    return found
