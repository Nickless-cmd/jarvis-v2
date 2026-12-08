"""Codex, Gemini og Dot som selvstaendige Nexus-peers.

Ejer-mandatet (8/12-2026, GPT's provisioneringsbestilling bekræftet direkte af
Bjørn) kræver tre SEPARATE principaler — ikke en udvidelse af ChatGPTs
identitet og ikke et delt token.

De tre er IKKE ens, og testene her holder forskellen fast:

* **Codex og Gemini** skal have «samme external-peer-provisioneringsmønster og
  autorisationsgrænser som ChatGPT, Claude og Muse» — bestillingens egne ord.
  Derfor deles kapabilitets-tuplen ved REFERENCE, saa de ikke kan drive fra
  hinanden.
* **Dot** skal have MINIMUM per sin egen plan
  (`docs/specs/2026-12-08-dot-nexus-separation-plan.md`), som siger «Do not
  silently duplicate the full ChatGPT mandate». Dot faar derfor sin EGEN tuple,
  og testene nedenfor hævder FRAVÆRET af de rettigheder planen nægter — ikke
  blot tilstedeværelsen af dem den tillader.

Målt 8/12-2026: den første provisionering gav Dot ChatGPTs fulde tuple ved
reference. Det er præcis den duplikering planen forbyder, og GPT fangede den i
review. Paritets-testen maa derfor aldrig binde Dot.
"""
from __future__ import annotations

import pytest

from core.services import nexus_collaboration as nx

PARITET = ("external:codex", "external:gemini")
DOT = "external:dot"
NYE = PARITET + (DOT,)
EKSISTERENDE = ("external:chatgpt", "external:claude", "external:muse")

#: Planens «Deny»-rækker, oversat til de capability-navne der faktisk findes i
#: registeret. En rettighed her er en overtrædelse af Dots afgrænsning.
DOT_NAEGTET = (
    # Runtime execution, test runners, pool, deploy
    "nexus.workspace.run",
    "nexus.workspace.write",
    "nexus.test.run",
    "nexus.test.cancel",
    "nexus.pool.read",
    "nexus.pool.delegate",
    "nexus.runtime.read",
    # Room management og offentlig deling
    "nexus.room.manage",
    "nexus.shared.write",
    "nexus.shared.restore",
    "nexus.shared.share_private",
    "nexus.shared.share_public",
    "nexus.shared.revoke",
    # Repo/session/artifact/context — ikke Dots egne objekter
    "nexus.repo.read",
    "nexus.session.read",
    "nexus.artifact.read",
    "nexus.context.read",
)

#: Planens «Intended access»-rækker. En manglende rettighed her gør Dot ude af
#: stand til at gøre sit arbejde.
DOT_TILLADT = (
    "nexus.discover",
    "nexus.self",
    "nexus.read",
    "nexus.mutate",
    "nexus.inbox.read",
    "nexus.inbox.ack",
    "nexus.peer.read",
    "nexus.peer.send",
    "nexus.peer.ack",
    "events.subscribe",
    "nexus.shared.read",
)


@pytest.fixture(autouse=True)
def _ingen_tilbagekaldelser(monkeypatch):
    monkeypatch.setattr(nx, "_revocations", lambda: frozenset())


def test_codex_og_gemini_har_praecis_samme_mandat_som_de_eksisterende() -> None:
    """Bestillingen kræver peer-parity for disse to — hverken mere eller mindre."""
    gpt = nx.resolve_external("external:chatgpt")
    assert gpt is not None
    for peer in PARITET:
        post = nx.resolve_external(peer)
        assert post is not None, f"{peer} mangler i registeret"
        for felt in ("capabilities", "max_side_effect", "runtime_authority", "delegation", "agent_pool"):
            assert post[felt] == gpt[felt], f"{peer} afviger paa {felt}"
        assert post["runtime_authority"] == "none"
        assert post["max_side_effect"] == "none"


def test_paritets_kapabilitetstuplen_er_delt_ved_reference_ikke_kopieret() -> None:
    """En kopi er den form hvor to peers driver og én stille mister en rettighed."""
    for peer in PARITET:
        assert (
            nx.EXTERNAL_PRINCIPALS[peer]["capabilities"]
            is nx.EXTERNAL_PRINCIPALS["external:chatgpt"]["capabilities"]
        ), f"{peer} bar en kopi af kapabiliteterne"


def test_dot_har_sin_egen_tuple_og_deler_ikke_chatgpts() -> None:
    """Planen forbyder udtrykkeligt at duplikere ChatGPTs fulde mandat.

    Deler Dot reference med ChatGPT, er det en duplikering der ser rigtig ud i
    et review af koden og er forkert i drift: enhver fremtidig udvidelse af
    ChatGPTs rettigheder ville stille udvide Dots.
    """
    dot = nx.EXTERNAL_PRINCIPALS[DOT]
    gpt = nx.EXTERNAL_PRINCIPALS["external:chatgpt"]
    assert dot["capabilities"] is not gpt["capabilities"], (
        "Dot deler ChatGPTs tuple ved reference — det er den duplikering planen forbyder"
    )
    assert dot["capabilities"] == nx.DOT_CAPABILITIES
    assert set(dot["capabilities"]) < set(gpt["capabilities"]), "Dots sæt skal være en ægte delmængde"


@pytest.mark.parametrize("capability", DOT_NAEGTET)
def test_dot_naegtes_hver_rettighed_planen_placerer_i_deny(capability: str) -> None:
    """Fraværet er kontrakten. En kommentar kan ikke håndhæve den; dette kan."""
    assert capability not in nx.DOT_CAPABILITIES, f"Dot fik '{capability}' som planen nægter"


@pytest.mark.parametrize("capability", DOT_TILLADT)
def test_dot_har_hver_rettighed_planen_tillader(capability: str) -> None:
    assert capability in nx.DOT_CAPABILITIES, f"Dot mangler '{capability}' fra planens tilladte sæt"


def test_dots_agent_pool_er_lukket_helt() -> None:
    """Poolen er en Deny-række: hverken at se eller at delegere."""
    dot = nx.resolve_external(DOT)
    assert dot is not None
    assert dot["agent_pool"] == {"delegation": "none", "max_side_effect": "none"}
    assert dot["runtime_authority"] == "none"
    assert dot["max_side_effect"] == "none"
    assert dot["delegation"] == "none"


def test_dot_er_reader_i_faelles_workspace_ikke_skriver() -> None:
    """Planen: start med reader-medlemskab, ikke write."""
    assert "nexus.shared.read" in nx.DOT_CAPABILITIES
    for skrivende in (
        "nexus.shared.write",
        "nexus.shared.restore",
        "nexus.shared.share_private",
        "nexus.shared.share_public",
        "nexus.shared.revoke",
    ):
        assert skrivende not in nx.DOT_CAPABILITIES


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


def test_adresselisten_er_eksplicit_og_ikke_et_wildcard() -> None:
    """Planen: «never wildcard». En stjerne ville gøre hver ny peer automatisk opnaaelig."""
    for peer in NYE:
        mandat = nx.resolve_external(peer)
        assert mandat is not None
        modtagere = mandat["allowed_recipients"]
        assert "*" not in modtagere, f"{peer} har et wildcard i adresselisten"
        assert peer not in modtagere, f"{peer} kan adressere sig selv"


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
