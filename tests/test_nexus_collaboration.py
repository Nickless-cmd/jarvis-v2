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
from pathlib import Path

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
    assert "central.read" not in mandat["capabilities"]
    assert "nexus.central.read" in mandat["capabilities"]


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


def test_ekstern_principal_kan_ikke_omgaa_gatewayen_via_de_gamle_central_read_tools(mandat) -> None:
    from core.services import mcp_capabilities as caps

    for navn in ("jarvis_central_status", "jarvis_central_diagnostics",
                 "jarvis_central_timeseries", "jarvis_central_nerve", "jarvis_central_shadow"):
        tilladt, _grund = caps.authorize_tool("external_peer", navn, CHATGPT)
        assert tilladt is False, navn


# ---------------------------------------------------------------------------
# Proposals — no operational effect before approval
# ---------------------------------------------------------------------------


def test_forslag_opretter_ingen_koerbar_opgave(butik, mandat) -> None:
    """Submitting registers (intake policy, side-4818f75209) but starts NOTHING.

    Changed from «creates no task»: the owner-approved policy registers the task
    automatically. The invariant that remains is that registration is not
    authorization — the task is `mandate_required` and cannot be claimed.
    """
    from core.services import side_tasks

    foer = {t["side_task_id"] for t in side_tasks.list_open()}
    svar = nx.submit_proposal(mandat, title="Undersøg X", prompt="Læs og rapportér")
    assert svar["status"] == "ok"
    assert svar["proposal"]["status"] == "pending"
    assert svar["proposal"]["side_task_id"] == ""          # not handed over
    ny = [t for t in side_tasks.list_open() if t["side_task_id"] not in foer]
    assert len(ny) == 1 and ny[0]["mandate_required"] is True
    assert svar["receipt"]["authorized"] is False and svar["receipt"]["activated"] is False
    assert side_tasks.dispatch_gate(ny[0])[0] is False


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


# ---------------------------------------------------------------------------
# Bjørn's review of `e71bbd8ae` — five boundaries, one control each
# ---------------------------------------------------------------------------


def test_ejer_er_en_verificeret_rolle_ikke_fravaer_af_ekstern() -> None:
    """Point 1: `not external` is not `owner`.

    Measured 2/12-2026: the MCP layer passed `ejer=not er_ekstern_principal(uid)`,
    so a `member` — who is not external — became an administrator of the
    collaboration surface. The gate protected the path at the time, but the
    local contract was wrong and would regress the moment `collaboration.read`
    widened.
    """
    assert nx.er_verificeret_ejer("owner", "1246415163603816499") is True
    assert nx.er_verificeret_ejer("member", "238975101381378048") is False
    assert nx.er_verificeret_ejer("partner", "x") is False
    assert nx.er_verificeret_ejer("external_peer", CHATGPT) is False
    # A role without an identity is a claim, not a principal.
    assert nx.er_verificeret_ejer("owner", "") is False
    assert nx.er_verificeret_ejer("owner", None) is False
    assert nx.er_verificeret_ejer(None, "1246415163603816499") is False


def test_member_kan_ikke_laese_alle_forslag(butik, mandat, monkeypatch) -> None:
    """Point 1, measured consequence: a member must not get the owner's view."""
    eget = nx.submit_proposal(mandat, title="A", prompt="B")["proposal"]
    # A member has no external mandate and is not the owner → DENIED, not "all".
    svar = nx.list_proposals(None, ejer=False)
    assert svar["status"] == "error"
    assert svar["code"] == "DENIED"
    # And the owner path still works.
    assert nx.list_proposals(None, ejer=True)["proposals"][0]["proposal_id"] == eget["proposal_id"]


def test_to_eksterne_principaler_kan_ikke_laese_hinandens_forslag(butik, monkeypatch) -> None:
    """Point 2: `collaboration.read` is in EVERY external mandate.

    So the old `read_proposal` let any external principal read any other's
    proposal by id. Two principals with IDENTICAL capability profiles and
    DIFFERENT objects is the only control that can see it.
    """
    fra = "external:fra"
    kopi = json.loads(json.dumps(nx.EXTERNAL_PRINCIPALS))
    kopi[fra] = dict(kopi[CHATGPT])
    kopi[fra]["display_name"] = "Fra"
    monkeypatch.setattr(nx, "EXTERNAL_PRINCIPALS", kopi)

    m_fra = nx.resolve_external(fra)
    m_til = nx.resolve_external(CHATGPT)
    assert m_fra and m_til
    # Identical profiles — the discrimination can only come from the object.
    assert m_fra["capabilities"] == m_til["capabilities"]

    forslag = nx.submit_proposal(m_til, title="Til", prompt="P")["proposal"]

    eget = nx.read_proposal(m_til, forslag["proposal_id"])
    assert eget["status"] == "ok"

    fremmed = nx.read_proposal(m_fra, forslag["proposal_id"])
    assert fremmed["status"] == "error"
    assert fremmed["code"] == "NOT_FOUND", "fremmed forslag blev laest"

    # And the list view stays own-only.
    navne = [p["proposal_id"] for p in nx.list_proposals(m_fra)["proposals"]]
    assert forslag["proposal_id"] not in navne


def test_slettet_registerpost_giver_ikke_rollen_tilbage(butik, monkeypatch, tmp_path) -> None:
    """Point 3: deleting the entry must not restore role access.

    `EXTERNAL_PRINCIPALS` is source-controlled, so deletion is the obvious way
    to "revoke" — and it used to hand the identity back to whatever role its
    token carried. `er_ekstern_principal` now also consults the runtime
    revocation list, and the role `external_peer` grants nothing at all.
    """
    from core.services import mcp_capabilities as caps

    revsti = tmp_path / "nexus_revocations.json"
    monkeypatch.setattr(
        "core.runtime.state_store._path", lambda name: revsti if name == "nexus_revocations" else tmp_path / name
    )

    nx.revoke_principal(CHATGPT, reason="test")
    # The identity is STILL external — so the mandate contract applies, and the
    # mandate no longer resolves to anything.
    assert nx.er_ekstern_principal(CHATGPT) is True
    assert nx.resolve_external(CHATGPT) is None
    assert caps.authorize_tool("external_peer", "nexus_proposal_submit", CHATGPT)[0] is False

    # A broader role in the token does not help: the identity is external.
    assert caps.authorize_tool("owner", "jarvis_memory_write", CHATGPT)[0] is False

    # Restoring lifts the revocation; the register entry governs again.
    nx.restore_principal(CHATGPT)
    assert nx.resolve_external(CHATGPT) is not None


def test_rolle_external_peer_tildeler_intet() -> None:
    """Point 3, the other half: the role is a type marker, not a grant."""
    from core.services import mcp_capabilities as caps

    assert caps.ROLE_CAPABILITIES["external_peer"] == frozenset()
    # Even the capability the surface needs is refused on the ROLE alone.
    tilladt, _grund = caps.authorize_tool("external_peer", "nexus_proposals", "external:ukendt")
    assert tilladt is False


def test_central_gateway_capabilities_are_explicitly_held_by_the_active_nexus_principal() -> None:
    mandat = nx.resolve_external(CHATGPT)
    assert mandat is not None
    assert {"nexus.central.read", "nexus.central.message"} <= set(mandat["capabilities"])
    assert "nexus.central.read" in nx.EXTERNAL_CAPABILITIES
    assert "nexus.central.message" in nx.EXTERNAL_CAPABILITIES


def test_overdragelse_bevarer_hele_mandatet_uden_trunkering(butik, mandat) -> None:
    """Point 5: the approved mandate must survive into `side_tasks` intact.

    Measured 2/12-2026: `side_tasks.flag` stores `prompt` verbatim and records
    `prompt_chars`; the 12.000-char limit is a PROJECTION ceiling, not a write
    truncation. A long prompt is the only control that can tell them apart.
    """
    from core.services import side_tasks

    lang = "X" * 14000
    forslag = nx.submit_proposal(mandat, title="Langt", prompt=lang)["proposal"]
    nx.approve_proposal(forslag["proposal_id"], approver="bjorn", expected_hash=forslag["payload_hash"])
    svar = nx.hand_over(forslag["proposal_id"], actor="bjorn")
    assert svar["status"] == "ok"

    record = side_tasks.verify_side_task(svar["side_task_id"])["record"]
    assert len(record["prompt"]) == 14000, "mandatet blev trunkeret ved skrivning"
    assert record["prompt_chars"] == 14000
    assert record["prompt"] == lang

    # The projection may clip — that is legitimate as long as the original is there.
    visning = side_tasks.projektion(record)
    assert visning["afkortet"] is True
    assert visning["fuld_laengde"] == 14000
    assert visning["persistens_ufuldstaendig"] is False


def test_idempotens_noeglen_baerer_den_godkendte_version(butik, mandat) -> None:
    """Point 5: the key must preserve the relation to the exact version.

    With `nexus:{id}` a crash between task creation and the status save,
    followed by an edit, would let a retry return the OLD task while the store
    claims a new version.
    """
    from core.services import side_tasks

    forslag = nx.submit_proposal(mandat, title="A", prompt="B")["proposal"]
    godkendt_hash = forslag["payload_hash"]
    nx.approve_proposal(forslag["proposal_id"], approver="bjorn", expected_hash=godkendt_hash)
    svar = nx.hand_over(forslag["proposal_id"], actor="bjorn")
    assert svar["status"] == "ok"

    record = side_tasks.verify_side_task(svar["side_task_id"])["record"]
    noegle = str(record.get("handover_key") or record.get("finding_key") or "")
    assert godkendt_hash[:16] in noegle, f"noeglen baerer ikke versionen: {noegle!r}"
    # Intake keeps `finding_key` for replay dedup; the approved-version lineage is `handover_key`.
    hk = str(record.get("handover_key") or noegle)
    assert godkendt_hash[:16] in hk and f"nexus:{forslag['proposal_id']}" in hk


def test_task_status_er_begraenset_til_egne_forslag(butik, mandat, monkeypatch) -> None:
    """Point 7: the loop closes, but only through the principal's own proposal."""
    fra = "external:fra"
    kopi = json.loads(json.dumps(nx.EXTERNAL_PRINCIPALS))
    kopi[fra] = dict(kopi[CHATGPT])
    monkeypatch.setattr(nx, "EXTERNAL_PRINCIPALS", kopi)

    m_til = nx.resolve_external(CHATGPT)
    m_fra = nx.resolve_external(fra)
    forslag = nx.submit_proposal(m_til, title="Loekke", prompt="Undersoeg X")["proposal"]
    nx.approve_proposal(forslag["proposal_id"], approver="bjorn", expected_hash=forslag["payload_hash"])
    nx.hand_over(forslag["proposal_id"], actor="bjorn")

    eget = nx.task_status(m_til, forslag["proposal_id"])
    assert eget["status"] == "ok"
    assert eget["side_task_id"]
    assert eget["task"]["title"] == "Loekke"
    assert eget["lineage"]["approved_by"] == "bjorn"
    assert eget["lineage"]["approved_hash"] == forslag["payload_hash"]
    assert eget["lineage"]["handed_over_by"] == "bjorn"

    fremmed = nx.task_status(m_fra, forslag["proposal_id"])
    assert fremmed["status"] == "error"
    assert fremmed["code"] == "NOT_FOUND"

    # Not yet handed over → no task, and it says so instead of inventing one.
    ny = nx.submit_proposal(m_til, title="Ikke overdraget", prompt="P")["proposal"]
    uoverdraget = nx.task_status(m_til, ny["proposal_id"])
    assert uoverdraget["status"] == "ok"
    assert uoverdraget["side_task_id"]                      # registered by intake ...
    assert uoverdraget["governance_state"] == "awaiting_mandate"   # ... but not authorized
    assert uoverdraget["task"] is None


# ---------------------------------------------------------------------------
# Persisted attribution — the REAL bus and writer, not the recorder probe
# ---------------------------------------------------------------------------


def _isoleret_events_db(tmp_path, monkeypatch):
    """A tmp events table + a fresh EventBus writing to it."""
    import sqlite3

    db = tmp_path / "nexus_events.db"
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE events ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, "
        "payload_json TEXT NOT NULL, created_at TEXT NOT NULL, actor_json TEXT)"
    )
    conn.commit()
    conn.close()

    from core.runtime import db_core

    monkeypatch.setattr(db_core, "DB_PATH", Path(db))

    from core.eventbus import bus as bus_mod

    frisk = bus_mod.EventBus()
    monkeypatch.setattr(bus_mod.event_bus, "publish", frisk.publish)
    return db, frisk


def _laes_events(db):
    import sqlite3

    conn = sqlite3.connect(str(db))
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(
            "SELECT kind, payload_json, actor_json FROM events ORDER BY id"
        ).fetchall()]
    finally:
        conn.close()


def test_persisteret_attribution_gennem_hele_kaeden(butik, mandat, tmp_path, monkeypatch) -> None:
    """Point 6: submission, approval and hand-over must be readable back.

    The recorder probe proves the actor was set at the event's birth. This
    control proves the chain reaches SQLite with the RIGHT actor at each step —
    and that a failure to publish is visible in the proposal's own record
    instead of vanishing into a log line.
    """
    import json as _json

    from core.eventbus.context import with_actor_context

    db, bus = _isoleret_events_db(tmp_path, monkeypatch)

    ekstern_aktor = {
        "principal_id": CHATGPT, "role": "external_peer", "kind": "tool",
        "state": "authorized", "stage": "capability",
    }
    ejer_aktor = {
        "principal_id": "1246415163603816499", "role": "owner", "kind": "tool",
        "state": "authorized", "stage": "capability",
    }

    with with_actor_context(ekstern_aktor):
        forslag = nx.submit_proposal(mandat, title="Kaede", prompt="Undersoeg Y")["proposal"]
    with with_actor_context(ejer_aktor):
        nx.approve_proposal(
            forslag["proposal_id"], approver="1246415163603816499",
            expected_hash=forslag["payload_hash"],
        )
        nx.hand_over(forslag["proposal_id"], actor="1246415163603816499")

    bus.flush(timeout=10.0)
    raekker = _laes_events(db)

    efter_kind = {r["kind"]: r for r in raekker}
    assert "nexus.proposal_submitted" in efter_kind, [r["kind"] for r in raekker]
    assert "nexus.proposal_approved" in efter_kind
    assert "nexus.proposal_handed_over" in efter_kind

    # The ACTOR, read back from SQLite — not from the in-memory context.
    indsendt = _json.loads(efter_kind["nexus.proposal_submitted"]["actor_json"])
    assert indsendt["principal_id"] == CHATGPT, indsendt
    assert indsendt["role"] == "external_peer"

    godkendt = _json.loads(efter_kind["nexus.proposal_approved"]["actor_json"])
    assert godkendt["principal_id"] == "1246415163603816499", godkendt
    assert godkendt["role"] == "owner"

    overdraget = _json.loads(efter_kind["nexus.proposal_handed_over"]["actor_json"])
    assert overdraget["principal_id"] == "1246415163603816499", overdraget

    # And the payload still carries the proposal identity, so the rows are
    # reconcilable against the proposal store.
    nyttelast = _json.loads(efter_kind["nexus.proposal_handed_over"]["payload_json"])
    assert nyttelast["proposal_id"] == forslag["proposal_id"]
    assert nyttelast["status"] == "handed_over"


def test_publish_fejl_er_synlig_i_forslagets_historik(butik, mandat, monkeypatch) -> None:
    """Point 6, second half: a publish failure must not read as documented.

    Measured 2/12-2026: `_publish` caught the exception and logged a warning.
    A security-relevant step whose event never left looked fully documented to
    anyone reading the proposal afterwards.
    """
    from core.eventbus import bus as bus_mod

    def _braekkende_publish(*_a, **_kw):
        raise RuntimeError("bus nede")

    monkeypatch.setattr(bus_mod.event_bus, "publish", _braekkende_publish)

    svar = nx.submit_proposal(mandat, title="Fejl", prompt="P")
    assert svar["status"] == "ok", "en publish-fejl maa ikke blokere forslaget"

    record = nx._load()[svar["proposal"]["proposal_id"]]
    fejl = [h for h in record.get("history") or [] if h.get("event") == "event_publish_failed"]
    assert fejl, f"publish-fejlen blev ikke registreret: {record.get('history')}"
    assert fejl[0]["kind"] == "nexus.proposal_submitted"
    assert "bus nede" in fejl[0]["error"]


# ---------------------------------------------------------------------------
# Revocation is fail-closed — an unreadable list is NOT «nothing revoked»
# ---------------------------------------------------------------------------


@pytest.fixture()
def revsti(tmp_path, monkeypatch):
    """Redirect the revocation file (and everything else) to tmp."""
    sti = tmp_path / "nexus_revocations.json"
    monkeypatch.setattr(
        "core.runtime.state_store._path",
        lambda name: sti if name == "nexus_revocations" else tmp_path / f"{name}.json",
    )
    return sti


def test_manglende_liste_er_legitimt_tom(butik, revsti) -> None:
    """Absent is a real state: nothing has been revoked yet."""
    assert not revsti.exists()
    assert nx._revocations() == frozenset()
    assert nx.resolve_external(CHATGPT) is not None


def test_ulaeselig_liste_afviser_ekstern_adgang(butik, revsti) -> None:
    """Point 1: an unreadable list must not re-grant a revoked identity.

    The old `except` returned an empty set, so corrupting the file silently
    reinstated everyone who had ever been revoked.
    """
    revsti.write_text("{ dette er ikke json", encoding="utf-8")
    assert nx._revocations() is None, "en ulaeselig liste maa ikke laeses som tom"
    assert nx.resolve_external(CHATGPT) is None
    assert nx.er_ekstern_principal(CHATGPT) is True


def test_ugyldig_form_afvises_ogsaa(butik, revsti) -> None:
    """Valid JSON of the wrong shape is still an unresolved state."""
    revsti.write_text('{"revoked": "ikke en liste"}', encoding="utf-8")
    assert nx._revocations() is None
    assert nx.resolve_external(CHATGPT) is None


def test_uafklaret_liste_laaser_ikke_ejeren_ude(butik, revsti) -> None:
    """Fail-closed hits externals — the provable owner keeps his own surface."""
    from core.identity.users import get_owner

    revsti.write_text("ikke json", encoding="utf-8")
    ejer = get_owner()
    assert ejer is not None
    assert nx.er_ekstern_principal(ejer.discord_id) is False


def test_revoke_naegter_at_skrive_over_ulaeselig_liste(butik, revsti) -> None:
    """Writing over an unreadable list would DROP the revocations we cannot see."""
    revsti.write_text("ikke json", encoding="utf-8")
    svar = nx.revoke_principal(CHATGPT, reason="test")
    assert svar["status"] == "error"
    assert svar["code"] == "REVOCATION_STATE_UNRESOLVED"
    assert revsti.read_text(encoding="utf-8") == "ikke json"


def test_to_tilbagekaldelser_taber_ingen(butik, revsti) -> None:
    """Concurrent-safe read-modify-write: both ids survive."""
    nx.revoke_principal("external:en", reason="a")
    nx.revoke_principal("external:to", reason="b")
    assert nx._revocations() == frozenset({"external:en", "external:to"})
    nx.restore_principal("external:en")
    assert nx._revocations() == frozenset({"external:to"})


# ---------------------------------------------------------------------------
# autonomy_mode="inspect" is MECHANICALLY read-only
# ---------------------------------------------------------------------------


def test_side_task_inspect_er_mekanisk_read_only() -> None:
    """Point 2: the envelope must not contain a way around itself.

    Measured 2/12-2026: `side-task-inspect` held `bash`, so an inspect task
    could mutate anything through the shell while `write_file`/`edit_file`
    were correctly refused. A read-only contract with a shell in it is not a
    contract.
    """
    from core.services import run_autonomy_context as rac
    from core.tools.autonomous_tool_policy import allowed_tools_for_origin, is_allowed
    from core.tools.tool_scoping import is_tool_allowed

    sæt = allowed_tools_for_origin("side-task-inspect")
    assert "bash" not in sæt, "shell i inspect-konvolutten = ikke read-only"
    assert "write_file" not in sæt
    assert "edit_file" not in sæt
    assert "read_file" in sæt, "en read-only opgave skal kunne laese"

    # The difference to `local_write` is real — otherwise this test proves nothing.
    assert "bash" in allowed_tools_for_origin("side-task-local_write")

    tok = rac.set_autonomous(True)
    up = rac.set_user_present(False)
    try:
        with rac.run_identity_scope("run-test", "side-task-inspect"):
            # An allowed read passes.
            assert is_allowed("read_file") is True
            # A mutation is refused at the policy gate.
            assert is_allowed("write_file") is False
            assert is_allowed("edit_file") is False
            assert is_allowed("bash") is False
            # Delegation cannot bypass: `call_loaded_tool` is permitted, but
            # the RESOLVED name is re-checked at the execution boundary.
            assert is_allowed("call_loaded_tool") is True
            assert is_tool_allowed(role="", scope="", name="write_file") is False
            assert is_tool_allowed(role="", scope="", name="read_file") is True
    finally:
        rac.reset_user_present(up)
        rac.reset_autonomous(tok)


# ---------------------------------------------------------------------------
# Delivery: the actual work result, without internal storage paths
# ---------------------------------------------------------------------------


@pytest.fixture()
def opgave_lager(tmp_path, monkeypatch):
    """Redirect BOTH the proposal store and the side-task store to tmp."""
    prop = tmp_path / "nexus_proposals.json"
    monkeypatch.setattr(nx, "_lager", lambda: prop)
    monkeypatch.setattr(
        "core.runtime.state_store._path",
        lambda name: tmp_path / f"{name}.json",
    )
    return prop


def test_task_status_viser_resultat_og_ikke_lagersti(opgave_lager, mandat) -> None:
    """Point 3: a delivered result — not the mandate, and not a filesystem path."""
    from core.services import side_tasks

    forslag = nx.submit_proposal(mandat, title="Laes", prompt="Laes X")["proposal"]
    nx.approve_proposal(
        forslag["proposal_id"], approver="bjorn", expected_hash=forslag["payload_hash"]
    )
    ov = nx.hand_over(forslag["proposal_id"], actor="bjorn")
    assert ov["status"] == "ok"
    side_tasks.resolve(
        ov["side_task_id"],
        decision="completed",
        bevis="laeste X og fandt Y",
        lukket_af="jarvis",
    )

    st = nx.task_status(mandat, forslag["proposal_id"])
    assert st["status"] == "ok"
    assert st["task"]["bevis"] == "laeste X og fandt Y"
    assert st["task"]["status"] == "completed"
    assert st["task"]["lukket_af"], "hvem lukkede opgaven skal kunne laeses"

    # No internal storage path anywhere in the collaborator's view.
    raa = json.dumps(st, ensure_ascii=False)
    assert "side_tasks.json" not in raa, f"lagersti laekket: {raa}"
    assert "original" not in st["task"]["mandat"]



def test_muse_has_peer_parity_and_bidirectional_addressing(monkeypatch):
    monkeypatch.setattr(nx, "_revocations", lambda: frozenset())
    muse = nx.resolve_external("external:muse")
    assert muse and muse["display_name"] == "Muse"
    for peer in ("external:chatgpt", "external:claude"):
        other = nx.resolve_external(peer)
        for field in ("capabilities", "max_side_effect", "runtime_authority", "delegation", "agent_pool"):
            assert muse[field] == other[field]
        assert nx.may_address(muse, peer)[0]
        assert nx.may_address(other, "external:muse")[0]
    assert nx.may_address(nx.resolve_principal("jarvis"), "external:muse")[0]
    assert not nx.may_address(muse, "external:unknown")[0]
    assert muse["runtime_authority"] == "none"
    assert muse["max_side_effect"] == "none"
    monkeypatch.setattr(nx, "_revocations", lambda: frozenset({"external:muse"}))
    assert nx.resolve_external("external:muse") is None
    assert nx.resolve_external("external:chatgpt") is not None
