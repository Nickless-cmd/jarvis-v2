"""Enhedstests for kapabilitetsregistret — kontrakten, ikke transporten.

Transport-dækningen ligger i `tests/test_mcp_real_transport_a1.py`, som kalder
den ægte server over ægte HTTP. Denne fil prøver selve afgørelsen: er
klassifikationen komplet, er default-deny faktisk default, og kan en ekstern
identitet arve noget den ikke har fået?

Adskillelsen er med vilje. En grøn transport-test beviser at ÉN vej virker;
den siger intet om hvorvidt en NY vej er lukket.
"""
from __future__ import annotations

import pytest

from core.services import mcp_capabilities as caps


# ---------------------------------------------------------------------------
# Komplethed: intet værktøj må være uden kontrakt
# ---------------------------------------------------------------------------


def test_alle_vaerktoejer_er_deklarerede() -> None:
    """Listen er målt fra mcp_server.py — ikke gættet.

    2/12-2026: tallet var 18 og blev håndhævet som et LIGE-TAL. Det var en
    vagt der ville fejle på enhver legitim udvidelse og samtidig ikke kunne
    opdage et værktøj der manglede sin kontrakt — den slags bliver bøjet i
    stedet for læst. Nu tælles de to grupper hver for sig, så en ny flade
    kræver en bevidst beslutning om hvilken gruppe den hører til.
    """
    gateway = {"central_discover", "central_read", "central_message"}
    kerne = {n for n in caps.TOOL_CAPABILITIES if not n.startswith("nexus_") and n not in gateway}
    nexus = {n for n in caps.TOOL_CAPABILITIES if n.startswith("nexus_")}
    assert len(kerne) == 18, sorted(kerne)
    # Et LIGE-TAL på nexus-fladen er samme fælde som de 18 var: det brækker på
    # enhver legitim udvidelse og siger intet om HVILKE værktøjer der findes.
    # Sættet er derfor eksplicit — en ny flade er en bevidst tilføjelse her.
    assert nexus == {
        "nexus_proposals",
        "nexus_proposal_read",
        "nexus_proposal_submit",
        "nexus_proposal_edit",
        "nexus_hand_over",
        "nexus_task_status",
        "nexus_inbox_post",
        "nexus_inbox_status",
        "nexus_events_emit_probe",
        "nexus_events_status",
        "nexus_events_redeliver",
        "nexus_events_control",
        "nexus_observability",
        "nexus_discover",
        "nexus_self",
        "nexus_read",
        "nexus_act",
    }, sorted(nexus)
    assert "jarvis_central_command" in caps.TOOL_CAPABILITIES
    assert "jarvis_central_resolve" in caps.TOOL_CAPABILITIES
    assert {name: caps.TOOL_CAPABILITIES[name] for name in gateway} == {
        "central_discover": ("nexus.central.read", False),
        "central_read": ("nexus.central.read", False),
        "central_message": ("nexus.central.message", True),
    }


def test_nexus_central_capability_names_do_not_collide_with_any_household_role() -> None:
    """Owner reaches them only through its wildcard; no named household grant may collide."""
    from core.identity.household import VALID_ROLES

    for role in VALID_ROLES:
        held = caps.capabilities_for_role(role)
        if role == "owner":
            assert held == {"*"}
            continue
        assert "nexus.central.read" not in held
        assert "nexus.central.message" not in held
        for tool in ("central_discover", "central_read", "central_message"):
            assert caps.authorize_tool(role, tool, f"house:{role}")[0] is False


def test_praecis_fire_kernevaerktoejer_muterer_og_gateway_message_er_separat() -> None:
    """A2-fundet: den gamle test sagde tre og missede central_resolve.

    `jarvis_central_resolve` kalder `resolve_central_incidents` og ændrer
    incident-status. Den er en mutation på linje med `central_command`.
    """
    muterende = {
        n for n, (_k, m) in caps.TOOL_CAPABILITIES.items()
        if m and not n.startswith("nexus_") and n != "central_message"
    }
    assert muterende == {
        "jarvis_memory_write",
        "jarvis_chat",
        "jarvis_central_resolve",
        "jarvis_central_command",
    }
    assert caps.TOOL_CAPABILITIES["central_message"] == ("nexus.central.message", True)


def test_hver_mutation_har_en_skrivende_kapabilitet() -> None:
    """En mutation må ikke kunne falde tilbage på en læse-kapabilitet."""
    for navn, (kapabilitet, mutation) in caps.TOOL_CAPABILITIES.items():
        if not mutation:
            continue
        # Nexus' forslags-værktøjer skriver til FORSLAGSLAGERET, ikke til
        # runtime. De bærer derfor deres eget suffiks — og `collaboration.approve`
        # er owner-only, så en ekstern principal kan ikke overdrage sit eget.
        # `message.propose` (2/12-2026) er indbakke-skrivningen: ÉN række i Jarvis' indbakke, som
        # data fra en ekstern afsender — den kan ikke kræve handling, gate eller starte et run.
        assert kapabilitet.endswith(
            (".write", ".command", ".run", ".submit", ".edit_own", ".approve", ".propose", ".emit",
             ".message", ".mutate")
        ), f"{navn} muterer men kræver {kapabilitet}"


def test_alle_resources_har_en_kontrakt() -> None:
    for uri in ("jarvis://memory", "jarvis://identity", "jarvis://chat/{session_id}"):
        assert caps.required_for_resource(uri) is not None


def test_resource_template_matcher_parametre() -> None:
    """`jarvis://chat/<id>` skal ramme templaten, ikke falde til default-deny."""
    assert caps.required_for_resource("jarvis://chat/abc123") == "chat.read"


# ---------------------------------------------------------------------------
# Default-deny
# ---------------------------------------------------------------------------


def test_ukendt_vaerktoej_afvises_selv_for_owner() -> None:
    tilladt, grund = caps.authorize_tool("owner", "et_vaerktoej_der_ikke_findes", "bjorn")
    assert tilladt is False
    assert "ukendt" in grund


def test_ukendt_resource_afvises() -> None:
    tilladt, grund = caps.authorize_resource("owner", "jarvis://noget-nyt", "bjorn")
    assert tilladt is False
    assert "ukendt" in grund


def test_tomt_vaerktoejsnavn_afvises() -> None:
    for navn in ("", None):
        tilladt, _ = caps.authorize_tool("owner", navn, "bjorn")
        assert tilladt is False


# ---------------------------------------------------------------------------
# Fail-closed ved manglende principal
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("rolle", [None, "", "   "])
def test_manglende_principal_afvises(rolle) -> None:
    tilladt, grund = caps.authorize_tool(rolle, "jarvis_central_status")
    assert tilladt is False
    assert "principal" in grund


@pytest.mark.parametrize("rolle", ["hacker", "extern", "admin", "root"])
def test_ukendt_rolle_afvises(rolle) -> None:
    """En rolle der ikke står i registret er ikke en principal."""
    tilladt, _ = caps.authorize_tool(rolle, "jarvis_central_status", "nogen")
    assert tilladt is False


@pytest.mark.parametrize("rolle", ["owner", "partner", "member", "guest"])
@pytest.mark.parametrize("uid", [None, "", "   "])
def test_privilegeret_rolle_uden_identitet_afvises(rolle, uid) -> None:
    """NEGATIV KONTROL: en rolle alene er ikke en principal — heller ikke owner.

    Målt 2/12/2026 (GPT's gennemgang af `e2f521b6e`): `authorize_tool` modtog
    slet ikke uid, og `maa_laese_session` returnerede True på CHAT_READ_ALL før
    identiteten blev tjekket. En owner-rolle uden uid arvede dermed hele
    wildcard-sættet. Uden denne test ville den tilstand være usynlig, fordi
    ingen legitim HTTP-vej frembringer den — kontrakten accepterede den bare.
    """
    tilladt, grund = caps.authorize_tool(rolle, "jarvis_central_status", uid)
    assert tilladt is False, f"{rolle} med uid={uid!r} slap igennem"
    assert "principal" in grund, grund


def test_owner_uden_identitet_kan_ikke_laese_alle_samtaler() -> None:
    """Samme hul i objekt-laget: wildcard må ikke overtrumfe manglende identitet."""
    tilladt, grund = caps.maa_laese_session("owner", None, "bjorn")
    assert tilladt is False, grund
    assert "principal" in grund, grund


def test_verificeret_owner_bevarer_adgang_til_alt() -> None:
    """Den positive modvægt: med identitet er owner-vejen uændret."""
    tilladt, grund = caps.maa_laese_session("owner", "bjorn", "mikkel")
    assert tilladt is True, grund


def test_rolle_er_case_og_whitespace_tolerant() -> None:
    assert caps.allowed("OWNER", "central.command") is True
    assert caps.allowed("  member  ", "memory.read") is True


# ---------------------------------------------------------------------------
# Rollematrix — både afvisning OG legitimt arbejde
# ---------------------------------------------------------------------------


def test_owner_bevarer_alt() -> None:
    """Claude og Codex' mandat: owner-vejen er uændret af gaten."""
    for navn in caps.TOOL_CAPABILITIES:
        tilladt, grund = caps.authorize_tool("owner", navn, "bjorn")
        assert tilladt is True, f"owner blev afvist på {navn}: {grund}"


@pytest.mark.parametrize("rolle", ["partner", "member", "guest", "external_peer"])
def test_ingen_ikke_ejer_slaar_en_runtime_mutation_igennem(rolle) -> None:
    """Ingen ikke-ejer får en RUNTIME-mutation.

    Nexus' forslags-værktøjer er undtaget med vilje og med en grund: de skriver
    til forslagslageret, har nul operationel virkning, og overdragelsen kræver
    `collaboration.approve` som kun owner har. Undtagelsen er navngivet her
    frem for at testen bare springer dem over.
    """
    for navn, (_k, mutation) in caps.TOOL_CAPABILITIES.items():
        if not mutation or navn.startswith("nexus_"):
            continue
        tilladt, _grund = caps.authorize_tool(rolle, navn, f"{rolle}-uid")
        assert tilladt is False, f"{rolle} fik {navn}"


def test_ekstern_principal_kan_ikke_godkende_sit_eget_forslag() -> None:
    """Den centrale Nexus-kontrol: forslag må, godkendelse må ikke."""
    assert caps.authorize_tool(
        "external_peer", "nexus_proposal_submit", "external:chatgpt"
    )[0] is True
    assert caps.authorize_tool(
        "external_peer", "nexus_hand_over", "external:chatgpt"
    )[0] is False
    assert caps.authorize_tool(
        "owner", "nexus_hand_over", "1246415163603816499"
    )[0] is True


def test_member_kan_laese_sin_egen_samtale() -> None:
    """Den positive kontrol: gaten lukker mutationer, ikke al arbejdslyst."""
    tilladt, grund = caps.authorize_tool("member", "jarvis_chat_history", "mikkel")
    assert tilladt is True, grund


def test_guest_kan_se_central_status_men_intet_personligt() -> None:
    assert caps.authorize_tool("guest", "jarvis_central_status", "gaest")[0] is True
    assert caps.authorize_tool("guest", "jarvis_memory_read", "gaest")[0] is False
    assert caps.authorize_tool("guest", "jarvis_identity", "gaest")[0] is False


def test_external_peer_kan_hverken_skrive_eller_koere_chat() -> None:
    """ChatGPT-profilen: domænelæsning + forslag. Intet operationelt."""
    for navn in ("jarvis_memory_write", "jarvis_central_command",
                 "jarvis_central_resolve", "jarvis_chat"):
        assert caps.authorize_tool("external_peer", navn, "chatgpt")[0] is False, navn


def test_external_peer_arver_ikke_owner() -> None:
    """Den centrale negative kontrol for hele Nexus-arkitekturen."""
    assert caps.allowed("external_peer", "central.command") is False
    assert caps.allowed("external_peer", "memory.write") is False
    assert caps.allowed("external_peer", "chat.run") is False


# ---------------------------------------------------------------------------
# Roller uden indhold
# ---------------------------------------------------------------------------


def test_kun_owner_har_stjerne() -> None:
    """`*` er en bagdør hvis den findes mere end ét sted."""
    med_stjerne = {r for r, k in caps.ROLE_CAPABILITIES.items() if "*" in k}
    assert med_stjerne == {"owner"}


def test_partner_er_laesende_som_member() -> None:
    """Partner deler sanserummet — det er ikke en privilegie-trappe."""
    assert caps.ROLE_CAPABILITIES["partner"] == caps.READ_ONLY
    assert caps.allowed("partner", "memory.write") is False
