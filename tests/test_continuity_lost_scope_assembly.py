"""Regression: tabt/fjernet scope eller bruger giver INGEN privat historik i den
endelige prompt-samling (markoerprove, 28/12-2026; ChatGPT/Codex-review paa PR 60).

Syntetiske data, rigtig sqlite, ingen modelkald. Maaler samlingen
(`build_visible_chat_prompt_assembly`), ikke den endelige wire-payload.
"""
from __future__ import annotations

import concurrent.futures
import contextvars
import json

from core.identity.workspace_context import reset_context, set_context
from core.runtime.db import connect, session_summary_insert
from core.services.chat_sessions import append_chat_message, create_chat_session
from core.services.prompt_contract import build_visible_chat_prompt_assembly
from core.tools.tool_scoping import reset_tool_scope, set_tool_scope

M = "1313522677369143429"
MARK = {
    "chat-titel": "MARKERCHATTITEL7F3A", "code-titel": "MARKERCODETITEL9D1B",
    "chat-resume": "MARKERCHATRESUME41C2", "code-resume": "MARKERCODERESUME88E0",
    "ejerloes": "MARKEROWNERLESS55AA",
}


def _seed() -> str:
    for title, kind, res in ((MARK["chat-titel"], "chat", MARK["chat-resume"]),
                             (MARK["code-titel"], "code", MARK["code-resume"])):
        sid = str(create_chat_session(title=title, kind=kind)["id"])
        append_chat_message(session_id=sid, role="user", content="hej", user_id=M)
        session_summary_insert(session_id=sid, summary=res)
        with connect() as c:
            c.execute("UPDATE session_summaries SET created_at=? WHERE session_id=?",
                      ("2026-01-01T10:00:00+00:00", sid))
    ol = str(create_chat_session(title="Gammel ejerloes")["id"])
    append_chat_message(session_id=ol, role="user", content="gammel")  # ingen stempel
    session_summary_insert(session_id=ol, summary=MARK["ejerloes"])
    with connect() as c:
        c.execute("UPDATE session_summaries SET created_at=? WHERE session_id=?",
                  ("2026-01-01T10:00:00+00:00", ol))
    cur = str(create_chat_session(title="Nuvaerende")["id"])
    append_chat_message(session_id=cur, role="user", content="Hvad er vejret?", user_id=M)
    return cur


def _samling(sid: str):
    return build_visible_chat_prompt_assembly(
        provider="deepseek", model="deepseek-v4-flash",
        user_message="Hvad er vejret?", session_id=sid,
    )


def _set(scope, sid):
    tok = set_context(workspace_name="michelle", user_id=M, role="member", session_id=sid)
    sc = set_tool_scope(scope) if scope is not None else None
    return tok, sc


def _kor(scope, sid, via="direkte") -> set[str]:
    tok, sc = _set(scope, sid)
    try:
        if via == "direkte":
            a = _samling(sid)
        elif via == "traad_uden_kontekst":      # som run_in_executor uden copy_context
            with concurrent.futures.ThreadPoolExecutor(1) as pool:
                a = pool.submit(_samling, sid).result()
        else:                                   # copy_context bevarer konteksten
            ctx = contextvars.copy_context()
            with concurrent.futures.ThreadPoolExecutor(1) as pool:
                a = pool.submit(ctx.run, _samling, sid).result()
    finally:
        if sc is not None:
            reset_tool_scope(sc)
        reset_context(tok)
    blob = (a.text or "") + json.dumps(a.transcript_messages or [], ensure_ascii=False)
    return {k for k, v in MARK.items() if v in blob}


def test_positiv_kontrol_proeven_kan_se_blokken(isolated_runtime) -> None:
    sid = _seed()
    assert _kor("chat", sid) == {"chat-titel", "chat-resume"}   # ejerloes er ude (valg B)
    assert _kor("code", sid) == {"code-titel", "code-resume"}


def test_tabt_eller_fjernet_scope_og_traadtab_giver_ingen_privat_historik(isolated_runtime) -> None:
    sid = _seed()
    assert _kor("", sid) == set()                                # bevidst fjernet
    assert _kor(None, sid) == set()                              # aldrig sat
    assert _kor("chat", sid, "traad_uden_kontekst") == set()     # naturligt tab
    # kontekst bevaret i tråd → som normalt
    assert _kor("chat", sid, "traad_med_copy_context") == {"chat-titel", "chat-resume"}
