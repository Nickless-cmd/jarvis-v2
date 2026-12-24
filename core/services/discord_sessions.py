"""Legacy Discord channel session lookup; retained for flag-off callers."""
from __future__ import annotations


def _get_or_create_discord_session(channel_id: int, is_dm: bool, owner_discord_id: str, author_id: str = '') -> str:
    from core.services.chat_sessions import create_chat_session, list_chat_sessions
    from core.services.session_owner import intern_ejer
    if is_dm:
        target_title = f'Discord DM — {author_id}' if author_id else 'Discord DM'
    else:
        target_title = f'Discord #{channel_id}'
    for session in list_chat_sessions():
        if session.get('title') == target_title:
            return str(session['id'])
    return str(create_chat_session(title=target_title, ejer=intern_ejer())['id'])
