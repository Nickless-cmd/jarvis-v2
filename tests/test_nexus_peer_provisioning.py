"""Codex, Gemini og Dot som selvstaendige Nexus-peers.

Ejer-mandatet (8/12-2026, GPT's provisioneringsbestilling bekræftet direkte af
Bjørn) kræver tre SEPARATE principaler med samme mandat som de eksterne peers
der allerede findes — ikke en udvidelse af ChatGPTs identitet, ikke et delt
token, og ikke bredere rettigheder.

Testene her beviser kontrakten paa registret, ikke paa en kopi af det: samme
kapabilitets-tuple (delt ved reference, saa de ikke kan drive fra hinanden),
gensidig adresserbarhed, ingen selv-adressering, og at en tilbagekaldelse af
den ene ikke rammer de andre.
"""
from __future__ import annotations

import pytest

from core.services import nexus_collaboration as nx

NYE = ("external:codex", "external:gemini", "external:dot")
EKSISTERENDE = ("external:chatgpt", "external:claude", "external:muse")


@pytest.fixture(autouse=True)
def _ingen_tilbagekaldelser(monkeypatch):
    monkeypatch.setattr(nx, "_revocations", lambda: frozenset())


def test_nye_peers_har_praecis_samme_mandat_som_de_eksisterende() -> None:
    """Ingen af de nye maa have en rettighed de eksisterende ikke har — eller omvendt."""
    gpt = nx.resolve_external("external:chatgpt")
    assert gpt is not None
    for peer in NYE:
        post = nx.resolve_external(peer)
        assert post is not None, f"{peer} mangler i registeret"
        for felt in ("capabilities", "max_side_effect", "runtime_authority", "delegation", "agent_pool"):
            assert post[felt] == gpt[felt], f"{peer} afviger paa {felt}"
        assert post["runtime_authority"] == "none"
        assert post["max_side_effect"] == "none"


def test_kapabilitetstuplen_er_delt_ved_reference_ikke_kopieret() -> None:
    """En kopi er den form hvor to peers driver og én stille mister en rettighed."""
    for peer in NYE:
        assert (
            nx.EXTERNAL_PRINCIPALS[peer]["capabilities"]
            is nx.EXTERNAL_PRINCIPALS["external:chatgpt"]["capabilities"]
        ), f"{peer} bar en kopi af kapabiliteterne"


def test_hver_ny_peer_kan_adressere_og_adresseres_af_alle_andre() -> None:
    alle = NYE + EKSISTERENDE
    for peer in NYE:
        mandat = nx.resolve_external(peer)
        assert mandat is not None
        egen = nx.resolve_principal("jarvis")
        assert egen is not None
        assert nx.may_address(mandat, "jarvis")[0], f"{peer} kan ikke adressere ejeren"
        assert nx.may_address(egen, peer)[0], f"ejeren kan ikke adressere {peer}"
        for anden in alle:
            if anden == peer:
                continue
            andet_mandat = nx.resolve_external(anden)
            assert andet_mandat is not None
            assert nx.may_address(mandat, anden)[0], f"{peer} -> {anden} afvist"
            assert nx.may_address(andet_mandat, peer)[0], f"{anden} -> {peer} afvist"


def test_en_peer_kan_ikke_adressere_sig_selv() -> None:
    for peer in NYE:
        mandat = nx.resolve_external(peer)
        assert mandat is not None
        assert not nx.may_address(mandat, peer)[0]


def test_tilbagekaldelse_rammer_kun_den_enkelte_peer(monkeypatch) -> None:
    monkeypatch.setattr(nx, "_revocations", lambda: frozenset({"external:codex"}))
    assert nx.resolve_external("external:codex") is None
    for anden in ("external:gemini", "external:dot", "external:chatgpt", "external:claude", "external:muse"):
        assert nx.resolve_external(anden) is not None, f"{anden} blev revet med"


def test_dot_deler_hverken_identitet_eller_displaynavn_med_chatgpt() -> None:
    dot = nx.resolve_external("external:dot")
    gpt = nx.resolve_external("external:chatgpt")
    assert dot is not None and gpt is not None
    assert dot["principal_id"] != gpt["principal_id"]
    assert dot["display_name"] == "Dot"
    assert gpt["display_name"] == "ChatGPT"
    # Separate register-poster — ikke samme dict objekt
    assert nx.EXTERNAL_PRINCIPALS["external:dot"] is not nx.EXTERNAL_PRINCIPALS["external:chatgpt"]


def test_ukendt_principal_afvises_fail_closed() -> None:
    assert nx.resolve_external("external:findes_ikke") is None
    assert nx.resolve_external("") is None


def test_rosteren_og_registeret_er_samme_sandhed() -> None:
    """En peer i rosteren uden register-post er en halv sandhed der ser komplet ud."""
    for peer in nx.PEER_ROSTER:
        assert peer in nx.EXTERNAL_PRINCIPALS, f"{peer} staar i rosteren men ikke i registeret"
        assert nx.PEER_DISPLAY_NAMES.get(peer), f"{peer} mangler displaynavn"
