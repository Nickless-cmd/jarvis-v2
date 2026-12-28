"""Varm cache maa aldrig omgaa aktuel scope-, bruger- og override-kontrol.

Codex' reproduktion paa PR 61 (157f9ed10, 28/12-2026): efter en Chat-samling i
en session fulgte chat-resumeet med ved skift til tomt scope og Code, og under
aktiv TOTP-override, naar den FAERDIGE sektion/samling blev genbrugt — begge
forsvandt kun ved cache.clear(). Noeglen til baade sektions-cachen
(prompt_section_stale_cache.context_key) og turn-cachen
(prompt_assembly_runtime.build_with_turn_cache) manglede scope hhv. override.

INGEN cache.clear() mellem kald; kun foer testen starter.
"""
from __future__ import annotations

import json

import pytest

from core.identity.workspace_context import reset_context, set_context
from core.runtime.db import connect, session_summary_insert
from core.runtime.db_visible import record_visible_work_note
from core.services import override_store
from core.services import prompt_assembly_turn_cache as turn_cache
from core.services import prompt_section_stale_cache as stale_cache
from core.services.chat_sessions import append_chat_message, create_chat_session
from core.services.prompt_contract import build_visible_chat_prompt_assembly
from core.tools.tool_scoping import reset_tool_scope, set_tool_scope

M = "1313522677369143429"
CHAT_RES, CODE_RES = "MARKERCHATRESUME41C2", "MARKERCODERESUME88E0"
CHAT_TITLE, CODE_TITLE = "MARKERCHATTITEL7F3A", "MARKERCODETITEL9D1B"
BESKED = "Fortsæt hvor vi slap i sidste samtale"
ALLE = {"chat-titel": CHAT_TITLE, "code-titel": CODE_TITLE,
        "chat-resume": CHAT_RES, "code-resume": CODE_RES}
CHAT = {"chat-titel", "chat-resume"}
CODE = {"code-titel", "code-resume"}


@pytest.fixture
def sid(isolated_runtime) -> str:
    turn_cache.clear()
    stale_cache.clear()
    for title, kind, res in ((CHAT_TITLE, "chat", CHAT_RES), (CODE_TITLE, "code", CODE_RES)):
        s = str(create_chat_session(title=title, kind=kind)["id"])
        append_chat_message(session_id=s, role="user", content="hej", user_id=M)
        session_summary_insert(session_id=s, summary=res)
        with connect() as c:
            c.execute("UPDATE session_summaries SET created_at=? WHERE session_id=?",
                      ("2026-01-01T10:00:00+00:00", s))
    cur = str(create_chat_session(title="Nuvaerende")["id"])
    append_chat_message(session_id=cur, role="user", content=BESKED, user_id=M)
    # Gor sektionen «visible session continuity» aktiv (kraever en faerdig run-note).
    record_visible_work_note(
        note_id="n1", work_id="w1", run_id="r1", status="completed", lane="chat",
        provider="deepseek", model="deepseek-v4-flash",
        user_message_preview="forrige", work_preview="forrige svar",
        created_at="2026-01-01T10:00:00+00:00", finished_at="2026-01-01T10:01:00+00:00",
    )
    return cur


def _kor(sid: str, scope, *, ny_besked: bool, override: bool = False,
         bruger: str | None = M) -> set[str]:
    if ny_besked:
        append_chat_message(session_id=sid, role="user", content=BESKED, user_id=M)
    if override:
        override_store.grant(sid)
    tok = set_context(workspace_name="w-" + bruger[-4:], user_id=bruger,
                      role="member", session_id=sid) if bruger else None
    sc = set_tool_scope(scope) if scope is not None else None
    try:
        a = build_visible_chat_prompt_assembly(
            provider="deepseek", model="deepseek-v4-flash", user_message=BESKED, session_id=sid,
        )
    finally:
        if sc is not None:
            reset_tool_scope(sc)
        if tok is not None:
            reset_context(tok)
        if override:
            override_store.revoke(sid)
    blob = (a.text or "") + json.dumps(a.transcript_messages or [], ensure_ascii=False)
    return {k for k, v in ALLE.items() if v in blob}


def test_positiv_kontrol_samme_scope_med_varm_cache(sid) -> None:
    assert _kor(sid, "chat", ny_besked=False) == CHAT
    assert _kor(sid, "chat", ny_besked=True) == CHAT   # varm sektion, samme scope: stadig fint
    assert _kor(sid, "code", ny_besked=True) == CODE


@pytest.mark.parametrize("fra,til,forventet", [
    ("chat", "", set()), ("chat", None, set()), ("chat", "code", CODE),
    ("code", "chat", CHAT), ("code", "", set()),
])
def test_scopeskift_i_samme_session_genbruger_aldrig_den_forrige_scopes_historik(
    sid, fra, til, forventet
) -> None:
    assert _kor(sid, fra, ny_besked=False) == (CHAT if fra == "chat" else CODE)  # varm
    assert _kor(sid, til, ny_besked=True) == forventet


@pytest.mark.parametrize("ny_besked", [True, False])
def test_aktiv_override_i_samme_session_giver_ingen_historik_med_varm_cache(
    sid, ny_besked
) -> None:
    assert _kor(sid, "chat", ny_besked=False) == CHAT          # varm uden override
    assert _kor(sid, "chat", ny_besked=ny_besked, override=True) == set()
    # og efter override er faldet bort er historikken tilbage (positiv kontrol)
    assert _kor(sid, "chat", ny_besked=True) == CHAT


ANDEN = "1246415163603816499"
B_TITEL, B_RES = "MARKERBTITEL3C21", "MARKERBRESUME77D4"


def _seed_anden_ejer() -> None:
    s = str(create_chat_session(title=B_TITEL, kind="chat")["id"])
    append_chat_message(session_id=s, role="user", content="hej", user_id=ANDEN)
    session_summary_insert(session_id=s, summary=B_RES)
    with connect() as c:
        c.execute("UPDATE session_summaries SET created_at=? WHERE session_id=?",
                  ("2026-01-01T10:00:00+00:00", s))


def _markoerer(sid: str, bruger: str | None) -> set[str]:
    """Hvilke af M's (chat-*) og ANDENs (b-*) markoerer ses i samlingen."""
    ALLE.update({"b-titel": B_TITEL, "b-resume": B_RES})
    try:
        return _kor(sid, "chat", ny_besked=False, bruger=bruger) & {
            "chat-titel", "chat-resume", "b-titel", "b-resume"}
    finally:
        ALLE.pop("b-titel", None)
        ALLE.pop("b-resume", None)


def test_ejerskift_med_varm_cache_samme_session_og_uforandret_besked_id(sid) -> None:
    """ChatGPT: to adskilte ejere med egne markoerer, tabt identitet, begge retninger,
    samme session og UFORANDRET besked-id, ingen cache.clear() mellem kald."""
    _seed_anden_ejer()
    m_egne, b_egne = {"chat-titel", "chat-resume"}, {"b-titel", "b-resume"}
    assert _markoerer(sid, M) == m_egne          # varm som M
    assert _markoerer(sid, ANDEN) == b_egne      # ejerskift til B: kun B's
    assert _markoerer(sid, None) == set()        # tabt identitet: ingenting
    assert _markoerer(sid, M) == m_egne          # tilbage til M: kun M's
    assert _markoerer(sid, ANDEN) == b_egne      # og tilbage til B


@pytest.mark.parametrize("fra,til", [("chat", "code"), ("code", "chat"), ("chat", ""), ("code", "")])
def test_scopeskift_med_uforandret_besked_id_rammer_turn_cachen(sid, fra, til) -> None:
    assert _kor(sid, fra, ny_besked=False) == (CHAT if fra == "chat" else CODE)
    assert _kor(sid, til, ny_besked=False) == {"chat": CHAT, "code": CODE, "": set()}[til]
