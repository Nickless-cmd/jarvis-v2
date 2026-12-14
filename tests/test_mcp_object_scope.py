"""Objekt-afgrænsning: kapabilitet til at KALDE et værktøj er ikke adgang til
at læse dets OBJEKTER.

MÅLT 2/12-2026 (før denne ændring): `jarvis_chat_history(session_id)` hentede
en vilkårlig session, `resource_chat_session` gjorde det samme, og
`jarvis_chat_sessions()` listede dem alle — uden at se på hvem der kaldte.
`chat.read` var derfor i praksis `chat.read.all` for enhver gyldig token.

Kontrakten der måles her:
  * `chat.read`      = principalens EGNE samtaler
  * `chat.read.all`  = alle (følger kun med `*`, dvs. owner)
  * ingen ejer       = owner-only (autonome runs er Jarvis' egne, ikke fælles)
  * søgning          = kræver `chat.read.all` (den rammer alle sessioner)
"""
from __future__ import annotations

import json

import pytest


# ── enhed: beslutningen ──────────────────────────────────────────────────


@pytest.mark.parametrize(
    "rolle,principal,ejer,forventet",
    [
        # owner må alt
        ("owner", "bjorn", "bjorn", True),
        ("owner", "bjorn", "mikkel", True),
        ("owner", "bjorn", "", True),
        # member må egne
        ("member", "mikkel", "mikkel", True),
        # ... men ikke andres — det er hele hullet
        ("member", "mikkel", "bjorn", False),
        # ... og ikke ustemplede (autonome runs)
        ("member", "mikkel", "", False),
        # guest har slet ikke chat.read
        ("guest", "gaest", "gaest", False),
        # ingen principal = fail-closed
        (None, None, "bjorn", False),
        ("", "", "bjorn", False),
        # ukendt rolle = fail-closed
        ("roegkage", "x", "x", False),
        # principal uden uid kan ikke matche en ejer
        ("member", None, "mikkel", False),
    ],
)
def test_objekt_afgraensning(rolle, principal, ejer, forventet) -> None:
    from core.services.mcp_capabilities import maa_laese_session

    tilladt, grund = maa_laese_session(rolle, principal, ejer)
    assert tilladt is forventet, f"rolle={rolle!r} principal={principal!r} ejer={ejer!r}: {grund}"
    if not forventet:
        assert grund, "en afvisning skal sige hvorfor"


@pytest.mark.parametrize(
    "rolle,forventet",
    [
        ("owner", True),
        ("member", False),  # må læse egne, ikke søge i alles
        ("guest", False),
        (None, False),
        ("", False),
    ],
)
def test_soegning_kraever_bred_adgang(rolle, forventet) -> None:
    from core.services.mcp_capabilities import maa_soege_i_samtaler

    assert maa_soege_i_samtaler(rolle) is forventet


def test_owner_har_chat_read_all_medlem_ikke() -> None:
    from core.services.mcp_capabilities import CHAT_READ_ALL, allowed

    assert allowed("owner", CHAT_READ_ALL) is True
    assert allowed("member", CHAT_READ_ALL) is False
    assert allowed("partner", CHAT_READ_ALL) is False


# ── integration: værktøjsfunktionen selv ─────────────────────────────────


@pytest.fixture
def _som_principal(monkeypatch):
    """Sæt principalen som auth-laget ville have sat den i request.state."""

    def _saet(uid: str | None, rolle: str | None):
        import apps.api.jarvis_api.mcp_server as srv

        monkeypatch.setattr(srv, "_principal_fra_request", lambda: (uid, rolle))

    return _saet


@pytest.fixture
def _samtaler(monkeypatch):
    """To samtaler med hver sin ejer — uden at røre den levende database."""
    import apps.api.jarvis_api.mcp_server as srv

    ejere = {"chat-bjorn": "bjorn", "chat-mikkel": "mikkel", "chat-auto": ""}

    def _get(sid):
        if sid not in ejere:
            return None
        return {"id": sid, "title": sid, "messages": [{"role": "user", "content": "hemmelig"}]}

    monkeypatch.setattr(srv, "get_chat_session", _get)
    monkeypatch.setattr(
        "core.services.chat_sessions.get_session_owner", lambda sid: ejere.get(sid)
    )
    return ejere


def test_member_kan_ikke_laese_bjorns_samtale(_som_principal, _samtaler) -> None:
    from apps.api.jarvis_api.mcp_server import jarvis_chat_history

    _som_principal("mikkel", "member")
    ud = json.loads(jarvis_chat_history("chat-bjorn"))
    assert "error" in ud, f"member fik Bjørns samtale: {ud}"
    assert "hemmelig" not in json.dumps(ud)


def test_member_kan_laese_sin_egen_samtale(_som_principal, _samtaler) -> None:
    from apps.api.jarvis_api.mcp_server import jarvis_chat_history

    _som_principal("mikkel", "member")
    ud = json.loads(jarvis_chat_history("chat-mikkel"))
    assert "error" not in ud
    assert ud["messages"][0]["content"] == "hemmelig"


def test_owner_kan_laese_enhver_samtale(_som_principal, _samtaler) -> None:
    from apps.api.jarvis_api.mcp_server import jarvis_chat_history

    _som_principal("bjorn", "owner")
    for sid in ("chat-bjorn", "chat-mikkel", "chat-auto"):
        ud = json.loads(jarvis_chat_history(sid))
        assert "error" not in ud, f"owner blev afvist på {sid}: {ud}"


def test_ustemplet_samtale_er_owner_only(_som_principal, _samtaler) -> None:
    from apps.api.jarvis_api.mcp_server import jarvis_chat_history

    _som_principal("mikkel", "member")
    ud = json.loads(jarvis_chat_history("chat-auto"))
    assert "error" in ud


def test_resource_har_samme_groense(_som_principal, _samtaler) -> None:
    from apps.api.jarvis_api.mcp_server import resource_chat_session

    _som_principal("mikkel", "member")
    assert "error" in json.loads(resource_chat_session("chat-bjorn"))
    assert "error" not in json.loads(resource_chat_session("chat-mikkel"))


def test_soegning_afvises_for_member(_som_principal, monkeypatch) -> None:
    import apps.api.jarvis_api.mcp_server as srv

    _som_principal("mikkel", "member")
    # Hvis søgningen nåede databasen, ville den ramme alle samtaler. Det må
    # den ikke kunne — så vi gør et DB-kald til en fejl vi kan se.
    monkeypatch.setattr(
        "core.runtime.db.connect",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("søgningen nåede DB")),
    )
    ud = json.loads(srv.jarvis_chat_search("hemmelig"))
    assert "error" in ud
    assert "autoriseret" in ud["error"]
