"""Laese-vejen: brugerens reaktioner skal naa prompten.

Bjørn 10/12-2026: «jeg har sat en på din besked, se om det er i din prompt?»
Det var den ikke — ``message_feedback`` blev kun laest af API-ruten der tegner
emojiet i hans visning. Disse tests vogter at linjen findes, at den bærer
hans emoji OG hvilket svar det sad på, og at den ligger i HALEN (cache-sikkert)
frem for i praefikset.
"""
from __future__ import annotations

import pytest


def _besked(mid: str, sid: str, uid: str, *, role: str = "assistant",
            content: str = "Et svar om mermaid-fixet.", created: str = "2026-12-10"):
    from core.runtime.db import connect

    with connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO chat_sessions "
            "(session_id,title,created_at,updated_at,owner_user_id) VALUES (?,?,?,?,?)",
            (sid, "Fixture", created, created, uid),
        )
        conn.execute(
            "INSERT INTO chat_messages "
            "(message_id,session_id,role,content,user_id,created_at) VALUES (?,?,?,?,?,?)",
            (mid, sid, role, content, uid, created),
        )
        conn.commit()


def _reaktion(mid: str, sid: str, uid: str, emoji: str):
    from core.runtime.db import connect
    from core.services.message_feedback import _sikr_tabel

    with connect() as conn:
        _sikr_tabel(conn)   # tabellen oprettes lazy — uden dette findes den ikke i en frisk db
        conn.execute(
            "INSERT INTO message_feedback "
            "(message_id,session_id,user_id,vote,reaction,created_at) VALUES (?,?,?,?,?,?)",
            (mid, sid, uid, "", emoji, "2026-12-10"),
        )
        conn.commit()


def test_uden_reaktion_er_linjen_ikke_til_stede(isolated_runtime):
    from core.services.user_reaction_feedback import user_reaction_line

    _besked("m-1", "s-1", "u-1")
    assert user_reaction_line("s-1") is None
    assert user_reaction_line("") is None
    assert user_reaction_line(None) is None


def test_reaktionen_naevner_emoji_og_svaret_den_sad_paa(isolated_runtime):
    from core.services.user_reaction_feedback import user_reaction_line

    _besked("m-1", "s-1", "u-1", content="## Mermaid-fixet\n\nDiagrammet fylder nu 94%.")
    _reaktion("m-1", "s-1", "u-1", "🙂")

    linje = user_reaction_line("s-1") or ""

    assert "🙂" in linje
    assert "Mermaid-fixet" in linje
    # Markdown-praefikset skal vaere strippet, ikke citeret raat
    assert "##" not in linje


def test_kun_reaktioner_paa_mine_svar_taelles(isolated_runtime):
    """En reaktion paa brugerens EGEN besked er ikke et svar paa mig."""
    from core.services.user_reaction_feedback import user_reaction_line

    _besked("m-assistant", "s-2", "u-1", content="Mit svar.")
    _besked("m-user", "s-2", "u-1", role="user", content="Hans besked.")
    _reaktion("m-assistant", "s-2", "u-1", "😀")
    _reaktion("m-user", "s-2", "u-1", "🤔")

    linje = user_reaction_line("s-2") or ""

    assert "😀" in linje
    assert "🤔" not in linje
    assert "Hans besked" not in linje


def test_linjen_ligger_i_halen_og_nar_begge_modes(isolated_runtime):
    from unittest.mock import patch

    from core.services.visible_chat_pragmatics import build_chat_mode_dynamic_tail

    _besked("m-1", "s-3", "u-1")
    _reaktion("m-1", "s-3", "u-1", "🙂")

    for scope in ("chat", "code"):
        with patch("core.tools.tool_scoping.current_tool_scope", return_value=scope):
            hale = build_chat_mode_dynamic_tail(
                "eksisterende hale", message="hej", session_id="s-3",
            )
        assert "eksisterende hale" in hale
        assert "🙂" in hale, f"reaktionen mangler i {scope}-halen"


def test_emojiet_er_udtryk_ikke_en_stemmeseddel(isolated_runtime):
    """Linjen maa ikke forme sig som feedback learning kan konsumere."""
    from core.services.user_reaction_feedback import user_reaction_line

    _besked("m-1", "s-4", "u-1")
    _reaktion("m-1", "s-4", "u-1", "😊")

    linje = (user_reaction_line("s-4") or "").lower()

    for forbudt in ("feedback", "score", "vurder", "rate", "stem"):
        assert forbudt not in linje
