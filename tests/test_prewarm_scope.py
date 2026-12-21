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


# --- begge scopes ---------------------------------------------------------
# Målt 20/12-2026 i drift: code→chat faldt til 10,5 % og 31,9 % hit på det
# første kald efter skiftet, mens chat→code ramte 80,3 % og 77,3 %. Prewarm
# varmede kun det AKTUELLE scope, og de to scopes deler kun 1,4 % af prompten.


def test_prewarm_scopes_varmer_aktuelt_foerst(monkeypatch):
    monkeypatch.setattr(sts, "_read", lambda _sid: "code")
    assert sts.prewarm_scopes("chat-x") == ("code", "chat")


def test_prewarm_scopes_chat_foerst(monkeypatch):
    monkeypatch.setattr(sts, "_read", lambda _sid: "chat")
    assert sts.prewarm_scopes("chat-x") == ("chat", "code")


def test_prewarm_scopes_eksplicit_mode_gaar_forud(monkeypatch):
    monkeypatch.setattr(sts, "_read", lambda _sid: "chat")
    assert sts.prewarm_scopes("chat-x", "code") == ("code", "chat")


def test_prewarm_scopes_ubegraenset_beholder_den_og_tilfoejer_chat(monkeypatch):
    monkeypatch.setattr(sts, "_read", lambda _sid: "")
    assert sts.prewarm_scopes("chat-x") == ("", "chat")


def test_cooldown_er_pr_scope_ikke_pr_session(monkeypatch):
    """En warm af code må ikke spærre chat i 20 minutter."""
    from core.services import session_prewarm as spw

    monkeypatch.setattr(spw, "_last_warm", {})
    assert spw._should_warm("chat-x", "code") is True
    assert spw._should_warm("chat-x", "code") is False, "samme scope skal throttles"
    assert spw._should_warm("chat-x", "chat") is True, "det ANDET scope er ikke varmet"
