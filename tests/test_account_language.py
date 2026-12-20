import asyncio

import apps.api.jarvis_api.routes.account as acc


def test_set_language_member(monkeypatch):
    monkeypatch.setattr(acc, "current_context_snapshot", lambda: {"user_id": "u_m"})
    captured = {}
    monkeypatch.setattr(acc.user_db, "set_language",
                        lambda uid, lang: captured.update(uid=uid, lang=lang) or True)
    res = asyncio.run(acc.account_set_language({"language": "en"}))
    assert res["status"] == "ok"
    assert res["language"] == "en"
    assert captured == {"uid": "u_m", "lang": "en"}


def test_set_language_validates():
    res = asyncio.run(acc.account_set_language({"language": "klingon"}))
    assert res["status"] == "error"


def test_set_language_owner_uses_existing_workspace_preferences(monkeypatch):
    from core.context import output_language
    monkeypatch.setattr(acc, "current_context_snapshot", lambda: {"user_id": "", "workspace": "owner-room"})
    saved = []
    monkeypatch.setattr(output_language, "set_workspace_language", lambda room, lang: saved.append((room, lang)))
    res = asyncio.run(acc.account_set_language({"language": "en"}))
    assert res["status"] == "ok"
    assert saved == [("owner-room", "en")]
