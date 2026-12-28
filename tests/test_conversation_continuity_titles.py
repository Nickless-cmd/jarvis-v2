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
from core.services import override_store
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


def _uden_bruger(scope: str = "chat", **kw):
    """Bygger blokken med tool-scope men UDEN brugerkontekst (tabt ContextVar)."""
    scope_token = set_tool_scope(scope)
    try:
        return build_conversation_continuity(**kw)
    finally:
        reset_tool_scope(scope_token)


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


def test_tom_eller_ukendt_scope_giver_ingen_privat_historik(isolated_runtime) -> None:
    """Tom scope kan vaere et tabt scope. Det kan ikke skelnes fra et
    bekraeftet Chat-run, saa i tvivl udelades privat historik (review 28/12)."""
    _samtale("Chat om vejret", MICHELLE, kind="chat")
    _samtale("Code om deploy", MICHELLE, kind="code")
    _resume(_samtale("a", MICHELLE, kind="chat"), "Vi talte om vejret")

    for scope in ("", "cowork", "CHAT-ish"):
        assert _som_michelle(scope, limit=3) is None, scope


def test_scope_der_ikke_kan_laeses_giver_ingen_privat_historik(
    isolated_runtime, monkeypatch, caplog
) -> None:
    import core.tools.tool_scoping as tool_scoping

    def _boom():
        raise RuntimeError("scope ulaeselig")

    monkeypatch.setattr(tool_scoping, "current_tool_scope", _boom)
    _samtale("Chat om vejret", MICHELLE, kind="chat")

    with caplog.at_level("WARNING", logger="core.services.continuity"):
        assert _som_michelle("chat", limit=3) is None

    assert any("tool scope unreadable" in r.getMessage() for r in caplog.records)


def test_uden_brugerkontekst_er_blokken_tom_ogsaa_med_resumeer(isolated_runtime) -> None:
    """Tabt brugerkontekst: scope_uid() falder tilbage til ejeren, og
    session_summary_recent returnerer ALLE brugeres resumeer naar uid er tom.
    Blokken skal derfor kraeve en eksplicit bruger og ellers vaere tom."""
    _samtale("Bjoerns deploy", BJORN, kind="chat")
    _resume(_samtale("c", BJORN, kind="chat"), "Bjoerns private resume")
    _resume(_samtale("d", MICHELLE, kind="chat"), "Michelles private resume")

    assert _uden_bruger("chat", limit=3) is None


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


def _session_med_ejerstempel(titel: str, ejer: str, kind: str, resume: str) -> str:
    """Samtale med ET eksplicit ejerstempel men beskeder UDEN bruger-id —
    Codex' genprøve-tilfaelde paa PR 59 (kendt anden ejer, ikke legacy)."""
    sid = str(create_chat_session(title=titel, kind=kind)["id"])
    append_chat_message(session_id=sid, role="user", content="hej")
    with connect() as conn:
        conn.execute(
            "UPDATE chat_sessions SET owner_user_id = ? WHERE session_id = ?",
            (ejer, sid),
        )
    _resume(sid, resume)
    return sid


def test_resume_med_kendt_anden_ejer_udelades_i_chat_og_code(isolated_runtime) -> None:
    for kind in ("chat", "code"):
        _session_med_ejerstempel(f"Bjoerns {kind}", BJORN, kind, f"Bjoerns {kind}-resume")
        _session_med_ejerstempel(f"Egen {kind}", MICHELLE, kind, f"Eget {kind}-resume")

    for scope in ("chat", "code"):
        blok = _som_michelle(scope, limit=3)
        assert blok is not None, scope
        assert f"Eget {scope}-resume" in blok, scope
        assert "Bjoerns" not in blok, scope


def _som_bruger(user: str, role: str, scope: str, **kw):
    token = set_context(workspace_name="w-" + user[-4:], user_id=user, role=role)
    scope_token = set_tool_scope(scope)
    try:
        return build_conversation_continuity(**kw)
    finally:
        reset_tool_scope(scope_token)
        reset_context(token)


def test_ejerloest_resume_udelades_for_alle_men_raekken_bevares(isolated_runtime) -> None:
    """Bjoerns/ChatGPTs valg B (28/12-2026): resumeer UDEN verificerbar ejer
    kommer aldrig i automatisk kontekst — hverken hos medlem eller ejer, hverken
    i chat eller code — og raekken bliver liggende UAENDRET i databasen."""
    from core.runtime.db import session_summary_for_session

    ejerloes = str(create_chat_session(title="Gammel")["id"])
    append_chat_message(session_id=ejerloes, role="user", content="gammel")  # ingen stempel
    _resume(ejerloes, "Ejerloest gammelt resume")
    for kind in ("chat", "code"):  # positiv kontrol: egne, ejermaerkede resumeer virker
        _resume(_samtale(f"Egen {kind}", MICHELLE, kind=kind), f"Eget {kind}-resume")
        _resume(_samtale(f"Ejer {kind}", BJORN, kind=kind), f"Ejerens {kind}-resume")

    for scope in ("chat", "code"):
        member = _som_bruger(MICHELLE, "member", scope, limit=5)
        owner = _som_bruger(BJORN, "owner", scope, limit=5)
        assert member is not None and f"Eget {scope}-resume" in member, scope
        assert owner is not None and f"Ejerens {scope}-resume" in owner, scope
        assert "Ejerloest gammelt resume" not in member, scope
        assert "Ejerloest gammelt resume" not in owner, scope

    # Raekken er uroert: ingen sletning, ingen backfill, ingen tildeling af ejer.
    raekke = session_summary_for_session(ejerloes)
    assert raekke is not None and raekke["summary"] == "Ejerloest gammelt resume"
    from core.services.chat_sessions import get_session_owner
    assert not get_session_owner(ejerloes)



def _under_override(scope: str, **kw):
    """Medlemmets session med AKTIV TOTP-override (rigtig override_store, ingen monkeypatch)."""
    override_store.grant("sess-override")
    token = set_context(
        workspace_name="michelle", user_id=MICHELLE, role="member",
        session_id="sess-override",
    )
    scope_token = set_tool_scope(scope)
    try:
        return build_conversation_continuity(**kw)
    finally:
        reset_tool_scope(scope_token)
        reset_context(token)
        override_store.revoke("sess-override")


def test_override_giver_kontrol_men_aldrig_medlemmets_private_historik(
    isolated_runtime,
) -> None:
    """§6.5: TOTP-override giver Bjoern KONTROL, ikke data. Michelles session
    med aktiv override maa hverken vise hendes titler eller resumeer — i begge
    modes (Codex-bot P1 paa PR 60, b2af4ba9a)."""
    for kind in ("chat", "code"):
        _resume(_samtale(f"Michelles {kind}", MICHELLE, kind=kind), f"Michelles {kind}-resume")

    for scope in ("chat", "code"):
        assert _under_override(scope, limit=3) is None, scope
        # Positiv kontrol: uden override er historikken der — testen maaler altsaa override.
        uden = _som_michelle(scope, limit=3)
        assert uden is not None and f"Michelles {scope}-resume" in uden, scope
