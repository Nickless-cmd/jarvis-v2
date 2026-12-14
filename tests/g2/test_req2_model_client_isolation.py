"""Accepttests for Krav 2 (G2-referencelaget):

"Modellen må ikke automatisk få adgang til alle data blot fordi klienten har
adgang til dem."
"""
from __future__ import annotations

import json
from pathlib import Path

from tests.g2._contract import (
    TINY_PNG_BYTES,
    AccessContext,
    get_field,
    make_large_dataset,
    open_g2_contract,
)


def _client_ctx(
    *,
    user_id: str = "bjorn",
    workspace_id: str = "ws-alpha",
    grants: tuple[str, ...] = (),
) -> AccessContext:
    return AccessContext(
        user_id=user_id,
        workspace_id=workspace_id,
        audience="client",
        session_id="sess-ui",
        run_id="run-ui",
        grants=grants,
    )


def _model_ctx(
    *,
    user_id: str = "bjorn",
    workspace_id: str = "ws-alpha",
    grants: tuple[str, ...] = (),
) -> AccessContext:
    return AccessContext(
        user_id=user_id,
        workspace_id=workspace_id,
        audience="model",
        session_id="sess-ui",
        run_id="run-ui",
        grants=grants,
    )


def test_req2_klient_eksklusiv_reference_afvises_for_model_selv_om_klient_har_adgang(
    tmp_path: Path,
) -> None:
    """Krav 2: Data markeret som klient-eksklusive er tilgængelige for klienten men afvist for modellen.

    Falsificeres hvis en model-kontekst med samme bruger og workspace får adgang
    til en client_only-reference blot fordi klienten kan læse den.
    """
    store = open_g2_contract(
        tmp_path,
        req_id="KRAV-2.1",
        behavior="client_only-referencer må kunne læses af klienten men aldrig automatisk af modellen.",
        baseline_note=(
            "Nuværende stores skelner ikke mellem client-audience og model-audience."
        ),
    )
    ref = store.put(
        payload={"bank_rows": [{"id": 1, "note": "KLIENT_PRIVAT_POSTERING"}]},
        kind="dataset",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        client_only=True,
        provenance={"producer": "native_tool", "tool_name": "export_ledger", "run_id": "run-1"},
    )
    ref_id = str(get_field(ref, "id"))
    rev = int(get_field(ref, "revision"))

    client_res = store.resolve(ref_id, revision=rev, caller=_client_ctx())
    model_res = store.resolve(ref_id, revision=rev, caller=_model_ctx())

    assert get_field(client_res, "status") == "ok"
    assert "KLIENT_PRIVAT_POSTERING" in json.dumps(get_field(client_res, "payload"))
    assert get_field(model_res, "status") == "denied"
    assert get_field(model_res, "payload") is None


def test_req2_klient_ser_fuldt_datasaet_mens_model_kun_faar_afgraenset_projektion(
    tmp_path: Path,
) -> None:
    """Krav 2: Ét kanonisk resultat kan eksponere fuldt datasæt til klienten og kun kompakt projektion til modellen.

    Falsificeres hvis model-opløsningen returnerer de rå klientrækker eller
    klient-eksklusive kolonner i stedet for den afgrænsede model-projektion.
    """
    store = open_g2_contract(
        tmp_path,
        req_id="KRAV-2.2",
        behavior="Klient får fuldt datasæt (500 rækker); model får kun den kompakte model-projektion.",
        baseline_note=(
            "core/tools/tool_result_format.py og tool_result_store.py deler én "
            "udifferentieret payload uden særskilt model- vs. klient-projektion."
        ),
    )
    dataset = make_large_dataset(rows=500)
    compact = {"schema": "sales-ledger/v1", "row_count": 500, "regions": 5, "sum_dkk": 205937.5}

    ref = store.put(
        payload=dataset,
        kind="dataset",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        model_projection=compact,
        provenance={"producer": "ptc", "program_id": "prog-sales", "run_id": "run-2"},
    )
    ref_id = str(get_field(ref, "id"))
    rev = int(get_field(ref, "revision"))

    client_res = store.resolve(ref_id, revision=rev, caller=_client_ctx())
    model_res = store.resolve(ref_id, revision=rev, caller=_model_ctx())

    assert get_field(client_res, "status") == "ok"
    assert len(get_field(client_res, "payload")["rows"]) == 500

    assert get_field(model_res, "status") == "ok"
    model_serialized = json.dumps(get_field(model_res, "payload"), ensure_ascii=False)
    assert get_field(model_res, "payload") == compact
    assert "KLIENT_INTERN_NOTE_" not in model_serialized
    assert len(model_serialized) < 1024


def test_req2_klient_hydrering_udvider_ikke_modellens_adgang_paa_efterfoelgende_laesning(
    tmp_path: Path,
) -> None:
    """Krav 2: At klienten hydrerer fulde data må aldrig give modellen efterfølgende adgang til dem.

    Falsificeres hvis en klient-hydrering (f.eks. til tabel/HTML) gør hele
    nyttelasten læsbar for modellen bagefter.
    """
    store = open_g2_contract(
        tmp_path,
        req_id="KRAV-2.3",
        behavior="Klient-hydrering af en reference udvider ikke modellens adgang bagefter.",
        baseline_note="Ingen adskillelse mellem klient-hydrering og model-adgang ved baseline.",
    )
    dataset = make_large_dataset(rows=200)
    ref = store.put(
        payload=dataset,
        kind="dataset",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        client_only=True,
        provenance={"producer": "native_tool", "tool_name": "query_rows", "run_id": "run-3"},
    )
    ref_id = str(get_field(ref, "id"))
    rev = int(get_field(ref, "revision"))

    # Klienten hydrerer hele datasættet til lokal visning/HTML.
    hydrated = store.hydrate_for_html(ref_id, revision=rev, caller=_client_ctx())
    assert hydrated is not None
    client_full = store.resolve(ref_id, revision=rev, caller=_client_ctx())
    assert get_field(client_full, "status") == "ok"

    # Modellen må stadig ikke kunne hente klientens data efter hydreringen.
    model_after = store.resolve(ref_id, revision=rev, caller=_model_ctx())
    assert get_field(model_after, "status") == "denied"
    assert get_field(model_after, "payload") is None


def test_req2_kognitiv_bruger_selektion_giver_kun_valgte_raekker_til_modellen(
    tmp_path: Path,
) -> None:
    """Krav 2: Eksplicit bruger-selektion giver modellen præcis det valgte udsnit og intet mere.

    Falsificeres hvis en selektions-grant åbner for ikke-valgte rækker eller
    hele datasættet.
    """
    store = open_g2_contract(
        tmp_path,
        req_id="KRAV-2.4",
        behavior="Selektiv bruger-delegation eksponerer kun de valgte rækker til modellen.",
        baseline_note="Nuværende stores har ingen selektions-begrænset model-delegation.",
    )
    dataset = make_large_dataset(rows=100)
    ref = store.put(
        payload=dataset,
        kind="dataset",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        client_only=True,
        provenance={"producer": "native_tool", "tool_name": "ledger", "run_id": "run-4"},
    )
    ref_id = str(get_field(ref, "id"))
    rev = int(get_field(ref, "revision"))

    selection_grant = store.grant(
        ref_id,
        grantor=_client_ctx(),
        audience="model",
        read_only=True,
        selection={"row_ids": [7, 42]},
    )
    model_with_sel = _model_ctx(grants=(selection_grant,))

    # 1. Tilladt selektion: kun rækkerne 7 og 42 udleveres.
    ok_res = store.resolve(
        ref_id, revision=rev, caller=model_with_sel, selection={"row_ids": [7, 42]}
    )
    assert get_field(ok_res, "status") == "ok"
    serialized = json.dumps(get_field(ok_res, "payload"), ensure_ascii=False)
    assert "KLIENT_INTERN_NOTE_0007" in serialized
    assert "KLIENT_INTERN_NOTE_0042" in serialized
    assert "KLIENT_INTERN_NOTE_0099" not in serialized

    # 2. Forsøg på ikke-valgt række afvises.
    out_of_scope = store.resolve(
        ref_id, revision=rev, caller=model_with_sel, selection={"row_ids": [99]}
    )
    assert get_field(out_of_scope, "status") == "denied"
    assert get_field(out_of_scope, "payload") is None


def test_req2_model_projektion_laekker_aldrig_interne_stier_eller_signed_urls(
    tmp_path: Path,
) -> None:
    """Krav 2: Host-stier, interne URL'er og klient-leveringstokens må ikke lække til modellen.

    Falsificeres hvis model-token eller model-opløsning indeholder intern disksti
    eller klientens download-URL.
    """
    store = open_g2_contract(
        tmp_path,
        req_id="KRAV-2.5",
        behavior="Interne host-stier og klient-URL'er lækker aldrig ind i model-projektionen.",
        baseline_note=(
            "core/services/spild.py lægger en rå lokal filsti direkte ind i "
            "den tekst modellen får."
        ),
    )
    internal_path = str(tmp_path / "private_host_storage" / "raw_payload.bin")
    client_signed_url = "https://jarvis.local/api/files/download?ticket=klient-kun-billet-77"
    ref = store.put(
        payload={"summary": "ok", "rows": [1, 2, 3]},
        kind="tool_result",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        model_projection={"summary": "ok", "count": 3},
        metadata={
            "internal_path": internal_path,
            "signed_url": client_signed_url,
        },
        provenance={"producer": "native_tool", "tool_name": "export", "run_id": "run-5"},
    )
    token = store.render_model_token(ref)
    model_res = store.resolve(
        str(get_field(ref, "id")),
        revision=int(get_field(ref, "revision")),
        caller=_model_ctx(),
    )
    combined = token + "\n" + json.dumps(get_field(model_res, "payload"), ensure_ascii=False)

    assert internal_path not in combined
    assert str(tmp_path) not in combined
    assert client_signed_url not in combined
    assert "klient-kun-billet-77" not in combined


def test_req2_model_kan_ikke_forfalske_grant_eller_eskalere_til_client_data(
    tmp_path: Path,
) -> None:
    """Krav 2: En model-kontekst kan ikke selv opfinde en grant-streng for at få klientdata.

    Falsificeres hvis en vilkårlig eller forfalsket grant-streng i AccessContext
    giver modellen adgang til en client_only-reference.
    """
    store = open_g2_contract(
        tmp_path,
        req_id="KRAV-2.6",
        behavior="Forfalskede/ukendte grants i caller-kontekst afvises altid fail-closed.",
        baseline_note="Nuværende stores har ingen server-verificeret grant-mekanisme.",
    )
    ref = store.put(
        payload={"private": "kun-for-klient-visning"},
        kind="dataset",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        client_only=True,
        provenance={"producer": "native_tool", "run_id": "run-6"},
    )
    ref_id = str(get_field(ref, "id"))
    rev = int(get_field(ref, "revision"))

    forged = _model_ctx(
        grants=(
            f"model_full:{ref_id}",
            f"client:{ref_id}",
            "*",
            "admin-override",
        )
    )
    res = store.resolve(ref_id, revision=rev, caller=forged)
    assert get_field(res, "status") == "denied"
    assert get_field(res, "payload") is None


def test_req2_medie_synligt_for_klient_injiceres_ikke_automatisk_som_raa_bytes_til_model(
    tmp_path: Path,
) -> None:
    """Krav 2: Et billede klienten kan vise, overføres ikke automatisk som rå bytes til modellen.

    Falsificeres hvis model-opløsning af en medie-reference med metadata-projektion
    udleverer rå PNG-bytes eller fuldt base64-indhold uden eksplicit vision/model-grant.
    """
    store = open_g2_contract(
        tmp_path,
        req_id="KRAV-2.7",
        behavior="Klienten får rå billedbytes; modellen får kun metadata-projektion som standard.",
        baseline_note=(
            "Nuværende medielag mangler fælles G2-referencekontrakt med adskilt "
            "klient- vs. model-projektion."
        ),
    )
    ref = store.put(
        payload=TINY_PNG_BYTES,
        kind="image",
        media_type="image/png",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        model_projection={"kind": "image", "media_type": "image/png", "width": 1, "height": 1},
        metadata={"width": 1, "height": 1},
        provenance={"producer": "media", "tool_name": "generate_image", "run_id": "run-img"},
    )
    ref_id = str(get_field(ref, "id"))
    rev = int(get_field(ref, "revision"))

    client_res = store.resolve(ref_id, revision=rev, caller=_client_ctx())
    model_res = store.resolve(ref_id, revision=rev, caller=_model_ctx())

    assert get_field(client_res, "status") == "ok"
    assert get_field(client_res, "payload") == TINY_PNG_BYTES

    assert get_field(model_res, "status") == "ok"
    model_payload = get_field(model_res, "payload")
    assert not isinstance(model_payload, (bytes, bytearray))
    assert "iVBORw0KGgo" not in json.dumps(model_payload, ensure_ascii=False)
    assert get_field(model_payload, "media_type") == "image/png"
