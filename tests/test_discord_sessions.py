"""Legacy Discord channel session lookup: find by title, else create."""
from core.services import discord_sessions


def test_dm_with_author_uses_author_title(monkeypatch):
    seen = {}
    monkeypatch.setattr("core.services.chat_sessions.list_chat_sessions", lambda: [])
    def fake_create(*, title):
        seen["title"] = title
        return {"id": "s-new"}
    monkeypatch.setattr("core.services.chat_sessions.create_chat_session", fake_create)
    assert discord_sessions._get_or_create_discord_session(1, True, "owner", "auth-9") == "s-new"
    assert seen["title"] == "Discord DM — auth-9"


def test_dm_without_author_falls_back_to_plain_title(monkeypatch):
    seen = {}
    monkeypatch.setattr("core.services.chat_sessions.list_chat_sessions", lambda: [])
    monkeypatch.setattr("core.services.chat_sessions.create_chat_session",
                        lambda *, title: seen.setdefault("title", title) and {"id": "s2"})
    discord_sessions._get_or_create_discord_session(1, True, "owner", "")
    assert seen["title"] == "Discord DM"


def test_channel_title_uses_channel_id(monkeypatch):
    seen = {}
    monkeypatch.setattr("core.services.chat_sessions.list_chat_sessions", lambda: [])
    monkeypatch.setattr("core.services.chat_sessions.create_chat_session",
                        lambda *, title: seen.setdefault("title", title) and {"id": "s3"})
    discord_sessions._get_or_create_discord_session(4242, False, "owner")
    assert seen["title"] == "Discord #4242"


def test_existing_session_is_reused_not_created(monkeypatch):
    monkeypatch.setattr("core.services.chat_sessions.list_chat_sessions",
                        lambda: [{"id": "s-old", "title": "Discord #77"}])
    def boom(*, title):
        raise AssertionError("must not create when title exists")
    monkeypatch.setattr("core.services.chat_sessions.create_chat_session", boom)
    assert discord_sessions._get_or_create_discord_session(77, False, "owner") == "s-old"
