"""«Tidligere samtaler» maa vise brugerens egne titler — og kun dem.

Maalt 28/12-2026: `build_conversation_continuity` kaldte
`list_chat_sessions(limit=...)`, men funktionen har ingen `limit`. TypeError'en
blev slugt af `except Exception: pass`, saa titel-blokken aldrig blev tegnet.
En naiv rettelse (fjern `limit`, behold kaldet uden `user_id`) ville vaere
vaerre end fejlen: `list_chat_sessions()` uden bruger returnerer ALLES.
"""
from __future__ import annotations

from core.identity.workspace_context import reset_context, set_context
from core.runtime.db import connect, session_summary_insert
from core.tools.tool_scoping import reset_tool_scope, set_tool_scope
from core.services.chat_sessions import (
    append_chat_message,
    create_chat_session,
    set_session_flags,
)
from core.services.continuity import build_conversation_continuity

MICHELLE = "1313522677369143429"
BJORN = "1246415163603816499"


def _samtale(titel: str, bruger: str, kind: str = "chat") -> str:
    sid = str(create_chat_session(title=titel, kind=kind)["id"])
    append_chat_message(session_id=sid, role="user", content="hej", user_id=bruger)
    return sid


def _resume(sid: str, tekst: str) -> None:
    """Et summary der er gammelt nok til at passere 5-minutters afkolingen."""
    session_summary_insert(session_id=sid, summary=tekst)
    with connect() as conn:
        conn.execute(
            "UPDATE session_summaries SET created_at = ? WHERE session_id = ?",
            ("2026-01-01T10:00:00+00:00", sid),
        )


def _som_michelle(scope: str = "chat", **kw):
    """Bygger blokken med Michelles bruger-kontekst og tool-scope — kun omkring kaldet."""
    token = set_context(workspace_name="michelle", user_id=MICHELLE, role="member")
    scope_token = set_tool_scope(scope)
    try:
        return build_conversation_continuity(**kw)
    finally:
        reset_tool_scope(scope_token)
        reset_context(token)


def test_egne_titler_tegnes_og_andres_goer_ikke(isolated_runtime) -> None:
    _samtale("Michelles rejse", MICHELLE)
    _samtale("Bjoerns deploy", BJORN)

    blok = _som_michelle(limit=3)

    assert blok is not None
    assert "Michelles rejse" in blok
    assert "Bjoerns deploy" not in blok


def test_limit_begraenser_antal_titler(isolated_runtime) -> None:
    for i in range(5):
        _samtale(f"Titel nummer {i}", MICHELLE)

    blok = _som_michelle(limit=2)

    assert blok is not None
    assert sum(f"Titel nummer {i}" in blok for i in range(5)) == 2


def test_uden_egne_samtaler_er_blokken_tom_ikke_alles(isolated_runtime) -> None:
    _samtale("Bjoerns deploy", BJORN)

    assert _som_michelle(limit=3) is None


def test_fejl_i_titel_trinnet_er_hoerbar(isolated_runtime, monkeypatch, caplog) -> None:
    """En slugt fejl var grunden til at blokken var doed i en maaned."""
    import core.services.chat_sessions as chat_sessions

    def _boom(**_kw):
        raise TypeError("unexpected keyword argument")

    monkeypatch.setattr(chat_sessions, "list_chat_sessions", _boom)

    with caplog.at_level("WARNING", logger="core.services.continuity"):
        assert _som_michelle(limit=3) is None

    assert any(
        "session titles failed" in r.getMessage() and r.exc_info for r in caplog.records
    )


def test_chat_tur_ser_ikke_code_titler_og_omvendt(isolated_runtime) -> None:
    _samtale("Chat om vejret", MICHELLE, kind="chat")
    _samtale("Code om deploy", MICHELLE, kind="code")

    chat = _som_michelle("chat", limit=3)
    code = _som_michelle("code", limit=3)

    assert chat is not None and code is not None
    assert "Chat om vejret" in chat and "Code om deploy" not in chat
    assert "Code om deploy" in code and "Chat om vejret" not in code


def test_ukendt_scope_faar_kun_chat_ikke_code(isolated_runtime) -> None:
    """Tom scope er «ser alt» andetsteds; her skal tvivl give det smalle."""
    _samtale("Chat om vejret", MICHELLE, kind="chat")
    _samtale("Code om deploy", MICHELLE, kind="code")

    blok = _som_michelle("", limit=3)

    assert blok is not None
    assert "Chat om vejret" in blok and "Code om deploy" not in blok


def test_resumeer_filtreres_paa_kind(isolated_runtime) -> None:
    _resume(_samtale("a", MICHELLE, kind="chat"), "Vi talte om vejret")
    _resume(_samtale("b", MICHELLE, kind="code"), "Vi rettede deployet")

    chat = _som_michelle("chat", limit=3)
    code = _som_michelle("code", limit=3)

    assert chat is not None and code is not None
    assert "Vi talte om vejret" in chat and "Vi rettede deployet" not in chat
    assert "Vi rettede deployet" in code and "Vi talte om vejret" not in code


def test_resume_uden_kendt_samtale_vises_ikke(isolated_runtime) -> None:
    """Et summary hvis samtale ikke findes, kan ikke placeres — og vises derfor ikke."""
    _resume("chat-findes-ikke", "Forældreløst resumé")

    assert _som_michelle("chat", limit=3) is None


def test_nyeste_titel_vinder_over_fastgjorte_gamle(isolated_runtime) -> None:
    """Listen sorterer fastgjorte FOERST (sidebar-raekkefoelge). «seneste foerst»
    skal vaere tid, ikke fastgoerelse: tre gamle fastgjorte maa ikke fortraenge
    den nyeste samtale (Codex-review paa PR 59)."""
    for i in range(3):
        sid = _samtale(f"Fastgjort {i}", MICHELLE)
        set_session_flags(sid, pinned=True)
    _samtale("Nyeste samtale", MICHELLE)

    blok = _som_michelle("chat", limit=3)

    assert blok is not None
    assert blok.splitlines()[0] == "## Tidligere samtaler (seneste først)"
    titler = [ln for ln in blok.splitlines() if ln.startswith("- **")]
    assert [t.split("**")[1] for t in titler] == [
        "Nyeste samtale", "Fastgjort 2", "Fastgjort 1",
    ]
