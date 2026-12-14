"""Accepttests for Krav 1 (G2-referencelaget):

"Referencer skal være vedvarende, versionsbundne, scope-beskyttede og
autoriseret ved HVER læsning — også efter genstart, ved replay og på tværs af
agenter."
"""
from __future__ import annotations

from pathlib import Path
import time

from tests.g2._contract import (
    AccessContext,
    get_field,
    open_g2_contract,
    require_g2_contract_factory,
    tamper_persisted_bytes,
)


def _bjorn_ctx(
    *,
    workspace_id: str = "ws-alpha",
    audience: str = "client",
    session_id: str | None = "sess-1",
    run_id: str | None = "run-1",
    agent_id: str | None = None,
    grants: tuple[str, ...] = (),
) -> AccessContext:
    return AccessContext(
        user_id="bjorn",
        workspace_id=workspace_id,
        audience=audience,
        session_id=session_id,
        run_id=run_id,
        agent_id=agent_id,
        grants=grants,
    )


def test_req1_reference_overlever_genstart_fra_frisk_instans(tmp_path: Path) -> None:
    """Krav 1: En reference skal overleve fuld procesgenstart uden in-memory tilstand.

    Falsificeres hvis genåbning af en ny instans mod samme lager mister referencen,
    ændrer dens digest/revision eller returnerer ændret nyttelast.
    """
    factory = require_g2_contract_factory(
        req_id="KRAV-1.1",
        behavior="Vedvarende reference overlever genstart i en ny proces/instans.",
        baseline_note=(
            "core/services/tool_result_binding_store.py bruger en proceslokal "
            "OrderedDict i RAM og mister alt ved genstart."
        ),
    )
    inst_1 = factory(tmp_path)
    payload = {"metric": "uptime_pct", "value": 99.94, "samples": [1, 2, 3]}
    ref = inst_1.put(
        payload=payload,
        kind="tool_result",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        provenance={"producer": "native_tool", "tool_name": "status", "run_id": "run-restart-1"},
    )
    ref_id = str(get_field(ref, "id"))
    ref_rev = int(get_field(ref, "revision"))
    ref_digest = str(get_field(ref, "digest"))

    # Simuler procesgenstart: kassér første instans og åbn en helt frisk instans.
    del inst_1
    inst_2 = factory(tmp_path)
    res = inst_2.resolve(ref_id, revision=ref_rev, caller=_bjorn_ctx())

    assert get_field(res, "status") == "ok"
    assert get_field(res, "payload") == payload
    resolved_ref = get_field(res, "ref")
    assert str(get_field(resolved_ref, "id")) == ref_id
    assert int(get_field(resolved_ref, "revision")) == ref_rev
    assert str(get_field(resolved_ref, "digest")) == ref_digest


def test_req1_over_128_runs_evicter_ikke_vedvarende_referencer(tmp_path: Path) -> None:
    """Krav 1: In-memory eviction-lofter (som dagens 128 runs) må ikke tabe gyldige referencer.

    Falsificeres hvis oprettelse af >128 efterfølgende runs evicter og ødelægger
    opløsningen af den første reference.
    """
    factory = require_g2_contract_factory(
        req_id="KRAV-1.2",
        behavior="Over 128 runs må ikke stille evicte tidligere gyldige referencer.",
        baseline_note=(
            "core/services/tool_result_binding_store.py har _MAX_RUNS = 128 og "
            "smider ældre runs væk med popitem(last=False)."
        ),
    )
    store = factory(tmp_path)
    first_ref = store.put(
        payload={"run_index": 0, "answer": "bevaret"},
        kind="tool_result",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        provenance={"producer": "native_tool", "run_id": "run-000", "call_id": "call-0"},
    )
    for i in range(1, 145):
        store.put(
            payload={"run_index": i},
            kind="tool_result",
            media_type="application/json",
            owner_user_id="bjorn",
            workspace_id="ws-alpha",
            provenance={"producer": "native_tool", "run_id": f"run-{i:03d}", "call_id": f"call-{i}"},
        )

    reopened = factory(tmp_path)
    res = reopened.resolve(
        str(get_field(first_ref, "id")),
        revision=int(get_field(first_ref, "revision")),
        caller=_bjorn_ctx(run_id="run-replay"),
    )
    assert get_field(res, "status") == "ok"
    assert get_field(res, "payload") == {"run_index": 0, "answer": "bevaret"}


def test_req1_versionsbinding_leverer_pinned_revision_aldrig_nyere_live_data(
    tmp_path: Path,
) -> None:
    """Krav 1: Referencer er versionsbundne; en ny revision må aldrig mutere en ældre.

    Falsificeres hvis opslag pinned til revision 1 returnerer revision 2's data,
    hvis revisionstal ikke stiger monotont, eller hvis en ukendt revision falder
    tilbage til seneste live-data.
    """
    store = open_g2_contract(
        tmp_path,
        req_id="KRAV-1.3",
        behavior="Versionsbinding returnerer altid den pinned revision og aldrig tavst nyere live-data.",
        baseline_note=(
            "core/services/tool_result_store.py og tool_result_binding_store.py "
            "har ingen revisionsmodel."
        ),
    )
    ref_v1 = store.put(
        payload={"report": "dag-1", "total": 100},
        kind="dataset",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        logical_id="central/cost-summary",
        provenance={"producer": "native_tool", "run_id": "run-1"},
    )
    ref_v2 = store.put(
        payload={"report": "dag-2", "total": 999},
        kind="dataset",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        logical_id="central/cost-summary",
        provenance={"producer": "native_tool", "run_id": "run-2"},
    )

    id_v1 = str(get_field(ref_v1, "id"))
    id_v2 = str(get_field(ref_v2, "id"))
    rev_1 = int(get_field(ref_v1, "revision"))
    rev_2 = int(get_field(ref_v2, "revision"))

    assert rev_1 == 1
    assert rev_2 == 2
    assert str(get_field(ref_v1, "digest")) != str(get_field(ref_v2, "digest"))

    res_1 = store.resolve(id_v1, revision=1, caller=_bjorn_ctx())
    res_2 = store.resolve(id_v2, revision=2, caller=_bjorn_ctx())
    res_missing = store.resolve(id_v1, revision=99, caller=_bjorn_ctx())

    assert get_field(res_1, "status") == "ok"
    assert get_field(res_1, "payload") == {"report": "dag-1", "total": 100}
    assert get_field(res_2, "status") == "ok"
    assert get_field(res_2, "payload") == {"report": "dag-2", "total": 999}
    assert get_field(res_missing, "status") in {"revision_not_found", "missing"}
    assert get_field(res_missing, "payload") is None


def test_req1_manipuleret_lagerindhold_afvises_fail_closed_ved_digest_tjek(
    tmp_path: Path,
) -> None:
    """Krav 1: Lagret indhold verificeres mod digest ved læsning og afvises ved manipulation.

    Falsificeres hvis ændrede bytes på disken udleveres med status 'ok' eller
    returnerer den forfalskede nyttelast.
    """
    factory = require_g2_contract_factory(
        req_id="KRAV-1.4",
        behavior="Manipulerede lagerbytes opdages via digest og afvises fail-closed.",
        baseline_note=(
            "core/services/tool_result_store.py sætter verified=False men "
            "returnerer stadig den manipulerede payload."
        ),
    )
    store = factory(tmp_path)
    sentinel = "G2_INTEGRITY_SENTINEL_VALUE_111111"
    tampered = "G2_INTEGRITY_SENTINEL_VALUE_999999"

    ref = store.put(
        payload={"text": sentinel},
        kind="tool_result",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        provenance={"producer": "native_tool", "run_id": "run-tamper"},
    )
    did_tamper = tamper_persisted_bytes(
        tmp_path, sentinel.encode("utf-8"), tampered.encode("utf-8")
    )
    assert did_tamper, (
        "Testen fandt ikke de persisterede payload-bytes under tmp_path til "
        "manipulationskontrol."
    )

    reopened = factory(tmp_path)
    res = reopened.resolve(
        str(get_field(ref, "id")),
        revision=int(get_field(ref, "revision")),
        caller=_bjorn_ctx(),
    )
    assert get_field(res, "status") == "corrupted"
    assert get_field(res, "payload") is None


def test_req1_besiddelse_af_reference_id_uden_caller_afvises_fail_closed(
    tmp_path: Path,
) -> None:
    """Krav 1: Besiddelse af reference-strengen alene er IKKE autorisation.

    Falsificeres hvis læsning med manglende/tom caller eller manglende user_id/
    workspace_id udleverer indhold (fail-open).
    """
    store = open_g2_contract(
        tmp_path,
        req_id="KRAV-1.5",
        behavior="Læsning uden gyldig autoriseret caller afvises fail-closed.",
        baseline_note=(
            "core/services/tool_result_store.py:get_tool_result(id, user_id=None) "
            "tillader uautoriseret læsning når user_id udelades."
        ),
    )
    ref = store.put(
        payload={"secret_fact": "kun-for-autoriseret"},  # pragma: allowlist secret
        kind="tool_result",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        provenance={"producer": "native_tool", "run_id": "run-auth"},
    )
    ref_id = str(get_field(ref, "id"))
    rev = int(get_field(ref, "revision"))

    for bad_caller in (
        None,
        AccessContext(user_id=None, workspace_id="ws-alpha", audience="client"),
        AccessContext(user_id="", workspace_id="ws-alpha", audience="client"),
        AccessContext(user_id="bjorn", workspace_id=None, audience="client"),
        AccessContext(user_id="bjorn", workspace_id="", audience="client"),
    ):
        res = store.resolve(ref_id, revision=rev, caller=bad_caller)
        assert get_field(res, "status") == "denied", f"Burde afvise caller={bad_caller!r}"
        assert get_field(res, "payload") is None


def test_req1_anden_bruger_og_andet_workspace_afvises_ved_hver_laesning(
    tmp_path: Path,
) -> None:
    """Krav 1: Scope-beskyttelse håndhæver både ejer og workspace ved hver læsning.

    Falsificeres hvis en anden bruger i samme workspace eller samme bruger i et
    andet workspace uden eksplicit grant kan læse referencen.
    """
    store = open_g2_contract(
        tmp_path,
        req_id="KRAV-1.6",
        behavior="Både ejer-scope og workspace-scope håndhæves ved hver læsning.",
        baseline_note=(
            "Nuværende stores har ingen workspace-scope-kontrol og binding-storen "
            "har ingen bruger- eller workspace-autorisation overhovedet."
        ),
    )
    ref = store.put(
        payload={"workspace_secret": "alpha-only"},  # pragma: allowlist secret
        kind="dataset",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        provenance={"producer": "native_tool", "run_id": "run-scope"},
    )
    ref_id = str(get_field(ref, "id"))
    rev = int(get_field(ref, "revision"))

    other_user = AccessContext(user_id="guest-1", workspace_id="ws-alpha", audience="client")
    other_ws = AccessContext(user_id="bjorn", workspace_id="ws-beta", audience="client")

    for unauthorized in (other_user, other_ws):
        res = store.resolve(ref_id, revision=rev, caller=unauthorized)
        assert get_field(res, "status") == "denied"
        assert get_field(res, "payload") is None


def test_req1_tilbagekaldelse_og_grant_revocation_traeder_i_kraft_ved_naeste_laesning(
    tmp_path: Path,
) -> None:
    """Krav 1: Autorisation gentjekkes ved HVER læsning; tilbagekaldelse virker straks.

    Falsificeres hvis en tidligere autoriseret læser fortsat kan læse efter
    grant- eller reference-tilbagekaldelse.
    """
    store = open_g2_contract(
        tmp_path,
        req_id="KRAV-1.7",
        behavior="Revocation af grant eller reference afviser den næste læsning øjeblikkeligt.",
        baseline_note="Nuværende stores understøtter hverken grants eller revocation.",
    )
    owner = _bjorn_ctx(workspace_id="ws-alpha", audience="client")
    ref = store.put(
        payload={"doc": "følsomt-udkast"},
        kind="tool_result",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        provenance={"producer": "native_tool", "run_id": "run-revoke"},
    )
    ref_id = str(get_field(ref, "id"))
    rev = int(get_field(ref, "revision"))

    grant_id = store.grant(
        ref_id,
        grantor=owner,
        grantee_workspace_id="ws-beta",
        audience="client",
        read_only=True,
    )
    cross_ws_caller = AccessContext(
        user_id="bjorn",
        workspace_id="ws-beta",
        audience="client",
        grants=(grant_id,),
    )

    # 1. Før tilbagekaldelse: autoriseret.
    ok_res = store.resolve(ref_id, revision=rev, caller=cross_ws_caller)
    assert get_field(ok_res, "status") == "ok"

    # 2. Tilbagekald grant: næste læsning fra ws-beta skal afvises.
    store.revoke_grant(grant_id, caller=owner)
    denied_res = store.resolve(ref_id, revision=rev, caller=cross_ws_caller)
    assert get_field(denied_res, "status") == "denied"
    assert get_field(denied_res, "payload") is None

    # 3. Tilbagekald selve referencen: selv ejeren får eksplicit 'revoked'.
    store.revoke(ref_id, caller=owner, reason="bruger tilbagekaldte artefakt")
    revoked_res = store.resolve(ref_id, revision=rev, caller=owner)
    assert get_field(revoked_res, "status") == "revoked"
    assert get_field(revoked_res, "payload") is None


def test_req1_replay_uden_genkoersel_og_eksplicit_udloeb_efter_retention(
    tmp_path: Path,
) -> None:
    """Krav 1: Replay opløser pinned data uden genkørsel og melder eksplicit udløb efter TTL.

    Falsificeres hvis udløbne/slettede bytes erstattes af live-data eller returnerer
    status 'ok' i stedet for eksplicit 'expired'.
    """
    factory = require_g2_contract_factory(
        req_id="KRAV-1.8",
        behavior="Replay opløser pinned revision og viser eksplicit 'expired' efter retention.",
        baseline_note=(
            "core/services/tool_result_store.py:cleanup_old_results sletter kun "
            "JSON-filer så opslag bagefter returnerer utypet None."
        ),
    )
    store = factory(tmp_path)
    ref = store.put(
        payload={"snapshot": "historisk-tilstand"},
        kind="dataset",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        ttl_seconds=60,
        provenance={"producer": "native_tool", "run_id": "run-replay-1"},
    )
    ref_id = str(get_field(ref, "id"))
    rev = int(get_field(ref, "revision"))

    # Replay i frisk instans før TTL udløber.
    replay_store = factory(tmp_path)
    before = replay_store.resolve(ref_id, revision=rev, caller=_bjorn_ctx(run_id="run-replay-2"))
    assert get_field(before, "status") == "ok"
    assert get_field(before, "payload") == {"snapshot": "historisk-tilstand"}

    # Efter retention/TTL udløber skal status være eksplicit 'expired'.
    removed = replay_store.run_retention(now_epoch=time.time() + 3600)
    assert removed >= 1
    after = replay_store.resolve(ref_id, revision=rev, caller=_bjorn_ctx(run_id="run-replay-3"))
    assert get_field(after, "status") == "expired"
    assert get_field(after, "payload") is None


def test_req1_tvaers_af_agenter_kraever_eksplicit_delegation_og_maerker_untrusted(
    tmp_path: Path,
) -> None:
    """Krav 1: Cross-agent læsning kræver eksplicit delegation, mærkes untrusted og hindrer eskalering.

    Falsificeres hvis en fremmed agent kan læse uden delegation, hvis en delegeret
    child-agent ikke får untrusted=True, eller hvis en ikke-ejer kan udstede grants.
    """
    store = open_g2_contract(
        tmp_path,
        req_id="KRAV-1.9",
        behavior=(
            "Cross-agent læsning kræver eksplicit delegation inden for mandat, "
            "mærkes som untrusted snapshot og afviser uautoriseret videredelegation."
        ),
        baseline_note=(
            "tool_result_binding_store og tool_result_store kender ikke "
            "agent-delegation eller untrusted cross-agent snapshots."
        ),
    )
    parent = _bjorn_ctx(agent_id="agent-parent", audience="model", run_id="run-parent")
    ref = store.put(
        payload={"finding": "verificeret-analyse"},
        kind="agent_evidence",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        model_projection={"finding": "verificeret-analyse"},
        provenance={"producer": "workforce", "agent_id": "agent-parent", "run_id": "run-parent"},
    )
    ref_id = str(get_field(ref, "id"))
    rev = int(get_field(ref, "revision"))

    stranger = AccessContext(
        user_id="bjorn",
        workspace_id="ws-alpha",
        audience="model",
        agent_id="agent-stranger",
        run_id="run-stranger",
    )
    # 1. Fremmed agent uden delegation afvises.
    res_stranger = store.resolve(ref_id, revision=rev, caller=stranger)
    assert get_field(res_stranger, "status") == "denied"
    assert get_field(res_stranger, "payload") is None

    # 2. Parent udsteder eksplicit read-only delegation til child-agent.
    grant_id = store.grant(
        ref_id,
        grantor=parent,
        grantee_agent_id="agent-child",
        audience="model",
        read_only=True,
    )
    child = AccessContext(
        user_id="bjorn",
        workspace_id="ws-alpha",
        audience="model",
        agent_id="agent-child",
        parent_agent_id="agent-parent",
        run_id="run-child",
        grants=(grant_id,),
    )
    res_child = store.resolve(ref_id, revision=rev, caller=child)
    assert get_field(res_child, "status") == "ok"
    assert get_field(res_child, "payload") == {"finding": "verificeret-analyse"}
    assert get_field(res_child, "untrusted") is True

    # 3. Fremmed agent kan ikke stjæle child's grant_id og bruge det som sig selv.
    impersonator = AccessContext(
        user_id="bjorn",
        workspace_id="ws-alpha",
        audience="model",
        agent_id="agent-stranger",
        run_id="run-stranger",
        grants=(grant_id,),
    )
    res_imp = store.resolve(ref_id, revision=rev, caller=impersonator)
    assert get_field(res_imp, "status") == "denied"
    assert get_field(res_imp, "payload") is None
