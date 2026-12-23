"""Idempotent creation of named autonomous chat sessions."""
from __future__ import annotations

from core.services import chat_sessions
from core.services.chat_named_session import get_or_create_named_session


class _Res:
    def fetchone(self):
        return None


class _Conn:
    def __init__(self):
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        return _Res()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _patch(monkeypatch, conn):
    monkeypatch.setattr("core.runtime.db._ensure_chat_session_workspace_columns", lambda c: None)
    monkeypatch.setattr(chat_sessions, "connect", lambda: conn)
    monkeypatch.setattr(chat_sessions, "_normalize_title", lambda t: t.strip())


def _insert_call(conn):
    """INSERT-kaldet — `_sikr_flag_kolonner` laver ALTER-kald foer det."""
    return next(c for c in conn.calls if "INSERT INTO chat_sessions" in c[0])


def test_returns_session_id_and_inserts(monkeypatch):
    conn = _Conn()
    _patch(monkeypatch, conn)
    assert get_or_create_named_session("auto-x-2026", " Min titel ") == "auto-x-2026"
    inserts = [c for c in conn.calls if "INSERT INTO chat_sessions" in c[0]]
    assert len(inserts) == 1
    sql, params = inserts[0]
    assert "WHERE NOT EXISTS" in sql
    assert params[0] == "auto-x-2026"
    assert params[1] == "Min titel"


def test_empty_title_falls_back_to_autonomous(monkeypatch):
    conn = _Conn()
    monkeypatch.setattr("core.runtime.db._ensure_chat_session_workspace_columns", lambda c: None)
    monkeypatch.setattr(chat_sessions, "connect", lambda: conn)
    monkeypatch.setattr(chat_sessions, "_normalize_title", lambda t: "")
    assert get_or_create_named_session("auto-y", "") == "auto-y"
    assert _insert_call(conn)[1][1] == "Autonomous"


def test_db_error_is_swallowed_and_id_still_returned(monkeypatch):
    monkeypatch.setattr("core.runtime.db._ensure_chat_session_workspace_columns", lambda c: None)
    monkeypatch.setattr(chat_sessions, "connect", lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    assert get_or_create_named_session("auto-z", "t") == "auto-z"


def test_system_silo_stemples_kanonisk_ejer(monkeypatch):
    """En system-silo faar den kanoniske ejer ved oprettelsen (23/12-2026).

    Uden stemplet var `owner_user_id` tom, og `inbox_binding._session_scope`
    afviste heartbeat-sessionen — den kunne ikke laese sin egen indbakke.
    """
    conn = _Conn()
    _patch(monkeypatch, conn)
    monkeypatch.setattr(
        "core.services.chat_named_session._system_silo_ejer",
        lambda sid: "kanonisk-ejer",
    )
    get_or_create_named_session("auto-heartbeat-20261223", "Autonom")
    sql, params = _insert_call(conn)
    assert "owner_user_id" in sql
    assert params[4] == "kanonisk-ejer"


def test_almindelig_session_faar_ikke_silo_ejer(monkeypatch):
    """En almindelig samtale maa ikke arve silo-ejeren — den har en agte ejer."""
    from core.services.chat_named_session import _system_silo_ejer

    assert _system_silo_ejer("chat-abc123") == ""


def test_system_silo_ejer_er_tom_naar_resolveren_fejler(monkeypatch):
    """En manglende resolver er tom, ikke et gaet."""
    from core.services.chat_named_session import _system_silo_ejer

    monkeypatch.setattr(
        "core.identity.owner_resolver.owner_user_id",
        lambda: (_ for _ in ()).throw(RuntimeError("nede")),
    )
    assert _system_silo_ejer("auto-heartbeat-20261223") == ""
