"""Isoleret realistisk samtaleforløb: den faktiske run-binding efter persistensrettelserne.

Forløbet efterligner én samtale med to samtidige runs (første run + recovery),
et værktøjskald, et godkendelseskort, en forsinket godkendelse efter genstart og
en fremmed sessions run. Alle skrivninger går gennem de rigtige indgange:
``append_chat_message``, ``record_selection``/``record_injection``/
``record_outcome`` og ``approval_runtime.persist_approval_message``.

Målet er at måle den FAKTISKE binding — ikke kun at kontrollere at koden kalder
en funktion: hvor mange rækker ender som ``verified``, ``unverified``,
``contradictory`` eller ``absent``, og kan en uverificeret eller modstridende
binding bære relationel evidens bagefter?
"""
from __future__ import annotations

import pytest

from core.runtime.db import connect
from core.services import approval_runtime as ar
from core.services import chat_message_write as w
from core.services import contextual_resolution_continuity as kk
from core.services.chat_sessions import append_chat_message, create_chat_session


def _run(conn, run_id: str, session_id: str, user_id: str, started_at: str) -> None:
    conn.execute(
        "INSERT INTO visible_runs "
        "(run_id, lane, provider, model, status, started_at, finished_at, "
        " session_id, user_id) "
        "VALUES (?, 'visible', 'p', 'm', 'completed', ?, ?, ?, ?)",
        (run_id, started_at, started_at, session_id, user_id),
    )


def _binding_for(conn, message_id: str, session_id: str, user_id: str) -> str:
    row = conn.execute(
        "SELECT run_id, user_id, workspace_name FROM chat_messages WHERE message_id = ?",
        (message_id,),
    ).fetchone()
    return w.run_binding_status(conn, row[0], session_id, row[1] or user_id, row[2] or "")


def test_realistisk_forloeb_maaler_den_faktiske_run_binding(monkeypatch):
    # Kontinuitet er en del af Contextual Resolution: flaget er autoriteten.
    monkeypatch.setattr(kk, "_flag_er_til", lambda: True)
    # Tool-resultat-lageret ligger på en skrivebeskyttet sti i testmiljøet;
    # værktøjsrækken skal stadig skrives gennem den rigtige indgang.
    monkeypatch.setattr(
        "core.services.chat_sessions.save_tool_result",
        lambda *a, **k: "tool-result-test",
    )
    sid = create_chat_session(title="t")["id"]
    anden = create_chat_session(title="t2")["id"]
    with connect() as conn:
        _run(conn, "run-flow-1", sid, "u1", "2026-12-26T10:00:00+00:00")
        _run(conn, "run-flow-2", sid, "u1", "2026-12-26T10:00:05+00:00")
        _run(conn, "run-flow-fremmed", anden, "u2", "2026-12-26T10:00:00+00:00")

    # 1) Brugerbesked uden run (legitim: ingen modelrun endnu) → absent
    bruger = append_chat_message(session_id=sid, role="user", content="kør målingen", run_id="")

    # 2) Run 1: assistent + værktøj + godkendelseskort
    assistent = append_chat_message(
        session_id=sid, role="assistant", content="svar", run_id="run-flow-1", user_id="u1"
    )
    vaerktoej = append_chat_message(
        session_id=sid, role="tool", content="resultat", run_id="run-flow-1",
        tool_name="bash", tool_arguments={"command": "ls"}, user_id="u1",
    )
    kort = {
        "session_id": sid, "tool_name": "bash", "arguments": {"command": "ls"},
        "run_id": "run-flow-1", "owner_user_id": "u1",
    }
    godkendelse = ar.persist_approval_message(
        approval_id="approval-1", kort=kort, status="pending"
    )

    # 3) Samtidig recovery: run 2 skriver sin egen assistentbesked
    assistent2 = append_chat_message(
        session_id=sid, role="assistant", content="svar 2", run_id="run-flow-2", user_id="u1"
    )

    # 4) Kontinuitet: valg + injektion + udfald for run 1
    assert kk.record_selection(
        session_id=sid, message_id=assistent["id"], run_id="run-flow-1",
        selected=[{"kind": "runtime-tråd", "ref": "thr-abc123", "title": "t"}],
        owner_user_id="u1", workspace_name="w",
    ) is True
    assert kk.record_injection(
        session_id=sid, message_id=assistent["id"], run_id="run-flow-1",
        injected=[{"kind": "runtime-tråd", "ref": "thr-abc123", "title": "t"}],
        owner_user_id="u1", workspace_name="w",
    ) is True
    assert kk.record_outcome(
        session_id=sid, message_id=assistent["id"], run_id="run-flow-1", state="completed"
    ) is True

    # 5) Forsinket godkendelse efter genstart — stadig run 1 (samme session): verified
    forsinket = ar.persist_approval_message(
        approval_id="approval-2", kort=kort, status="approved"
    )
    # 6) Godkendelse hvis run peger på en ANDEN session: modstridende → intet run_id
    fremmed_kort = dict(kort, run_id="run-flow-fremmed")
    fremmed = ar.persist_approval_message(
        approval_id="approval-3", kort=fremmed_kort, status="denied"
    )

    with connect() as conn:
        maalt = {
            "bruger": _binding_for(conn, bruger["id"], sid, "u1"),
            "assistent": _binding_for(conn, assistent["id"], sid, "u1"),
            "vaerktoej": _binding_for(conn, vaerktoej["id"], sid, "u1"),
            "godkendelse": _binding_for(conn, godkendelse, sid, "u1"),
            "assistent2": _binding_for(conn, assistent2["id"], sid, "u1"),
            "forsinket": _binding_for(conn, forsinket, sid, "u1"),
            "fremmed": _binding_for(conn, fremmed, sid, "u1"),
        }
        turn_binding = conn.execute(
            "SELECT run_binding FROM contextual_resolution_turns WHERE message_id = ?",
            (assistent["id"],),
        ).fetchone()[0]
        fremmed_run_id = conn.execute(
            "SELECT run_id FROM chat_messages WHERE message_id = ?", (fremmed,)
        ).fetchone()[0]

    assert maalt == {
        "bruger": w.RUN_BINDING_ABSENT,
        "assistent": w.RUN_BINDING_VERIFIED,
        "vaerktoej": w.RUN_BINDING_VERIFIED,
        "godkendelse": w.RUN_BINDING_VERIFIED,
        "assistent2": w.RUN_BINDING_VERIFIED,
        "forsinket": w.RUN_BINDING_VERIFIED,
        "fremmed": w.RUN_BINDING_ABSENT,
    }
    assert turn_binding == w.RUN_BINDING_VERIFIED
    # Den modstridende godkendelse blev skrevet, men uden run-binding (intet gæt)
    assert fremmed_run_id == ""
    # Alle fem run-bundne rækker er verificeret; kun brugerbeskeden er uden run
    assert sum(1 for v in maalt.values() if v == w.RUN_BINDING_VERIFIED) == 5
    assert sum(1 for v in maalt.values() if v == w.RUN_BINDING_ABSENT) == 2


def test_samtidige_runs_binder_hver_sin_tur_og_et_ukendt_run_er_uverificeret(monkeypatch):
    monkeypatch.setattr(kk, "_flag_er_til", lambda: True)
    """To samtidige runs i samme session må ikke blande deres ture; et run uden
    række i visible_runs skrives, men markeres uverificeret."""
    sid = create_chat_session(title="t")["id"]
    with connect() as conn:
        _run(conn, "run-flow-a", sid, "u1", "2026-12-26T10:00:00+00:00")
        _run(conn, "run-flow-b", sid, "u1", "2026-12-26T10:00:01+00:00")
    m_a = append_chat_message(session_id=sid, role="assistant", content="a", run_id="run-flow-a")
    m_b = append_chat_message(session_id=sid, role="assistant", content="b", run_id="run-flow-b")
    m_ukendt = append_chat_message(
        session_id=sid, role="assistant", content="c", run_id="run-flow-ukendt"
    )
    with connect() as conn:
        assert _binding_for(conn, m_a["id"], sid, "u1") == w.RUN_BINDING_VERIFIED
        assert _binding_for(conn, m_b["id"], sid, "u1") == w.RUN_BINDING_VERIFIED
        assert _binding_for(conn, m_ukendt["id"], sid, "u1") == w.RUN_BINDING_UNVERIFIED
        # Ukendt run bevarer den eksplicitte værdi, men bærer ikke autoritativ evidens
        assert conn.execute(
            "SELECT run_id FROM chat_messages WHERE message_id = ?", (m_ukendt["id"],)
        ).fetchone()[0] == "run-flow-ukendt"
        assert kk.record_selection(
            session_id=sid, message_id=m_ukendt["id"], run_id="run-flow-ukendt",
            selected=[], owner_user_id="u1", workspace_name="w",
        ) is True
        assert conn.execute(
            "SELECT run_binding FROM contextual_resolution_turns WHERE message_id = ?",
            (m_ukendt["id"],),
        ).fetchone()[0] == w.RUN_BINDING_UNVERIFIED
