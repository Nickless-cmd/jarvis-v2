"""Reaktionen er ikke et svar: emojiet maa ikke ogsaa blive en assistent-besked.

Bjørn 10/12-2026: «den reaktion som du sætter lander osse som dit svar. selv om
du ikk producere et svar».

Maalt i `chat_messages` foer rettelsen: tre assistent-raekker havde `content` =
praecis det satte emoji, og hver bar en `text`-blok med samme tegn. Emojiet var
altsaa turens tekst, skrevet oveni den reaktion der allerede stod paa brugerens
besked — brugeren fik det samme tegn to steder.

Vaernet sidder i `_persist_session_assistant_message`, som er det ene punkt ALLE
assistent-beskeder passerer. Det dropper teksten NAAR den er praecis det emoji
turen selv satte som reaktion. Alt andet gemmes uaendret.
"""
from __future__ import annotations

import pytest

from core.services import visible_runs_outcomes as vro


class _Run:
    run_id = "visible-test-reaktion"
    session_id = "chat-reaktion-test"
    started_at = "2026-12-10T13:00:00+00:00"
    autonomous = False
    user_message = "saet en emoji"


def _sikr_session(session_id: str, uid: str = "u-1"):
    """`append_chat_message` rejser hvis sessionen ikke findes — opret den."""
    from core.runtime.db import connect

    with connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO chat_sessions "
            "(session_id, title, created_at, updated_at, owner_user_id) "
            "VALUES (?,?,?,?,?)",
            (session_id, "Fixture", "2026-12-10", "2026-12-10", uid),
        )
        conn.commit()


def _gem_reaktion(session_id: str, emoji: str, created_at: str = "2026-12-10T13:00:05+00:00"):
    from core.runtime.db import connect
    from core.services.message_feedback import _sikr_tabel

    _sikr_session(session_id)
    with connect() as conn:
        _sikr_tabel(conn)
        conn.execute(
            "INSERT INTO message_reaction_events "
            "(message_id, session_id, scope_user_id, actor_kind, actor_id, "
            " direction, reaction, revision, event_kind, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            ("message-bruger-1", session_id, "u-1", "assistant", "jarvis",
             "jarvis_to_human", emoji, 1, "set", created_at),
        )
        conn.commit()


def _assistent_antal(session_id: str) -> int:
    from core.runtime.db import connect

    with connect() as conn:
        return int(conn.execute(
            "SELECT count(*) FROM chat_messages WHERE session_id = ? AND role = 'assistant'",
            (session_id,),
        ).fetchone()[0])


def test_emojiet_gemmes_ikke_som_svar(isolated_runtime):
    """Det satte emoji alene maa ikke blive en assistent-besked."""
    _gem_reaktion("chat-reaktion-test", "🤔")
    for _ in range(3):
        vro._persist_session_assistant_message(_Run(), "🤔")
    assert _assistent_antal("chat-reaktion-test") == 0


def test_et_rigtigt_svar_gemmes_stadig(isolated_runtime):
    """Vaernet maa kun ramme praecis emojiet — ikke svar der indeholder det."""
    _gem_reaktion("chat-reaktion-test", "🤔")
    vro._persist_session_assistant_message(_Run(), "Jeg har målt det, og svaret er nej.")
    assert _assistent_antal("chat-reaktion-test") == 1


def test_emoji_uden_reaktion_gemmes(isolated_runtime):
    """Et emoji-svar uden en reaktion bag sig er et svar og skal bevares."""
    _sikr_session("chat-reaktion-test")
    vro._persist_session_assistant_message(_Run(), "🙂")
    assert _assistent_antal("chat-reaktion-test") == 1


def test_reaktion_fra_en_TIDLIGERE_tur_rammer_ikke(isolated_runtime):
    """Kun reaktioner sat i DENNE koersel tæller — ikke en fra en tidligere tur."""
    _gem_reaktion("chat-reaktion-test", "🤔", created_at="2026-12-09T10:00:00+00:00")
    vro._persist_session_assistant_message(_Run(), "🤔")
    assert _assistent_antal("chat-reaktion-test") == 1


def test_andet_emoji_end_det_satte_rammes_ikke(isolated_runtime):
    """Vaernet matcher praecis det satte tegn, ikke 'et eller andet emoji'."""
    _gem_reaktion("chat-reaktion-test", "🤔")
    vro._persist_session_assistant_message(_Run(), "😄")
    assert _assistent_antal("chat-reaktion-test") == 1
