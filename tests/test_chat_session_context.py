"""Session-kontekst: tom session giver ingen beskeder."""
from core.services import chat_session_context as ctx


def test_recent_messages_for_a_blank_session_is_empty():
    assert ctx.recent_chat_session_messages("") == []
    assert ctx.recent_chat_session_messages("   ") == []
