"""Visible-run start: tomt run_id, self-safe skrivning og running-rækken."""
from core.services import visible_outcome_persist as vp
from core.services import visible_runs_outcomes as _o


def test_blank_run_id_never_touches_the_database(monkeypatch):
    calls = []
    monkeypatch.setattr(_o, "connect", lambda: calls.append(1))
    vp.persist_visible_run_start(type("R", (), {"run_id": ""})())
    assert calls == []


def test_database_failure_is_swallowed(monkeypatch):
    monkeypatch.setattr("core.services.visible_preview_crypto.member_for_run", lambda run: None)
    monkeypatch.setattr(_o, "_profil_for_raekken", lambda run: ("", "", 0))
    monkeypatch.setattr(_o, "connect", lambda: (_ for _ in ()).throw(RuntimeError("db")))
    vp.persist_visible_run_start(type("R", (), {"run_id": "r1"})())


def test_start_row_is_written_with_running_status(monkeypatch):
    executed = []

    class Conn:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def execute(self, sql, params):
            executed.append((sql, params))

    monkeypatch.setattr("core.services.visible_preview_crypto.member_for_run", lambda run: None)
    monkeypatch.setattr("core.services.visible_preview_crypto.protect_preview", lambda text, member: text)
    monkeypatch.setattr(_o, "_profil_for_raekken", lambda run: ("", "", 0))
    monkeypatch.setattr(_o, "_sikr_profil_kolonner", lambda conn: None)
    monkeypatch.setattr(_o, "connect", lambda: Conn())
    monkeypatch.setattr(_o, "_preview_text", lambda t: t)
    run = type("R", (), {
        "run_id": "r1", "lane": "visible", "provider": "deepseek", "model": "m",
        "user_id": "u", "tool_scope": "chat", "session_id": "s", "user_message": "hej",
    })()
    vp.persist_visible_run_start(run)
    sql, params = executed[0]
    assert "INSERT INTO visible_runs" in sql and "'running'" in sql
    assert params[0] == "r1" and params[5] == "hej"
