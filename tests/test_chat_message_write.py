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


def test_eksplicit_tom_run_id_laaner_ikke_fra_fremmed_contextvar():
    """Eksplicit fravaer ("") og implicit kontekstopslag (None) er to ting.

    Maalt 25/12-2026: rapporten sagde baade at tomt run_id blev tomt og at det
    udloeste ContextVar-fallback. Sandheden er sentinelen: kun None slaar op i
    ContextVar; en fremmed aktiv ContextVar maa ikke laanes ind i en besked
    der eksplicit er uden run-binding.
    """
    from core.runtime.db import connect
    from core.services.chat_sessions import append_chat_message, create_chat_session
    from core.services.run_autonomy_context import run_identity_scope

    sid = create_chat_session(title="t")["id"]
    with run_identity_scope("fremmed-run", "visible"):
        m_eksplicit = append_chat_message(
            session_id=sid, role="assistant", content="svar", run_id=""
        )
        m_implicit = append_chat_message(
            session_id=sid, role="assistant", content="svar2"
        )
    with connect() as conn:
        got = {
            r[0]: r[1]
            for r in conn.execute(
                "SELECT message_id, run_id FROM chat_messages WHERE message_id IN (?, ?)",
                (m_eksplicit["id"], m_implicit["id"]),
            )
        }
    assert got[m_eksplicit["id"]] == ""
    assert got[m_implicit["id"]] == "fremmed-run"


def test_run_binding_mod_anden_session_kastes_ikke_paa_beskeden():
    """En eksplicit run-binding der peger paa en anden session afvises —
    beskeden skrives stadig, men uden run_id (intet gaet)."""
    from core.runtime.db import connect
    from core.services.chat_sessions import append_chat_message, create_chat_session

    sid = create_chat_session(title="t")["id"]
    with connect() as conn:
        conn.execute(
            "INSERT INTO visible_runs "
            "(run_id, lane, provider, model, status, started_at, finished_at, session_id) "
            "VALUES ('run-anden-session', 'visible', 'p', 'm', 'completed', "
            "'2026-12-25T10:00:00+00:00', '2026-12-25T10:00:00+00:00', 'chat-anden')"
        )
    m = append_chat_message(
        session_id=sid, role="assistant", content="svar", run_id="run-anden-session"
    )
    with connect() as conn:
        run_id = conn.execute(
            "SELECT run_id FROM chat_messages WHERE message_id = ?", (m["id"],)
        ).fetchone()[0]
    assert run_id == ""


def test_run_binding_til_samme_session_bevares():
    from core.runtime.db import connect
    from core.services.chat_sessions import append_chat_message, create_chat_session

    sid = create_chat_session(title="t")["id"]
    with connect() as conn:
        conn.execute(
            "INSERT INTO visible_runs "
            "(run_id, lane, provider, model, status, started_at, finished_at, session_id) "
            "VALUES ('run-samme-session', 'visible', 'p', 'm', 'completed', "
            "'2026-12-25T10:00:00+00:00', '2026-12-25T10:00:00+00:00', ?)",
            (sid,),
        )
    m = append_chat_message(
        session_id=sid, role="assistant", content="svar", run_id="run-samme-session"
    )
    with connect() as conn:
        run_id = conn.execute(
            "SELECT run_id FROM chat_messages WHERE message_id = ?", (m["id"],)
        ).fetchone()[0]
    assert run_id == "run-samme-session"


def test_implicit_contextvar_run_id_gaar_gennem_samme_bindingskontrol():
    """Implicit opslag (run_id=None) og eksplicit vaerdi gaar gennem SAMME
    bindingskontrol: en ContextVar der peger paa et run i en anden session
    afvises ogsaa — ellers kunne en fremmed kontekst laane et run-id ind."""
    from core.runtime.db import connect
    from core.services.chat_sessions import append_chat_message, create_chat_session
    from core.services.run_autonomy_context import run_identity_scope

    sid = create_chat_session(title="t")["id"]
    with connect() as conn:
        conn.execute(
            "INSERT INTO visible_runs "
            "(run_id, lane, provider, model, status, started_at, finished_at, session_id) "
            "VALUES ('run-fremmed-ctx', 'visible', 'p', 'm', 'completed', "
            "'2026-12-25T10:00:00+00:00', '2026-12-25T10:00:00+00:00', 'chat-anden')"
        )
        conn.execute(
            "INSERT INTO visible_runs "
            "(run_id, lane, provider, model, status, started_at, finished_at, session_id) "
            "VALUES ('run-egen-ctx', 'visible', 'p', 'm', 'completed', "
            "'2026-12-25T10:00:00+00:00', '2026-12-25T10:00:00+00:00', ?)",
            (sid,),
        )
    with run_identity_scope("run-fremmed-ctx", "visible"):
        m_fremmed = append_chat_message(session_id=sid, role="assistant", content="svar")
    with run_identity_scope("run-egen-ctx", "visible"):
        m_egen = append_chat_message(session_id=sid, role="assistant", content="svar2")
    with connect() as conn:
        got = {
            r[0]: r[1]
            for r in conn.execute(
                "SELECT message_id, run_id FROM chat_messages WHERE message_id IN (?, ?)",
                (m_fremmed["id"], m_egen["id"]),
            )
        }
    assert got[m_fremmed["id"]] == ""
    assert got[m_egen["id"]] == "run-egen-ctx"
