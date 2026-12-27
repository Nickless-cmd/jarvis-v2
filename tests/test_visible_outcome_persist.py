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


def test_private_autonomous_wake_keeps_only_lifecycle_when_previews_disabled(
    isolated_runtime, monkeypatch,
):
    from types import SimpleNamespace
    from core.services import chat_crypto, visible_preview_crypto as previews

    monkeypatch.setattr(previews, "member_for_run", lambda run: "canonical:member-test")
    monkeypatch.setattr(chat_crypto, "canonical_v2_writes_enabled", lambda conn=None: False)
    monkeypatch.setattr(_o, "_profil_for_raekken", lambda run: ("", "", 0))
    monkeypatch.setattr(_o._vr, "get_visible_run_controller", lambda rid: None)
    monkeypatch.setattr(_o._vr, "_get_visible_run_control", lambda rid: {
        "started_at": "2026-12-27T10:00:00+00:00", "current_user_message_preview": "hidden-input"})
    monkeypatch.setattr(_o, "write_private_terminal_layers",
                        lambda **kw: (_ for _ in ()).throw(AssertionError("no content projection")))
    run = SimpleNamespace(run_id="autonomous-inbox-lifecycle", autonomous=True,
                          lane="primary", provider="test", model="test", user_id="member-test",
                          tool_scope="chat", session_id="s", user_message="hidden-input")
    vp.persist_visible_run_start(run)
    with _o.connect() as conn:
        row = conn.execute("SELECT status,text_preview,user_message_preview FROM visible_runs "
                           "WHERE run_id=?", (run.run_id,)).fetchone()
        assert row and row[0] == "running" and not row[1] and not row[2]
    vp._persist_visible_run_outcome(run, status="failed", finished_at="2026-12-27T10:00:05+00:00",
                                    text_preview="hidden-output", error="hidden-error")
    with _o.connect() as conn:
        for table in ("visible_runs", "visible_work_units", "visible_work_notes"):
            record = conn.execute(f"SELECT * FROM {table} WHERE run_id=?", (run.run_id,)).fetchone()
            assert record and record["status"] == "failed" and record["finished_at"]
            assert "hidden-" not in str(dict(record))
