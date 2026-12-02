"""A3 — principal mandate: runtime authority is not transport access.

Measured 2/12-2026 (GPT's review of `4138f67f6b44`): `jarvis_chat` authorised
`chat.run` on the ROLE in the capability gate and then handed the call to
`start_visible_run(approval_mode="trust")`. `trust` becomes `trust_all=True`,
so every tool call inside the run was auto-approved regardless of who started
it. Two further holes sat in the same function: `_MCP_SESSION_ID` was a module
global shared by every principal, and a client-supplied `session_id` went
straight into the run with no object check.

These tests are discriminating: each one is written so that the OLD behaviour
fails it. A green result here is evidence about the specific decision, not
about the module importing cleanly.
"""
from __future__ import annotations

import pytest

from core.services.principal_mandate import (
    may_delegate_to,
    resolve,
    runtime_authority,
)

OWNER = "1246415163603816499"
MEMBER = "238975101381378048"


# ---------------------------------------------------------------------------
# Resolution — fail-closed, never a fallback to owner or trust_all
# ---------------------------------------------------------------------------


def test_owner_faar_trust() -> None:
    m = resolve(OWNER, "owner")
    assert m is not None
    assert runtime_authority(m) == "trust"


def test_member_faar_ask_ikke_trust() -> None:
    """Det konkrete hul: et member-token fik `trust_all` gennem den hardcodede
    `approval_mode="trust"`. Nu må memberens run spørge."""
    m = resolve(MEMBER, "member")
    assert m is not None
    assert runtime_authority(m) == "ask", "member må ikke få trust_all"


def test_guest_afvises() -> None:
    m = resolve("en-guest", "guest")
    assert m is not None
    assert runtime_authority(m) == "", "guest må ikke kunne starte et run"


def test_uden_identitet_afvises_selv_for_owner() -> None:
    """En rolle er et krav, ikke en person. Uden uid er der ingen principal —
    og så må rollen alene ikke bære myndigheden."""
    assert resolve(None, "owner") is None
    assert resolve("", "owner") is None


def test_ukendt_rolle_afvises() -> None:
    assert resolve("et-id", "superadmin") is None
    assert resolve("et-id", "") is None


# ---------------------------------------------------------------------------
# A role is a ceiling, not a starting point
# ---------------------------------------------------------------------------


def test_eksplicit_mandat_kan_ikke_forfremme_guest(monkeypatch) -> None:
    """Negativ kontrol: selv hvis nogen skriver et guest-id i mandat-tabellen
    med `trust`, må rollens loft holde. Ellers ville tabellen være en anden
    autorisationsvej end kapabilitetskortet."""
    from core.services import principal_mandate as pm

    monkeypatch.setitem(
        pm.PRINCIPAL_MANDATES, "en-guest", {"runtime_authority": "trust"}
    )
    m = pm.resolve("en-guest", "guest")
    assert m is not None
    assert pm.runtime_authority(m) == "", "et guest-id må ikke kunne forfremmes"


def test_eksplicit_mandat_kan_indsnaevre_owner(monkeypatch) -> None:
    """Den anden retning: et mandat må GERNE nedsætte en owners myndighed —
    ellers er der ingen vej til at tilbagekalde den."""
    from core.services import principal_mandate as pm

    monkeypatch.setitem(
        pm.PRINCIPAL_MANDATES, OWNER, {"kind": "human", "runtime_authority": "ask"}
    )
    m = pm.resolve(OWNER, "owner")
    assert m is not None
    assert pm.runtime_authority(m) == "ask"


# ---------------------------------------------------------------------------
# Delegation — an agent mandate must fit inside the principal's ceiling
# ---------------------------------------------------------------------------


def test_owner_kan_delegere_indtil_sit_loft() -> None:
    m = resolve(OWNER, "owner")
    assert may_delegate_to(m, {"granted_side_effect": "worktree-write"})[0] is True


def test_member_kan_ikke_delegere() -> None:
    m = resolve(MEMBER, "member")
    ok, grund = may_delegate_to(m, {"granted_side_effect": "read"})
    assert ok is False, "member må ikke starte agenter"
    assert "delegering" in grund


def test_agent_mandat_over_principalens_loft_afvises(monkeypatch) -> None:
    """En principal med `read`-loft må ikke starte en agent der skriver."""
    from core.services import principal_mandate as pm

    monkeypatch.setitem(
        pm.PRINCIPAL_MANDATES,
        OWNER,
        {"kind": "human", "runtime_authority": "trust", "delegation": "any",
         "max_side_effect": "read"},
    )
    m = pm.resolve(OWNER, "owner")
    ok, grund = pm.may_delegate_to(m, {"granted_side_effect": "host-write"})
    assert ok is False
    assert "loft" in grund


def test_agent_uden_mandat_afvises() -> None:
    """Et assignment uden deklareret loft er ikke en delegering denne kontrakt
    kan autorisere — fail-closed, ikke «antag read»."""
    m = resolve(OWNER, "owner")
    ok, grund = may_delegate_to(m, None)
    assert ok is False
    assert "uden mandat" in grund


# ---------------------------------------------------------------------------
# Session identity — one default MCP session per principal
# ---------------------------------------------------------------------------


def test_to_principaler_faar_hver_sin_mcp_samtale(monkeypatch) -> None:
    """Det målte hul: `_MCP_SESSION_ID` var en modul-global, så to principaler
    der kaldte uden `session_id` delte samtale, historik og kontekst."""
    import apps.api.jarvis_api.mcp_server as ms

    oprettede: list[dict] = []

    def _fake_create(*, title: str = "New chat", **kw):
        sid = f"chat-{len(oprettede)}"
        oprettede.append({"session_id": sid, "owner": ms.__dict__.get("_stamp")})
        return {"session_id": sid}

    monkeypatch.setattr(ms, "create_chat_session", _fake_create)
    monkeypatch.setattr(ms, "get_chat_session", lambda sid: {"session_id": sid})
    monkeypatch.setattr(ms, "_MCP_SESSION_IDS", {})

    a = ms._get_or_create_mcp_session("principal-a")
    b = ms._get_or_create_mcp_session("principal-b")
    a_igen = ms._get_or_create_mcp_session("principal-a")

    assert a != b, "to principaler må ikke dele en default MCP-samtale"
    assert a_igen == a, "samme principal skal genbruge sin egen samtale"


def test_mcp_samtale_kraever_principal() -> None:
    import apps.api.jarvis_api.mcp_server as ms

    with pytest.raises(ValueError):
        ms._get_or_create_mcp_session("")


# ---------------------------------------------------------------------------
# jarvis_chat — fail-closed uden principal
# ---------------------------------------------------------------------------


def test_jarvis_chat_afvises_uden_for_principal() -> None:
    """Uden HTTP-kontekst er der ingen verificeret principal. Før ændringen
    gik kaldet videre til `_get_or_create_mcp_session()` og startede et run med
    `trust_all`; nu skal det afvises før noget som helst starter."""
    import apps.api.jarvis_api.mcp_server as ms

    with pytest.raises(Exception) as exc:
        ms.jarvis_chat("hej")
    tekst = str(exc.value)
    assert "principal" in tekst.lower(), f"forventede principal-afvisning, fik: {tekst}"
