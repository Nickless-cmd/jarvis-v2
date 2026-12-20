"""Prewarm skal bygge med sessionens FAKTISKE tool-scope, ikke «chat» pr. default.

Målt 20/12-2026: prewarm byggede altid chat-scope (både ved session-åbning og
composer-fokus). 256 af 352 visible-runs det døgn var code-scope, så deres
prewarm varmede et andet system-prompt end turen bruger — og den første besked
efter en pause ramte stadig en kold prefix.
"""
from core.services import session_tool_scope as sts


def test_stored_scope_wins(monkeypatch):
    monkeypatch.setattr(sts, "_read", lambda _sid: "code")
    assert sts.prewarm_scope("chat-x") == "code"


def test_stored_unrestricted_is_kept(monkeypatch):
    monkeypatch.setattr(sts, "_read", lambda _sid: "")
    assert sts.prewarm_scope("chat-x") == ""


def test_kind_code_without_stored_scope(monkeypatch):
    monkeypatch.setattr(sts, "_read", lambda _sid: None)
    monkeypatch.setattr("core.services.chat_sessions.session_kind", lambda _sid: "code")
    assert sts.prewarm_scope("chat-x") == "code"


def test_kind_chat_without_stored_scope(monkeypatch):
    monkeypatch.setattr(sts, "_read", lambda _sid: None)
    monkeypatch.setattr("core.services.chat_sessions.session_kind", lambda _sid: "chat")
    assert sts.prewarm_scope("chat-x") == "chat"


def test_unknown_session_falls_back_to_chat(monkeypatch):
    monkeypatch.setattr(sts, "_read", lambda _sid: None)
    monkeypatch.setattr("core.services.chat_sessions.session_kind", lambda _sid: None)
    assert sts.prewarm_scope("chat-x") == "chat"


def test_kind_lookup_failure_falls_back_to_chat(monkeypatch):
    monkeypatch.setattr(sts, "_read", lambda _sid: None)

    def _boom(_sid):
        raise RuntimeError("db nede")

    monkeypatch.setattr("core.services.chat_sessions.session_kind", _boom)
    assert sts.prewarm_scope("chat-x") == "chat"
