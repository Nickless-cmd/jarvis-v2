"""Chat message write: validation and prepared-row insert."""
import pytest

from core.services import chat_message_write as w


def test_append_rejects_empty_session_id():
    with pytest.raises(ValueError):
        w.append_chat_message(session_id="  ", role="user", content="x")


def test_append_rejects_unknown_role():
    with pytest.raises(ValueError):
        w.append_chat_message(session_id="s1", role="nonsense", content="x")


def test_insert_prepared_legacy_row_calls_guard_and_inserts(monkeypatch):
    calls = []
    class Conn:
        def execute(self, sql, params):
            calls.append((sql, params))
    monkeypatch.setattr("core.services.projection_chat_messages.guard_direct_write",
                        lambda sid, conn=None: calls.append(("guard", sid)))
    w.insert_prepared_legacy_row(Conn(), message_id="m1", session_id="s1", role="user",
                                 content="hej", user_id="u1", workspace_name="w",
                                 reasoning_content="", content_json=None,
                                 created_at="2026-01-01", encrypted=0, run_id="r1")
    assert calls[0] == ("guard", "s1")
    assert "INSERT INTO chat_messages" in calls[1][0]
    assert calls[1][1][0] == "m1"
