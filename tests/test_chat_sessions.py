"""Tests for recent_chat_session_messages_by_user_turns.

Background (2026-06-09): den gamle row-baserede limit gjorde at i tool-tunge
agentic sessions endte ~90% af slots med at være tool-rows, så kun få ægte
user/assistant turns nåede ud i prompt'en. Den nye user-turn-anchored
variant garanterer N reelle samtale-runder.
"""
from __future__ import annotations

import pytest


@pytest.fixture()
def _populated_session(isolated_runtime):
    """Seed en session med kontrolleret blanding af roles."""
    from core.services.chat_sessions import append_chat_message, create_chat_session

    sess = create_chat_session(title="paired-test")
    sid = str(sess.get("session_id") or sess.get("id"))

    # 5 user-turns, hver med 1 assistant + 8 tool messages (typisk agentic)
    for turn in range(5):
        append_chat_message(session_id=sid, role="user", content=f"u{turn}")
        append_chat_message(session_id=sid, role="assistant", content=f"a{turn}")
        for t in range(8):
            append_chat_message(
                session_id=sid, role="tool", content=f"[bash]: t{turn}.{t}"
            )
    return sid


def test_paired_returns_only_requested_turns(_populated_session) -> None:
    """user_turns=2 → kun de 2 sidste user-turns og deres followups."""
    from core.services.chat_sessions import (
        recent_chat_session_messages_by_user_turns,
    )

    msgs = recent_chat_session_messages_by_user_turns(
        _populated_session, user_turns=2
    )
    user_contents = [m["content"] for m in msgs if m["role"] == "user"]
    assert user_contents == ["u3", "u4"]
    # Hver user-turn har 1 assistant + 8 tool messages = 9 followups
    # Plus 2 user messages selv = 20 total
    assert len(msgs) == 20


def test_paired_more_turns_than_available(_populated_session) -> None:
    """Anmodes om flere user-turns end der findes → returnér alt."""
    from core.services.chat_sessions import (
        recent_chat_session_messages_by_user_turns,
    )

    msgs = recent_chat_session_messages_by_user_turns(
        _populated_session, user_turns=999
    )
    user_contents = [m["content"] for m in msgs if m["role"] == "user"]
    assert user_contents == ["u0", "u1", "u2", "u3", "u4"]


def test_paired_excludes_compact_markers(_populated_session) -> None:
    """compact_marker rows skal ikke med selv inden for anchor-vinduet."""
    from core.services.chat_sessions import (
        append_chat_message,
        recent_chat_session_messages_by_user_turns,
    )

    append_chat_message(
        session_id=_populated_session,
        role="compact_marker",
        content="[compacted summary]",
    )
    append_chat_message(session_id=_populated_session, role="user", content="u5")
    append_chat_message(session_id=_populated_session, role="assistant", content="a5")

    msgs = recent_chat_session_messages_by_user_turns(
        _populated_session, user_turns=2
    )
    roles = [m["role"] for m in msgs]
    assert "compact_marker" not in roles


def test_paired_returns_chronological_order(_populated_session) -> None:
    """Resultat skal være ældste-først (chronological)."""
    from core.services.chat_sessions import (
        recent_chat_session_messages_by_user_turns,
    )

    msgs = recent_chat_session_messages_by_user_turns(
        _populated_session, user_turns=3
    )
    user_contents = [m["content"] for m in msgs if m["role"] == "user"]
    assert user_contents == sorted(user_contents)  # u2, u3, u4


def test_paired_empty_session(isolated_runtime) -> None:
    """Ingen beskeder → tom liste."""
    from core.services.chat_sessions import (
        recent_chat_session_messages_by_user_turns,
    )

    assert recent_chat_session_messages_by_user_turns("nonexistent", user_turns=10) == []


def test_since_last_compact_returns_all_when_no_marker(isolated_runtime) -> None:
    """Uden compact_marker → hele session (op til safety cap)."""
    from core.services.chat_sessions import (
        append_chat_message,
        chat_session_messages_since_last_compact,
        create_chat_session,
    )
    sess = create_chat_session(title="grow-test")
    sid = str(sess.get("session_id") or sess.get("id"))
    for i in range(5):
        append_chat_message(session_id=sid, role="user", content=f"u{i}")
        append_chat_message(session_id=sid, role="assistant", content=f"a{i}")
    msgs = chat_session_messages_since_last_compact(sid)
    contents = [m["content"] for m in msgs]
    assert contents == ["u0", "a0", "u1", "a1", "u2", "a2", "u3", "a3", "u4", "a4"]


def test_since_last_compact_returns_only_after_marker(isolated_runtime) -> None:
    """Med compact_marker → kun beskeder efter marker."""
    from core.services.chat_sessions import (
        append_chat_message,
        chat_session_messages_since_last_compact,
        create_chat_session,
    )
    sess = create_chat_session(title="grow-test")
    sid = str(sess.get("session_id") or sess.get("id"))
    for i in range(3):
        append_chat_message(session_id=sid, role="user", content=f"old-u{i}")
        append_chat_message(session_id=sid, role="assistant", content=f"old-a{i}")
    append_chat_message(session_id=sid, role="compact_marker", content="[compact]")
    for i in range(3):
        append_chat_message(session_id=sid, role="user", content=f"new-u{i}")
        append_chat_message(session_id=sid, role="assistant", content=f"new-a{i}")

    msgs = chat_session_messages_since_last_compact(sid)
    contents = [m["content"] for m in msgs]
    assert all("old-" not in c for c in contents)
    assert "[compact]" not in contents
    assert contents == ["new-u0", "new-a0", "new-u1", "new-a1", "new-u2", "new-a2"]


def test_since_last_compact_empty_session(isolated_runtime) -> None:
    """Ingen beskeder → tom liste."""
    from core.services.chat_sessions import chat_session_messages_since_last_compact
    assert chat_session_messages_since_last_compact("nonexistent") == []


def test_paired_demonstrates_old_bug_avoided(isolated_runtime) -> None:
    """Den oprindelige bug: row-limit=60 i en session med 10 tool/svar
    gav kun ~6 user-turns. Den nye paired-variant garanterer 30 user-turns
    selv hvis det betyder mange rows.
    """
    from core.services.chat_sessions import (
        append_chat_message,
        create_chat_session,
        recent_chat_session_messages,
        recent_chat_session_messages_by_user_turns,
    )

    sess = create_chat_session(title="bug-demo")
    sid = str(sess.get("session_id") or sess.get("id"))
    for turn in range(30):
        append_chat_message(session_id=sid, role="user", content=f"u{turn}")
        append_chat_message(session_id=sid, role="assistant", content=f"a{turn}")
        for t in range(8):
            append_chat_message(
                session_id=sid, role="tool", content=f"[bash]: t{turn}.{t}"
            )

    # Gammel adfærd: 60 rows → få user-turns
    old = recent_chat_session_messages(sid, limit=60)
    old_user_count = sum(1 for m in old if m["role"] == "user")
    assert old_user_count <= 6, f"baseline check: gammel adfærd burde give ≤6 (fik {old_user_count})"

    # Ny adfærd: 30 user-turns garanteret
    new = recent_chat_session_messages_by_user_turns(sid, user_turns=30)
    new_user_count = sum(1 for m in new if m["role"] == "user")
    assert new_user_count == 30


# ---------------------------------------------------------------------------
# search_chat_sessions (#5 — søg i chat/sessioner)
# ---------------------------------------------------------------------------
def test_make_snippet_centers_on_match():
    from core.services.chat_sessions import _make_snippet
    long = "intro " * 30 + "den hemmelige NØGLE her " + "outro " * 30
    snip = _make_snippet(long, "nøgle")
    assert "NØGLE" in snip
    assert snip.startswith("…") and snip.endswith("…")


def test_make_snippet_no_match_truncates():
    from core.services.chat_sessions import _make_snippet
    assert _make_snippet("kort tekst", "findesikke") == "kort tekst"


def test_search_matches_message_content(isolated_runtime):
    from core.services.chat_sessions import (
        create_chat_session, append_chat_message, search_chat_sessions,
    )
    s = create_chat_session(title="Tilfældig titel")
    sid = str(s.get("session_id") or s.get("id"))
    append_chat_message(session_id=sid, role="user", content="Lad os tale om kvantemekanik")
    append_chat_message(session_id=sid, role="assistant", content="Gerne!")

    res = search_chat_sessions("kvantemekanik")
    ids = [r["session_id"] for r in res]
    assert sid in ids
    hit = next(r for r in res if r["session_id"] == sid)
    assert "kvantemekanik" in hit["snippet"].lower()


def test_search_matches_title(isolated_runtime):
    from core.services.chat_sessions import create_chat_session, search_chat_sessions
    s = create_chat_session(title="Møde med Mikkel")
    sid = str(s.get("session_id") or s.get("id"))
    res = search_chat_sessions("mikkel")
    assert sid in [r["session_id"] for r in res]


def test_search_empty_query_returns_empty(isolated_runtime):
    from core.services.chat_sessions import search_chat_sessions
    assert search_chat_sessions("") == []
    assert search_chat_sessions("   ") == []


def test_search_no_match(isolated_runtime):
    from core.services.chat_sessions import (
        create_chat_session, append_chat_message, search_chat_sessions,
    )
    s = create_chat_session(title="Noget")
    sid = str(s.get("session_id") or s.get("id"))
    append_chat_message(session_id=sid, role="user", content="hej verden")
    assert search_chat_sessions("zzzfindesikkezzz") == []


def test_create_session_with_workspace(isolated_runtime):
    from core.services.chat_sessions import create_chat_session, get_chat_session
    s = create_chat_session(title="kode", workspace_kind="container", workspace_root="core")
    sid = str(s.get("session_id") or s.get("id"))
    full = get_chat_session(sid)
    assert full["workspace_kind"] == "container"
    assert full["workspace_root"] == "core"


def test_set_session_workspace(isolated_runtime):
    from core.services.chat_sessions import create_chat_session, set_session_workspace, get_chat_session
    s = create_chat_session(title="x")
    sid = str(s.get("session_id") or s.get("id"))
    set_session_workspace(sid, kind="workstation", root="/home/bs/proj")
    full = get_chat_session(sid)
    assert full["workspace_kind"] == "workstation"
    assert full["workspace_root"] == "/home/bs/proj"


def test_recent_user_message_texts_gaar_paa_tvaers_af_sessioner(tmp_path, monkeypatch):
    """Ordstatistikken skal se hele hans sprog, ikke én samtale.

    Korte beskeder («ok», «kør») sorteres fra i forespørgslen: de bidrager
    ingen ord der betyder noget, men tæller med i nævneren og skævvrider
    hyppighederne.
    """
    from core.services.chat_sessions import (
        append_chat_message, create_chat_session, recent_user_message_texts,
    )

    sa = create_chat_session(title="a"); sb = create_chat_session(title="b")
    a = str(sa.get("session_id") or sa.get("id"))
    b = str(sb.get("session_id") or sb.get("id"))

    append_chat_message(session_id=a, role="user",
                        content="det her er en rigtig lang nok besked om noget")
    append_chat_message(session_id=b, role="user",
                        content="og her er en anden besked fra en anden session")
    append_chat_message(session_id=b, role="user", content="ok")
    append_chat_message(session_id=b, role="assistant",
                        content="et svar der ikke skal taelle med her")

    t = recent_user_message_texts(limit=50)
    assert any("anden session" in x for x in t)
    assert any("rigtig lang nok" in x for x in t)
    assert "ok" not in t
    assert not any("et svar der ikke skal" in x for x in t)


# ---------------------------------------------------------------------------
# Auto-navngivning (8/9-2026)
#
# Bjørn: «sessionerne hedder ny samtale eller kode session istedet for de bliver
# navngivet ved første besked». `rename_chat_session` fandtes, men blev kun kaldt
# fra en manuel API-rute — så hver chat-session hed «Ny samtale», også den med
# 683 beskeder. Sidepanelet blev en liste af identiske navne.
# ---------------------------------------------------------------------------

def _sess(titel):
    from core.services.chat_sessions import create_chat_session
    s = create_chat_session(title=titel)
    return str(s.get("session_id") or s.get("id"))


def test_foerste_brugerbesked_doeber_sessionen():
    from core.services.chat_sessions import (
        append_chat_message, get_chat_session,
    )

    sid = _sess("Ny samtale")
    append_chat_message(session_id=sid, role="user",
                        content="kan du kigge på gaten der blokerer mine skrivninger?")
    assert "gaten der blokerer" in str(get_chat_session(sid)["title"])


def test_kun_den_FOERSTE_besked_doeber():
    """Ellers ville titlen skifte hver gang han skrev noget."""
    from core.services.chat_sessions import (
        append_chat_message, get_chat_session,
    )

    sid = _sess("Ny samtale")
    append_chat_message(session_id=sid, role="user", content="første besked her")
    append_chat_message(session_id=sid, role="user", content="en helt anden ting bagefter")
    assert "første besked" in str(get_chat_session(sid)["title"])


def test_en_titel_brugeren_selv_har_valgt_roeres_ikke():
    from core.services.chat_sessions import (
        append_chat_message, get_chat_session,
    )

    sid = _sess("Backup-projektet")
    append_chat_message(session_id=sid, role="user", content="noget helt andet")
    assert get_chat_session(sid)["title"] == "Backup-projektet"


def test_maskin_titler_med_betydning_roeres_ikke():
    """«Autonom · Hjerteslag · 2026-09-04» og «💭 Proaktive spørgsmål» siger
    allerede hvad sessionen er — de skal ikke omdøbes af deres indhold."""
    from core.services.chat_sessions import (
        append_chat_message, get_chat_session,
    )

    for titel in ("Autonom · Hjerteslag · 2026-09-04", "💭 Proaktive spørgsmål"):
        sid = _sess(titel)
        append_chat_message(session_id=sid, role="user", content="et eller andet indhold")
        assert get_chat_session(sid)["title"] == titel


def test_assistentens_svar_doeber_ikke():
    from core.services.chat_sessions import (
        append_chat_message, get_chat_session,
    )

    sid = _sess("Ny samtale")
    append_chat_message(session_id=sid, role="assistant", content="jeg svarer noget her")
    assert get_chat_session(sid)["title"] == "Ny samtale"


def test_navngivningen_kan_ikke_braekke_en_besked():
    """En session uden navn er et skønhedsproblem; en brækket besked-gemning
    er det ikke. (Fangede en NameError: modulet havde ingen logger.)"""
    from core.services.chat_sessions import _navngiv_fra_foerste_besked

    _navngiv_fra_foerste_besked("session-der-ikke-findes", "hej")
    _navngiv_fra_foerste_besked("", "hej")


def test_beskeden_overlever_en_KORTVARIGT_optaget_base(isolated_runtime, monkeypatch):
    """Fanget i en testkørsel 20/9-2026: «sqlite3.OperationalError: database is
    locked» på selve INSERT'en i `append_chat_message`. I drift ville samme
    fejl koste Bjørn hans besked — funktionen siger selv, at det er det værste
    udfald, værre end en manglende projektions-række.

    Låsen rammer præcis dén sætning der fejlede i virkeligheden, og kun første
    gang. Uden genforsøget er beskeden væk.
    """
    import sqlite3
    from core.services import chat_sessions as cs

    sess = cs.create_chat_session(title="laast")
    sid = str(sess.get("session_id") or sess.get("id"))

    aegte_connect = cs.connect
    ramt = {"n": 0}

    class _Laast:
        def __init__(self, conn):
            self._conn = conn

        def execute(self, sql, *a, **kw):
            if "INSERT INTO chat_messages" in str(sql) and ramt["n"] == 0:
                ramt["n"] += 1
                raise sqlite3.OperationalError("database is locked")
            return self._conn.execute(sql, *a, **kw)

        def __getattr__(self, navn):
            return getattr(self._conn, navn)

    class _Forbindelse:
        def __enter__(self):
            self._ydre = aegte_connect()
            return _Laast(self._ydre.__enter__())

        def __exit__(self, *a):
            return self._ydre.__exit__(*a)

    monkeypatch.setattr(cs, "connect", lambda: _Forbindelse())
    besked = cs.append_chat_message(session_id=sid, role="user", content="vigtig besked")

    assert ramt["n"] == 1, "låsen ramte ikke INSERT'en"
    assert besked["content"] == "vigtig besked"
    gemt = cs.get_chat_session(sid)
    assert [m["content"] for m in gemt["messages"]] == ["vigtig besked"], \
        "beskeden gik tabt på en kortvarigt optaget base"


def test_get_message_content_afviser_uscopet_opslag(isolated_runtime) -> None:
    """P1: opslag uden session/ejer afvises — scope er påkrævet."""
    from core.services import chat_sessions as cs

    sess = cs.create_chat_session(title="scopet-opslag")
    sid = str(sess.get("session_id") or sess.get("id"))
    besked = cs.append_chat_message(
        session_id=sid, role="assistant", content="hemmelig tekst"
    )
    mid = str(besked.get("id") or "")
    assert mid

    assert cs.get_message_content(mid) is None, "uscopet opslag må ikke læse indhold"
    assert cs.get_message_content(mid, session_id=sid) == "hemmelig tekst"
    assert cs.get_message_content(mid, session_id="fremmed-session") is None
