"""chat_messages.run_id — census og guard kan parres paa run."""
from __future__ import annotations

from core.runtime.db import connect
from core.services.chat_sessions import append_chat_message, create_chat_session
from core.services.run_autonomy_context import run_identity_scope


def _run_id_for(message_id: str) -> str:
    with connect() as conn:
        return conn.execute(
            "SELECT run_id FROM chat_messages WHERE message_id = ?", (message_id,)
        ).fetchone()[0]


def test_kolonnen_findes_efter_migration():
    create_chat_session(title="t")
    with connect() as conn:
        cols = [r[1] for r in conn.execute("PRAGMA table_info(chat_messages)")]
    assert "run_id" in cols


def test_besked_skrevet_i_et_run_baerer_runnets_id():
    sid = create_chat_session(title="t")["id"]
    with run_identity_scope("run-abc", "visible"):
        m = append_chat_message(session_id=sid, role="assistant", content="svar")
    assert _run_id_for(m["id"]) == "run-abc"


def test_eksplicit_run_id_vinder_og_uden_run_er_det_tomt():
    sid = create_chat_session(title="t")["id"]
    m1 = append_chat_message(session_id=sid, role="assistant", content="a", run_id="run-x")
    m2 = append_chat_message(session_id=sid, role="user", content="b")
    assert _run_id_for(m1["id"]) == "run-x"
    assert _run_id_for(m2["id"]) == ""


def test_projektionen_bevarer_run_id():
    from core.services import projection_chat_messages as pcm

    sid = create_chat_session(title="t")["id"]
    ev = {"event_id": "ev-1", "kind": "message", "created_at": "2026-12-14T00:00:00+00:00",
          "payload": {"message_id": "message-proj-1", "role": "assistant",
                      "content": "x", "run_id": "run-proj"}}
    pcm._skriv(pcm._raekke(sid, ev))
    assert _run_id_for("message-proj-1") == "run-proj"
