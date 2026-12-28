"""build_previous_session_summaries er den ANDEN automatiske indgang til resumeer.

Probe 28/12-2026 mod origin/main: den filtrerede INGENTING — en kendt anden
ejers resume, code-resume i chat-scope, ejerloest resume og TOTP-override gav
alle JA hos et medlem. Nu gaar den gennem samme udvaelger som
build_conversation_continuity (core.services.continuity.select_private_summaries).
"""
from __future__ import annotations

from core.identity.workspace_context import reset_context, set_context
from core.runtime.db import connect, session_summary_insert
from core.services import override_store
from core.services.chat_sessions import append_chat_message, create_chat_session
from core.services.session_distillation import build_previous_session_summaries
from core.tools.tool_scoping import reset_tool_scope, set_tool_scope

M = "1313522677369143429"
B = "1246415163603816499"
EGEN_CHAT, EGEN_CODE = "RES-CHAT-EGEN", "RES-CODE-EGEN"
EJERLOES, ANDEN = "RES-EJERLOES", "RES-ANDEN-EJER"
ALLE = (EGEN_CHAT, EGEN_CODE, EJERLOES, ANDEN)


def _mk(kind: str, res: str, *, user: str | None = M, owner: str | None = None,
        ts: str = "2026-01-01T10:00:00+00:00") -> None:
    sid = str(create_chat_session(title=res, kind=kind)["id"])
    kw = {"user_id": user} if user else {}
    append_chat_message(session_id=sid, role="user", content="x", **kw)
    if owner:
        with connect() as c:
            c.execute("UPDATE chat_sessions SET owner_user_id=? WHERE session_id=?", (owner, sid))
    session_summary_insert(session_id=sid, summary=res)
    with connect() as c:
        c.execute("UPDATE session_summaries SET created_at=? WHERE session_id=?", (ts, sid))


def _seed() -> None:
    _mk("chat", EGEN_CHAT)
    _mk("code", EGEN_CODE)
    _mk("chat", EJERLOES, user=None)
    _mk("chat", ANDEN, user=None, owner=B)


def _kald(scope: str | None, *, user: str | None = M, role: str = "member",
          override: bool = False) -> set[str]:
    tok = None
    if user:
        if override:
            override_store.grant("sess-gate")
        tok = set_context(workspace_name="w", user_id=user, role=role,
                          session_id="sess-gate" if override else "")
    sc = set_tool_scope(scope) if scope is not None else None
    try:
        ud = build_previous_session_summaries(limit=10) or ""
    finally:
        if sc is not None:
            reset_tool_scope(sc)
        if tok is not None:
            reset_context(tok)
        if override:
            override_store.revoke("sess-gate")
    return {k for k in ALLE if k in ud}


def test_kun_egne_resumeer_af_samme_art_og_aldrig_ejerloese_eller_andres(isolated_runtime) -> None:
    _seed()
    assert _kald("chat") == {EGEN_CHAT}
    assert _kald("code") == {EGEN_CODE}


def test_ejeren_faar_heller_ikke_ejerloese_resumeer(isolated_runtime) -> None:
    _seed()
    _mk("chat", "RES-EJERENS-EGET", user=B)
    # Ejeren (rolle owner) ser sine EGNE ejermaerkede resumeer (ANDEN-EJER er stemplet
    # med B = ejeren), men hverken ejerloese eller medlemmets private.
    ud = _kald("chat", user=B, role="owner")
    assert ud == {ANDEN}
    tok = set_context(workspace_name="w", user_id=B, role="owner")
    sc = set_tool_scope("chat")
    try:
        tekst = build_previous_session_summaries(limit=10) or ""
    finally:
        reset_tool_scope(sc)
        reset_context(tok)
    assert "RES-EJERENS-EGET" in tekst
    assert EJERLOES not in tekst and EGEN_CHAT not in tekst


def test_fejl_i_udvaelgeren_er_hoerbar_og_giver_ingen_resumeer(
    isolated_runtime, monkeypatch, caplog
) -> None:
    import core.services.continuity as continuity

    def _boom(**_kw):
        raise RuntimeError("udvaelger defekt")

    monkeypatch.setattr(continuity, "select_private_summaries", _boom)
    with caplog.at_level("WARNING"):
        assert build_previous_session_summaries(limit=3) is None
    assert any("previous session summaries failed" in r.getMessage() and r.exc_info
               for r in caplog.records)


def test_tabt_scope_tabt_bruger_og_override_giver_ingen_resumeer(isolated_runtime) -> None:
    _seed()
    assert _kald("") == set()                    # scope bevidst fjernet/tabt
    assert _kald(None) == set()                  # scope aldrig sat
    assert _kald("chat", user=None) == set()     # brugerkontekst tabt
    assert _kald("chat", override=True) == set()  # TOTP-override: kontrol, ikke data
    assert _kald("code", override=True) == set()
    assert _kald("chat") == {EGEN_CHAT}          # positiv kontrol: uden override er de der


def test_gyldige_chat_resumeer_skjules_ikke_af_nyere_code_resumeer(isolated_runtime) -> None:
    """GitHub-botten P2 paa PR 61: SQL-limit koerte FOER art-/ejerfiltrene, saa de
    N nyeste code-resumeer kunne skjule al gyldig chat-historik. 120 nyere
    code-resumeer ligger foran det ene gyldige chat-resume."""
    _mk("chat", "RES-GAMMEL-CHAT", ts="2026-01-01T10:00:00+00:00")
    for i in range(120):
        _mk("code", f"RES-CODE-{i}", ts=f"2026-02-01T10:{i % 60:02d}:00+00:00")

    tok = set_context(workspace_name="w", user_id=M, role="member")
    sc = set_tool_scope("chat")
    try:
        ud = build_previous_session_summaries(limit=1) or ""
    finally:
        reset_tool_scope(sc)
        reset_context(tok)
    assert "RES-GAMMEL-CHAT" in ud
    assert "RES-CODE-" not in ud


def test_paging_stopper_naar_der_ikke_er_flere_og_viser_ingen_ugyldige(isolated_runtime) -> None:
    for i in range(70):
        _mk("code", f"RES-CODE-{i}", ts=f"2026-02-01T10:{i % 60:02d}:00+00:00")
    _mk("chat", "RES-ANDEN", user=None, owner=B)      # kendt anden ejer
    _mk("chat", "RES-EJERLOES", user=None)            # ingen ejer
    assert _kald("chat") == set()                      # terminerer, ingen gyldige
