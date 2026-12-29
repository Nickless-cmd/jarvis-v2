"""Originale brugerbeskeder fra én læsbar session, uden navigationscache eller modelkald."""
from __future__ import annotations

import logging

from core.services.text_clip import clip_text


def _user_turns(session_id: str, *, before: str = "", clip_limit: int | None = None) -> list[dict[str, str]]:
    """[(message_id, text)] for user-beskederne i kronologisk orden. Self-safe → [].

    Ejer-scopet (Contextual Resolution P0): kun beskeder der tilhører samtalens
    ejer-arbejdsrum. En samtale uden stempel eller en læser uden for arbejdsrummet
    får ingen turns — historikken er samtale-afledte data og må ikke lække på tværs.
    """
    try:
        from core.runtime.db_core import connect
        from core.identity.session_access import maa_laese_session
        sid = (session_id or "").strip()
        if not sid:
            return []
        if not maa_laese_session(sid):
            return []
        out: list[dict[str, str]] = []
        with connect() as conn:
            rows = conn.execute(
                "SELECT message_id, content FROM chat_messages "
                "WHERE session_id = ? AND role = 'user' ORDER BY id ASC",
                (sid,),
            )
            for row in rows:
                ref = str(row["message_id"])
                if before and ref == before:
                    break
                txt = " ".join(str(row["content"] or "").split())
                if not txt:
                    continue
                if clip_limit is not None:
                    txt = clip_text(txt, limit=clip_limit)
                out.append({"id": ref, "text": txt})
        return out
    except Exception as exc:
        logging.getLogger(__name__).debug("Session history unavailable (%s)", type(exc).__name__)
        return []


def get_context_turns(session_id: str, *, before: str = "") -> list[dict[str, str]]:
    """Stop før den aktuelle række. Ved en endnu ikke gemt tur er historikken allerede tidligere."""
    return [
        {"anchor_id": row["id"], "title": row["text"]}
        for row in _user_turns(session_id, before=before, clip_limit=60)
    ]
