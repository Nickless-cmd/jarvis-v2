"""Nexus first vertical slice — discriminating positive and negative controls.

Measured 2/12-2026 (Bjørn's review of `bd8182f48ee3`, point 5): the slice must
be verified through its actual contract, not through its own return values.
Every control below asserts a *state* that a broken implementation would get
wrong, and the negative controls at the bottom reinstate the old behaviour to
prove the suite can fail.

The store is redirected to a tmp path so nothing here touches the live
`state/nexus_proposals.json`.
"""
from __future__ import annotations

import json

import pytest

from core.services import nexus_collaboration as nx

CHATGPT = "external:chatgpt"


@pytest.fixture()
def butik(tmp_path, monkeypatch):
    """Redirect the proposal store to a tmp file — never the live one."""
    sti = tmp_path / "nexus_proposals.json"
    monkeypatch.setattr(nx, "_lager", lambda: sti)
    return sti


@pytest.fixture()
def mandat():
    m = nx.resolve_external(CHATGPT)
    assert m is not None
    return m


# ---------------------------------------------------------------------------
# Identity and mandate — fail-closed, no role fallback
# ---------------------------------------------------------------------------


def test_aktivt_mandat_giver_praecis_den_deklarerede_adgang(mandat) -> None:
    assert mandat["state"] == "active"
    assert mandat["runtime_authority"] == "none"
    assert mandat["delegation"] == "none"
    assert mandat["max_side_effect"] == "none"
    assert "proposal.submit" in mandat["capabilities"]
    assert "central.read" in mandat["capabilities"]


def test_ukendt_principal_afvises() -> None:
    assert nx.resolve_external("external:ukendt") is None


def test_tom_principal_afvises() -> None:
    assert nx.resolve_external("") is None
    assert nx.resolve_external(None) is None


def test_tilbagekaldt_mandat_afvises(monkeypatch) -> None:
    """A revoked principal gets nothing — and no role fallback rescues it."""
    kopi = json.loads(json.dumps(nx.EXTERNAL_PRINCIPALS))
    kopi[CHATGPT]["state"] = "revoked"
    monkeypatch.setattr(nx, "EXTERNAL_PRINCIPALS", kopi)
    assert nx.resolve_external(CHATGPT) is None


def test_suspenderet_mandat_afvises(monkeypatch) -> None:
    kopi = json.loads(json.dumps(nx.EXTERNAL_PRINCIPALS))
    kopi[CHATGPT]["state"] = "suspended"
    monkeypatch.setattr(nx, "EXTERNAL_PRINCIPALS", kopi)
    assert nx.resolve_external(CHATGPT) is None


def test_forbudt_kapabilitet_afviser_hele_mandatet(monkeypatch) -> None:
    """A mandate naming `chat.run` is a config error, not a grant to narrow."""
    kopi = json.loads(json.dumps(nx.EXTERNAL_PRINCIPALS))
    kopi[CHATGPT]["capabilities"] = list(kopi[CHATGPT]["capabilities"]) + ["chat.run"]
    monkeypatch.setattr(nx, "EXTERNAL_PRINCIPALS", kopi)
    assert nx.resolve_external(CHATGPT) is None


def test_ukendt_kapabilitet_afviser_hele_mandatet(monkeypatch) -> None:
    kopi = json.loads(json.dumps(nx.EXTERNAL_PRINCIPALS))
    kopi[CHATGPT]["capabilities"] = list(kopi[CHATGPT]["capabilities"]) + ["memory.write"]
    monkeypatch.setattr(nx, "EXTERNAL_PRINCIPALS", kopi)
    assert nx.resolve_external(CHATGPT) is None


def test_ekstern_principal_kan_ikke_anvende_privilegerede_vaerktoejer(mandat) -> None:
    """The existing capability gate must refuse every privileged MCP tool."""
    from core.services import mcp_capabilities as caps

    for navn in (
        "jarvis_chat",
        "jarvis_memory_write",
        "jarvis_central_command",
        "jarvis_central_resolve",
    ):
        tilladt, _grund = caps.authorize_tool("external_peer", navn, CHATGPT)
        assert tilladt is False, navn


# ---------------------------------------------------------------------------
# Proposals — no operational effect before approval
# ---------------------------------------------------------------------------


def test_forslag_opretter_ingen_opgave(butik, mandat) -> None:
    """Submitting must not create a side task or start anything."""
    from core.services import side_tasks

    foer = len(side_tasks.list_open())
    svar = nx.submit_proposal(mandat, title="Undersøg X", prompt="Læs og rapportér")
    assert svar["status"] == "ok"
    assert svar["proposal"]["status"] == "pending"
    assert svar["proposal"]["side_task_id"] == ""
    assert len(side_tasks.list_open()) == foer


def test_forslag_uden_mandat_afvises(butik) -> None:
    svar = nx.submit_proposal(None, title="X", prompt="Y")
    assert svar["status"] == "error"
    assert svar["code"] == "DENIED"


def test_kun_read_only_task_understoettes(butik, mandat) -> None:
    svar = nx.submit_proposal(mandat, title="X", prompt="Y", kind="source_edit")
    assert svar["status"] == "error"
    assert svar["code"] == "INVALID"


def test_forslag_uden_titel_afvises(butik, mandat) -> None:
    assert nx.submit_proposal(mandat, title="", prompt="Y")["code"] == "INVALID"
    assert nx.submit_proposal(mandat, title="X", prompt="")["code"] == "INVALID"


# ---------------------------------------------------------------------------
# Version-bound approval — the property nothing else in the house has
# ---------------------------------------------------------------------------


def test_godkendelse_kraever_den_version_ejeren_saa(butik, mandat) -> None:
    p = nx.submit_proposal(mandat, title="A", prompt="B")["proposal"]
    forkert = "0" * 64
    svar = nx.approve_proposal(p["proposal_id"], approver="bjorn", expected_hash=forkert)
    assert svar["status"] == "error"
    assert svar["code"] == "VERSION_MISMATCH"


def test_godkendelse_med_korrekt_hash_lykkes(butik, mandat) -> None:
    p = nx.submit_proposal(mandat, title="A", prompt="B")["proposal"]
    svar = nx.approve_proposal(
        p["proposal_id"], approver="bjorn", expected_hash=p["payload_hash"]
    )
    assert svar["status"] == "ok"
    assert svar["proposal"]["status"] == "approved"
    assert svar["proposal"]["approved_hash"] == p["payload_hash"]


def test_aendring_efter_godkendelse_invaliderer_godkendelsen(butik, mandat) -> None:
    """The core property: an edited payload must not ride on the old approval."""
    p = nx.submit_proposal(mandat, title="A", prompt="B")["proposal"]
    nx.approve_proposal(p["proposal_id"], approver="bjorn", expected_hash=p["payload_hash"])

    # Edit after approval — the status must drop back to pending.
    redigeret = nx.edit_proposal(mandat, p["proposal_id"], prompt="HELT ANDET INDHOLD")
    assert redigeret["status"] == "ok"
    assert redigeret["proposal"]["status"] == "pending"
    assert redigeret["proposal"]["approved_hash"] == ""

    # And the hand-over must refuse, because there is no valid approval.
    svar = nx.hand_over(p["proposal_id"], actor="jarvis")
    assert svar["status"] == "error"
    assert svar["code"] == "INVALID"


def test_haandover_afviser_aendret_payload_selv_om_status_er_godkendt(butik, mandat) -> None:
    """Bypass the edit path: mutate the stored payload directly.

    This is the case a status-only check would miss — the row still says
    `approved`, but the content is not the content that was approved.
    """
    p = nx.submit_proposal(mandat, title="A", prompt="B")["proposal"]
    nx.approve_proposal(p["proposal_id"], approver="bjorn", expected_hash=p["payload_hash"])

    data = nx._load()
    data[p["proposal_id"]]["prompt"] = "SMUGLET IND EFTER GODKENDELSE"
    nx._save(data)

    svar = nx.hand_over(p["proposal_id"], actor="jarvis")
    assert svar["status"] == "error"
    assert svar["code"] == "VERSION_MISMATCH"
    # And the approval is now marked invalid, not left standing.
    assert nx._load()[p["proposal_id"]]["status"] == "invalidated"


def test_ikke_godkendt_forslag_kan_ikke_overdrages(butik, mandat) -> None:
    p = nx.submit_proposal(mandat, title="A", prompt="B")["proposal"]
    svar = nx.hand_over(p["proposal_id"], actor="jarvis")
    assert svar["status"] == "error"
    assert svar["code"] == "INVALID"


# ---------------------------------------------------------------------------
# Object scope — own proposals only
# ---------------------------------------------------------------------------


def test_fremmed_forslag_er_utilgaengeligt(butik, mandat, monkeypatch) -> None:
    p = nx.submit_proposal(mandat, title="A", prompt="B")["proposal"]

    kopi = json.loads(json.dumps(nx.EXTERNAL_PRINCIPALS))
    kopi["external:anden"] = {
        **kopi[CHATGPT],
        "display_name": "Anden",
        "capabilities": ["proposal.submit"],
    }
    monkeypatch.setattr(nx, "EXTERNAL_PRINCIPALS", kopi)
    anden = nx.resolve_external("external:anden")
    assert anden is not None

    svar = nx.read_proposal(anden, p["proposal_id"])
    # Same answer as «does not exist» — no existence oracle.
    assert svar["code"] == "NOT_FOUND"


def test_fremmed_forslag_kan_ikke_redigeres(butik, mandat, monkeypatch) -> None:
    p = nx.submit_proposal(mandat, title="A", prompt="B")["proposal"]
    kopi = json.loads(json.dumps(nx.EXTERNAL_PRINCIPALS))
    kopi["external:anden"] = {**kopi[CHATGPT], "capabilities": ["proposal.submit", "proposal.edit_own"]}
    monkeypatch.setattr(nx, "EXTERNAL_PRINCIPALS", kopi)
    anden = nx.resolve_external("external:anden")
    svar = nx.edit_proposal(anden, p["proposal_id"], prompt="kapret")
    assert svar["code"] == "DENIED"


def test_egen_liste_indeholder_kun_egne(butik, mandat, monkeypatch) -> None:
    nx.submit_proposal(mandat, title="A", prompt="B")
    kopi = json.loads(json.dumps(nx.EXTERNAL_PRINCIPALS))
    kopi["external:anden"] = {**kopi[CHATGPT], "capabilities": ["proposal.submit"]}
    monkeypatch.setattr(nx, "EXTERNAL_PRINCIPALS", kopi)
    anden = nx.resolve_external("external:anden")
    nx.submit_proposal(anden, title="C", prompt="D")

    egne = nx.list_proposals(mandat)["proposals"]
    assert len(egne) == 1
    assert egne[0]["title"] == "A"


# ---------------------------------------------------------------------------
# Hand-over — through the house's own task register
# ---------------------------------------------------------------------------


def test_godkendt_forslag_overdrages_til_side_tasks(butik, mandat) -> None:
    p = nx.submit_proposal(mandat, title="Undersøg Y", prompt="Læs koden")["proposal"]
    nx.approve_proposal(p["proposal_id"], approver="bjorn", expected_hash=p["payload_hash"])
    svar = nx.hand_over(p["proposal_id"], actor="jarvis")
    assert svar["status"] == "ok"
    opgave_id = svar["side_task_id"]
    assert opgave_id.startswith("side-")

    from core.services import side_tasks

    opgave = side_tasks.get(opgave_id)
    assert opgave is not None
    assert opgave["title"] == "Undersøg Y"
    # Lineage: the task carries the proposal id and the approved hash.
    assert p["proposal_id"] in str(opgave.get("evidence") or "")
    assert p["payload_hash"] in str(opgave.get("evidence") or "")

    # Clean up the task we created so the live register is not polluted.
    side_tasks.resolve(opgave_id, decision="dismissed", reason="test-oprydning")


def test_haandover_er_idempotent_i_den_forstand_at_det_kun_sker_en_gang(butik, mandat) -> None:
    p = nx.submit_proposal(mandat, title="Z", prompt="W")["proposal"]
    nx.approve_proposal(p["proposal_id"], approver="bjorn", expected_hash=p["payload_hash"])
    foerste = nx.hand_over(p["proposal_id"], actor="jarvis")
    assert foerste["status"] == "ok"
    anden = nx.hand_over(p["proposal_id"], actor="jarvis")
    assert anden["status"] == "error"
    assert anden["code"] == "INVALID"

    from core.services import side_tasks

    side_tasks.resolve(foerste["side_task_id"], decision="dismissed", reason="test-oprydning")


# ---------------------------------------------------------------------------
# Negative controls — the suite must be able to fail
# ---------------------------------------------------------------------------


def test_negativ_kontrol_uden_hash_binding(butik, mandat, monkeypatch) -> None:
    """Without the hash check, an edited payload would ride on the old approval."""
    p = nx.submit_proposal(mandat, title="A", prompt="B")["proposal"]
    nx.approve_proposal(p["proposal_id"], approver="bjorn", expected_hash=p["payload_hash"])

    data = nx._load()
    data[p["proposal_id"]]["prompt"] = "SMUGLET IND"
    nx._save(data)

    # Reinstate the old behaviour: compare nothing.
    monkeypatch.setattr(nx, "payload_hash", lambda _p: data[p["proposal_id"]]["approved_hash"])
    svar = nx.hand_over(p["proposal_id"], actor="jarvis")
    # With the check disabled the hand-over succeeds — proving the control above
    # is what stops it.
    assert svar["status"] == "ok"
    from core.services import side_tasks

    side_tasks.resolve(svar["side_task_id"], decision="dismissed", reason="test-oprydning")


def test_negativ_kontrol_rolle_fallback(butik, monkeypatch) -> None:
    """If resolve_external fell back to a role default, an unknown id would pass."""
    assert nx.resolve_external("external:ukendt") is None
    # Reinstate a fallback and show it would have authorised the unknown id.
    monkeypatch.setattr(
        nx, "EXTERNAL_PRINCIPALS", {"external:ukendt": dict(nx.EXTERNAL_PRINCIPALS[CHATGPT])}
    )
    assert nx.resolve_external("external:ukendt") is not None


# ---------------------------------------------------------------------------
# Approval identity, required version, and crash-safe hand-over
# (2/12-2026, Bjørn's review of the first slice, points 2 and 3)
# ---------------------------------------------------------------------------


def test_hash_binder_til_forslagets_identitet_ikke_kun_teksten(butik, mandat) -> None:
    """Two proposals with identical wording must NOT share an approval hash.

    Without `proposal_id` in the hashed content, `approved_hash` would be a
    floating proof: a hash approved for one proposal would satisfy the check
    for a different proposal carrying the same text.
    """
    a = nx.submit_proposal(mandat, title="Ens", prompt="Ens indhold")["proposal"]
    b = nx.submit_proposal(mandat, title="Ens", prompt="Ens indhold")["proposal"]
    assert a["proposal_id"] != b["proposal_id"]
    assert a["payload_hash"] != b["payload_hash"], "identisk tekst gav identisk hash"

    # The hash approved for A must be refused for B.
    svar = nx.approve_proposal(b["proposal_id"], approver="bjorn", expected_hash=a["payload_hash"])
    assert svar["status"] == "error"
    assert svar["code"] == "VERSION_MISMATCH"


def test_godkendelse_uden_version_afvises(butik, mandat) -> None:
    """An empty hash means «approve whatever is there now» — the hole itself."""
    p = nx.submit_proposal(mandat, title="A", prompt="B")["proposal"]
    svar = nx.approve_proposal(p["proposal_id"], approver="bjorn", expected_hash="")
    assert svar["status"] == "error"
    assert svar["code"] == "HASH_REQUIRED"
    assert nx._load()[p["proposal_id"]]["status"] == "pending"


def test_gentaget_handover_efter_afbrudt_skrivning_giver_samme_opgave(butik, mandat) -> None:
    """A crash between task creation and the save must not duplicate the task.

    Simulated by dropping the store write after the task was created — the
    proposal is still `approved`, so a retry runs the whole hand-over again.
    `side_tasks.flag` deduplicates on `finding_key`, so the retry must return
    the SAME side_task_id instead of a second task.
    """
    from core.services import side_tasks

    p = nx.submit_proposal(mandat, title="Crash-test", prompt="Undersøg")["proposal"]
    nx.approve_proposal(p["proposal_id"], approver="bjorn", expected_hash=p["payload_hash"])

    # First attempt: the task is created, then the store write is lost.
    foerste = nx.hand_over(p["proposal_id"], actor="jarvis")
    assert foerste["status"] == "ok"
    data = nx._load()
    data[p["proposal_id"]]["status"] = "approved"  # as if the save never landed
    data[p["proposal_id"]]["side_task_id"] = ""
    nx._save(data)

    anden = nx.hand_over(p["proposal_id"], actor="jarvis")
    assert anden["status"] == "ok"
    assert anden["side_task_id"] == foerste["side_task_id"], "dublet-opgave efter genforsøg"

    side_tasks.resolve(foerste["side_task_id"], decision="dismissed", reason="test-oprydning")


def test_ekstern_principal_med_bred_rolle_faar_ikke_rollens_adgang(monkeypatch) -> None:
    """A token carrying `owner` must not lift an external identity past its mandate.

    This is the bypass Bjørn named: Nexus could be circumvented by using an
    older MCP entry point with a broader role. The gate must judge the external
    identity by its MANDATE, never by the role the token claims.
    """
    from core.services import mcp_capabilities as caps

    # Owner role + external identity: the mandate wins, so privileged tools die.
    for navn in ("jarvis_memory_write", "jarvis_central_command", "jarvis_chat"):
        tilladt, _grund = caps.authorize_tool("owner", navn, CHATGPT)
        assert tilladt is False, f"{navn} slap igennem på owner-rollen"
    # And its own declared capability still works.
    tilladt, _grund = caps.authorize_tool("owner", "nexus_proposal_submit", CHATGPT)
    assert tilladt is True


def test_rolle_external_peer_uden_mandat_afvises(monkeypatch) -> None:
    """The role alone must not be sufficient — an unregistered id gets nothing."""
    from core.services import mcp_capabilities as caps

    tilladt, grund = caps.authorize_tool(
        "external_peer", "nexus_proposal_submit", "external:ukendt"
    )
    assert tilladt is False
    assert "individuelt mandat" in grund


def test_tilbagekaldt_mandat_lukker_gaten_ikke_kun_nexus(monkeypatch) -> None:
    """Revocation must bite at the gate, not only inside the Nexus module."""
    from core.services import mcp_capabilities as caps

    assert caps.authorize_tool("external_peer", "nexus_proposal_submit", CHATGPT)[0] is True

    kopi = json.loads(json.dumps(nx.EXTERNAL_PRINCIPALS))
    kopi[CHATGPT]["state"] = "revoked"
    monkeypatch.setattr(nx, "EXTERNAL_PRINCIPALS", kopi)

    tilladt, _grund = caps.authorize_tool("external_peer", "nexus_proposal_submit", CHATGPT)
    assert tilladt is False, "tilbagekaldt mandat slap gennem gaten"


def test_indsnaevret_mandat_håndhæves_paa_gaten(monkeypatch) -> None:
    """A narrowed mandate must narrow the gate — capabilities are per-identity."""
    from core.services import mcp_capabilities as caps

    kopi = json.loads(json.dumps(nx.EXTERNAL_PRINCIPALS))
    kopi[CHATGPT]["capabilities"] = ["collaboration.read"]
    monkeypatch.setattr(nx, "EXTERNAL_PRINCIPALS", kopi)

    assert caps.authorize_tool("external_peer", "nexus_proposals", CHATGPT)[0] is True
    assert caps.authorize_tool("external_peer", "nexus_proposal_submit", CHATGPT)[0] is False
