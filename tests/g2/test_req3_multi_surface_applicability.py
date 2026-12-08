"""Accepttests for Krav 3 (G2-referencelaget):

"Kontrakten skal være anvendelig for native tools, kommende PTC, workforce,
DIL, HTML og medier — ikke kun visible chat."
"""
from __future__ import annotations

import json
from pathlib import Path

from tests.g2._contract import (
    TINY_AUDIO_BYTES,
    TINY_MP4_BYTES,
    TINY_PNG_BYTES,
    AccessContext,
    get_field,
    make_large_dataset,
    open_g2_contract,
    require_g2_contract_factory,
)


def test_req3_native_tool_udsteder_uigennemsigtig_reference_uden_raa_spild_sti(
    tmp_path: Path,
) -> None:
    """Krav 3 (native tools): Overstort native tool-output bruger uigennemsigtig reference, ikke rå filsti.

    Falsificeres hvis model-tokenet afslører en absolut filsti (som dagens spild.py)
    eller hvis fuldt indhold ikke kan genfindes tabsfrit via autoriseret resolve.
    """
    store = open_g2_contract(
        tmp_path,
        req_id="KRAV-3.1",
        behavior="Native tool-output lagres bag uigennemsigtig, autoriseret reference uden rå host-sti.",
        baseline_note=(
            "core/services/spild.py returnerer rå filsti i teksthenvisningen "
            "uden autorisation eller versionsbinding."
        ),
    )
    large_output = "\n".join(f"linje-{i:05d}: logpost fra native bash" for i in range(600))
    ref = store.put(
        payload=large_output,
        kind="tool_result",
        media_type="text/plain",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        model_projection={"summary": "600 loglinjer", "lines": 600},
        provenance={
            "producer": "native_tool",
            "lane": "visible",
            "tool_name": "bash",
            "run_id": "run-native-1",
            "call_id": "call-native-1",
        },
    )
    token = store.render_model_token(ref)
    assert str(tmp_path) not in token
    assert "/home/" not in token
    assert "/tmp/" not in token
    assert str(get_field(ref, "id")) in token

    res = store.resolve(
        str(get_field(ref, "id")),
        revision=int(get_field(ref, "revision")),
        caller=AccessContext(user_id="bjorn", workspace_id="ws-alpha", audience="client"),
    )
    assert get_field(res, "status") == "ok"
    assert get_field(res, "payload") == large_output
    assert get_field(res, "complete") is True


def test_req3_ptc_program_kan_oprette_og_inspicere_dataset_reference_under_samme_kontrakt(
    tmp_path: Path,
) -> None:
    """Krav 3 (kommende PTC): PTC kan udgive typede dataset-referencer med separat inspect-projektion.

    Falsificeres hvis PTC-proveniens (program_id, parent_call_id, lane='ptc')
    ikke understøttes eller hvis model-inspect lækker rå dataset-bytes.
    """
    store = open_g2_contract(
        tmp_path,
        req_id="KRAV-3.2",
        behavior="PTC-programmer kan oprette/opløse dataset-referencer under den fælles G2-kontrakt.",
        baseline_note="Intet G2-referencelag understøtter PTC-proveniens og inspect-projektion.",
    )
    dataset = make_large_dataset(rows=300)
    inspect_view = {"top_region": "region-4", "row_count": 300}
    ref = store.put(
        payload=dataset,
        kind="dataset",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        model_projection=inspect_view,
        metadata={"row_count": 300, "columns": dataset["columns"]},
        provenance={
            "producer": "ptc",
            "lane": "ptc",
            "run_id": "run-ptc-1",
            "parent_call_id": "call-outer-1",
            "program_id": "prog-42",
        },
    )
    prov = get_field(ref, "provenance")
    assert prov.get("producer") == "ptc"
    assert prov.get("program_id") == "prog-42"

    ptc_model = AccessContext(
        user_id="bjorn", workspace_id="ws-alpha", audience="model", lane="ptc", run_id="run-ptc-1"
    )
    ptc_client = AccessContext(
        user_id="bjorn", workspace_id="ws-alpha", audience="client", lane="ptc", run_id="run-ptc-1"
    )
    res_m = store.resolve(str(get_field(ref, "id")), revision=1, caller=ptc_model)
    res_c = store.resolve(str(get_field(ref, "id")), revision=1, caller=ptc_client)

    assert get_field(res_m, "status") == "ok"
    assert get_field(res_m, "payload") == inspect_view
    assert get_field(res_c, "status") == "ok"
    assert len(get_field(res_c, "payload")["rows"]) == 300


def test_req3_workforce_og_baggrunds_lane_fungerer_uden_visible_chat_session(
    tmp_path: Path,
) -> None:
    """Krav 3 (workforce / non-visible lanes): Kontrakten må ikke kræve en visible chat-session.

    Falsificeres hvis oprettelse, delegation eller opløsning fejler når session_id=None
    og lane er 'workforce' eller 'daemon'.
    """
    factory = require_g2_contract_factory(
        req_id="KRAV-3.3",
        behavior="Workforce og baggrunds-lanes kan udstede og dele referencer uden visible chat-session.",
        baseline_note=(
            "Nuværende binding-store er bundet til visible_followup_results og "
            "visible chat-runder."
        ),
    )
    store = factory(tmp_path)
    worker = AccessContext(
        user_id="bjorn",
        workspace_id="ws-alpha",
        audience="model",
        session_id=None,
        run_id="wf-run-7",
        agent_id="worker-audit-1",
        lane="workforce",
    )
    ref = store.put(
        payload={"checks_passed": 12, "findings": ["ingen regression"]},
        kind="agent_evidence",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        model_projection={"checks_passed": 12, "findings": ["ingen regression"]},
        provenance={
            "producer": "workforce",
            "lane": "workforce",
            "workflow_id": "wf-nightly",
            "agent_id": "worker-audit-1",
        },
    )
    grant_id = store.grant(
        str(get_field(ref, "id")),
        grantor=worker,
        grantee_agent_id="daemon-coordinator",
        audience="model",
        read_only=True,
    )

    reopened = factory(tmp_path)
    coordinator = AccessContext(
        user_id="bjorn",
        workspace_id="ws-alpha",
        audience="model",
        session_id=None,
        run_id="daemon-run-8",
        agent_id="daemon-coordinator",
        lane="daemon",
        grants=(grant_id,),
    )
    res = reopened.resolve(str(get_field(ref, "id")), revision=1, caller=coordinator)
    assert get_field(res, "status") == "ok"
    assert get_field(res, "payload") == {"checks_passed": 12, "findings": ["ingen regression"]}
    assert get_field(res, "untrusted") is True


def test_req3_dil_binding_oploeser_vedvarende_versionsbundet_reference_og_afviser_uautoriseret(
    tmp_path: Path,
) -> None:
    """Krav 3 (DIL): DIL-bindinger opløser vedvarende, versionsbundne referencer efter genstart og håndhæver scope.

    Falsificeres hvis DIL-binding ikke overlever genstart, lækker værdier til en
    uautoriseret caller, eller tillader vilkårlig ikke-skalar rå JSON-injektion i skalar-felt.
    """
    factory = require_g2_contract_factory(
        req_id="KRAV-3.4",
        behavior="DIL-binding opløser vedvarende, versionsbundne og autoriserede referencer efter genstart.",
        baseline_note=(
            "core/services/jarvis_ui_guard.py:_bind_refs bruger den proceslokale "
            "tool_result_binding_store uden persistens, revision eller autorisation."
        ),
    )
    store = factory(tmp_path)
    ref = store.put(
        payload={
            "current": {"temperature": 6.91},
            "raw_nested": {"should_not_inline": [1, 2, 3]},
        },
        kind="tool_result",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        provenance={"producer": "native_tool", "tool_name": "weather", "run_id": "run-dil"},
    )
    ref_id = str(get_field(ref, "id"))
    rev = int(get_field(ref, "revision"))

    reopened = factory(tmp_path)
    spec_ok = {
        "type": "progress",
        "items": [{"label": "Temperatur", "value": f"{{ref:{ref_id}@{rev}.current.temperature}}"}],
    }
    authorized = AccessContext(
        user_id="bjorn", workspace_id="ws-alpha", audience="client", lane="dil"
    )
    bound, errors = reopened.bind_dil(spec_ok, caller=authorized)
    assert not errors
    assert bound["items"][0]["value"] == 6.91

    # Uautoriseret caller må ikke få opløst værdien.
    unauthorized = AccessContext(
        user_id="stranger", workspace_id="ws-alpha", audience="client", lane="dil"
    )
    bound_denied, errors_denied = reopened.bind_dil(spec_ok, caller=unauthorized)
    assert errors_denied
    assert "6.91" not in json.dumps(bound_denied)

    # Ikke-skalar objekt må ikke blindt injiceres i et skalar-bindingfelt.
    spec_obj = {
        "type": "progress",
        "items": [{"label": "Objekt", "value": f"{{ref:{ref_id}@{rev}.raw_nested}}"}],
    }
    _, errors_obj = reopened.bind_dil(spec_obj, caller=authorized)
    assert errors_obj


def test_req3_html_widget_hydrerer_reference_parent_medieret_uden_netvaerk_eller_raa_sti(
    tmp_path: Path,
) -> None:
    """Krav 3 (HTML): HTML-præsentation hydrerer data parent-medieret med revision-pinning og uden netværk/host-sti.

    Falsificeres hvis hydreringen kræver/returnerer http(s)-URL, lækker intern host-sti,
    eller tillader uautoriseret caller / forkert revision.
    """
    store = open_g2_contract(
        tmp_path,
        req_id="KRAV-3.5",
        behavior="HTML-widgets hydrerer autoriserede referencer parent-medieret uden netværks-URL eller rå sti.",
        baseline_note=(
            "core/services/widget_dokument.py har CSP default-src 'none', men der "
            "findes endnu ingen G2-reference-hydreringsbro."
        ),
    )
    dataset = make_large_dataset(rows=50)
    data_ref = store.put(
        payload=dataset,
        kind="dataset",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        provenance={"producer": "html", "lane": "html", "run_id": "run-html"},
    )
    ref_id = str(get_field(data_ref, "id"))
    rev = int(get_field(data_ref, "revision"))

    client = AccessContext(
        user_id="bjorn", workspace_id="ws-alpha", audience="client", lane="html"
    )
    packet = store.hydrate_for_html(ref_id, revision=rev, caller=client)
    serialized = json.dumps(packet, ensure_ascii=False)

    assert get_field(packet, "status") == "ok"
    assert int(get_field(packet, "revision")) == rev
    assert "http://" not in serialized
    assert "https://" not in serialized
    assert str(tmp_path) not in serialized

    # Uautoriseret caller skal afvises også i HTML-hydreringsvejen.
    denied = store.hydrate_for_html(
        ref_id,
        revision=rev,
        caller=AccessContext(user_id="guest", workspace_id="ws-alpha", audience="client", lane="html"),
    )
    assert get_field(denied, "status") == "denied"
    assert get_field(denied, "payload") is None


def test_req3_medier_billede_video_lyd_bruger_samme_autoritative_referencekontrakt(
    tmp_path: Path,
) -> None:
    """Krav 3 (medier): Billede, video og lyd understøttes som førsteklasses referencer med byte-integritet.

    Falsificeres hvis et af de tre medietyper ikke kan lagres/opløses tabsfrit
    efter genstart eller omgår scope-autorisation.
    """
    factory = require_g2_contract_factory(
        req_id="KRAV-3.6",
        behavior="Billede, video og lyd repræsenteres og autoriseres gennem den samme G2-referencekontrakt.",
        baseline_note=(
            "core/services/media_artifact.py er endnu ikke samlet med "
            "tool-resultater og DIL under én autoritativ G2-referencekontrakt."
        ),
    )
    store = factory(tmp_path)
    cases = [
        ("image", "image/png", TINY_PNG_BYTES, {"width": 1, "height": 1}),
        ("video", "video/mp4", TINY_MP4_BYTES, {"duration_ms": 1500}),
        ("audio", "audio/mpeg", TINY_AUDIO_BYTES, {"duration_ms": 800}),
    ]
    refs = []
    for kind, mime, raw, meta in cases:
        ref = store.put(
            payload=raw,
            kind=kind,
            media_type=mime,
            owner_user_id="bjorn",
            workspace_id="ws-alpha",
            metadata=meta,
            provenance={"producer": "media", "lane": "media", "run_id": f"run-{kind}"},
        )
        refs.append((ref, raw, mime))

    reopened = factory(tmp_path)
    owner_client = AccessContext(
        user_id="bjorn", workspace_id="ws-alpha", audience="client", lane="media"
    )
    other_ws = AccessContext(
        user_id="bjorn", workspace_id="ws-other", audience="client", lane="media"
    )
    for ref, raw, mime in refs:
        ref_id = str(get_field(ref, "id"))
        rev = int(get_field(ref, "revision"))
        ok = reopened.resolve(ref_id, revision=rev, caller=owner_client)
        assert get_field(ok, "status") == "ok"
        assert get_field(ok, "payload") == raw
        assert str(get_field(get_field(ok, "ref"), "media_type")) == mime

        denied = reopened.resolve(ref_id, revision=rev, caller=other_ws)
        assert get_field(denied, "status") == "denied"
        assert get_field(denied, "payload") is None


def test_req3_faelles_kanonisk_kuvert_paa_tvaers_af_alle_seks_flader(tmp_path: Path) -> None:
    """Krav 3 (tværgående kontrakt): Alle 6 flader producerer én ensartet kanonisk referencekuvert.

    Falsificeres hvis nogen af de seks producenter mangler de påkrævede felter
    (id, revision, digest, kind, media_type, bytes, created_at, provenance, scope)
    eller producerer kolliderende/gennemsigtige ID'er.
    """
    store = open_g2_contract(
        tmp_path,
        req_id="KRAV-3.7",
        behavior="Alle seks flader (native, PTC, workforce, DIL, HTML, medier) deler én kanonisk kuvert.",
        baseline_note=(
            "I dag er tool_result_store, tool_result_binding_store, spild, "
            "widget_dokument og media_artifact fem særskilte formater."
        ),
    )
    producers = [
        ("native_tool", "tool_result", "text/plain", "output fra bash"),
        ("ptc", "dataset", "application/json", {"rows": [{"a": 1}]}),
        ("workforce", "agent_evidence", "application/json", {"status": "verified"}),
        ("dil", "dil", "application/json", {"type": "stats", "items": []}),
        ("html", "html", "text/html", "<section>rapport</section>"),
        ("media", "image", "image/png", TINY_PNG_BYTES),
    ]
    seen_ids: set[str] = set()
    client = AccessContext(user_id="bjorn", workspace_id="ws-alpha", audience="client")

    for producer, kind, mime, payload in producers:
        ref = store.put(
            payload=payload,
            kind=kind,
            media_type=mime,
            owner_user_id="bjorn",
            workspace_id="ws-alpha",
            provenance={"producer": producer, "lane": producer},
        )
        ref_id = str(get_field(ref, "id") or "")
        assert ref_id and ref_id not in seen_ids
        assert ".." not in ref_id and "/" not in ref_id and "\\" not in ref_id
        seen_ids.add(ref_id)

        assert int(get_field(ref, "revision")) >= 1
        assert str(get_field(ref, "digest") or "").startswith("sha256:")
        assert str(get_field(ref, "kind")) == kind
        assert str(get_field(ref, "media_type")) == mime
        assert int(get_field(ref, "bytes")) > 0
        assert str(get_field(ref, "created_at") or "")
        assert get_field(ref, "provenance")
        assert get_field(ref, "scope")

        resolved = store.resolve(ref_id, revision=int(get_field(ref, "revision")), caller=client)
        assert get_field(resolved, "status") == "ok"
