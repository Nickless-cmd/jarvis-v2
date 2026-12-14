"""Accepttests for Krav 4 (G2-referencelaget):

"Cache-effektivitet og reasoning-kontinuitet skal bevares. Ingen tvungen
omskrivning af historikken."

Indeholder både fem G2-kontrakttests (RØDE ved baseline) og to eksisterende
regression-guards (GRØNNE ved baseline) der værner mod at G2-implementationen
bryder eksisterende cache-beskyttelse i ``tool_result_store`` og
``tool_result_lifecycle``.
"""
from __future__ import annotations

import json
from pathlib import Path

from tests.g2._contract import (
    AccessContext,
    get_field,
    make_large_dataset,
    open_g2_contract,
)


def _canonical_bytes(messages: list[dict]) -> bytes:
    return json.dumps(messages, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
        "utf-8"
    )


def test_req4_reference_token_er_byte_stabil_paa_tvaers_af_ture_og_nye_revisioner(
    tmp_path: Path,
) -> None:
    """Krav 4: Historiske reference-beskeder er byte-for-byte stabile når nye ture/revisioner opstår.

    Falsificeres hvis oprettelse af revision 2 eller yderligere referencer ændrer
    én eneste byte i tidligere gengivne prompt-beskeder.
    """
    store = open_g2_contract(
        tmp_path,
        req_id="KRAV-4.1",
        behavior="Historiske reference-tokens og prompt-prefix forbliver byte-identiske ved nye revisioner.",
        baseline_note="Intet G2-referencelag findes endnu til at gengive versionsbundne historik-tokens.",
    )
    ref_v1 = store.put(
        payload={"cost_usd": 12.5},
        kind="dataset",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        logical_id="central/daily",
        model_projection={"cost_usd": 12.5},
        provenance={"producer": "native_tool", "run_id": "run-1"},
    )
    token_v1_before = store.render_model_token(ref_v1)
    turns_1 = [
        {"role": "user", "content": "Hvad kostede i dag?"},
        {"role": "assistant", "content": "", "reasoning_content": "Jeg slår dagsforbruget op."},
        {"role": "tool", "tool_call_id": "call-1", "content": token_v1_before, "ref": ref_v1},
    ]
    rendered_1 = store.render_history_messages(turns_1, compact_epoch=0)

    # Opret ny revision (rev 2) + 5 nye referencer i efterfølgende tur.
    ref_v2 = store.put(
        payload={"cost_usd": 19.8},
        kind="dataset",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        logical_id="central/daily",
        model_projection={"cost_usd": 19.8},
        provenance={"producer": "native_tool", "run_id": "run-2"},
    )
    for i in range(5):
        store.put(
            payload={"extra": i},
            kind="tool_result",
            media_type="application/json",
            owner_user_id="bjorn",
            workspace_id="ws-alpha",
            provenance={"producer": "native_tool", "run_id": f"run-extra-{i}"},
        )

    assert store.render_model_token(ref_v1) == token_v1_before
    turns_2 = turns_1 + [
        {"role": "user", "content": "Hvad er opdateringen?"},
        {
            "role": "tool",
            "tool_call_id": "call-2",
            "content": store.render_model_token(ref_v2),
            "ref": ref_v2,
        },
    ]
    rendered_2 = store.render_history_messages(turns_2, compact_epoch=0)

    assert _canonical_bytes(rendered_2[: len(rendered_1)]) == _canonical_bytes(rendered_1)


def test_req4_klient_hydrering_og_eksplisit_opslag_omskriver_ikke_historisk_prefix(
    tmp_path: Path,
) -> None:
    """Krav 4: Klient-hydrering eller senere model-opslag muterer aldrig tidligere historik-ture.

    Falsificeres hvis klientens hydrering eller modellens efterfølgende opslag
    omskriver tur 1's bytes i stedet for at lade opslaget lande append-only i tur 2.
    """
    store = open_g2_contract(
        tmp_path,
        req_id="KRAV-4.2",
        behavior="Klient-hydrering og efterfølgende opslag er append-only uden omskrivning af prefix.",
        baseline_note="Intet G2-referencelag findes endnu.",
    )
    dataset = make_large_dataset(rows=120)
    ref = store.put(
        payload=dataset,
        kind="dataset",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        model_projection={"row_count": 120},
        provenance={"producer": "ptc", "run_id": "run-1"},
    )
    ref_id = str(get_field(ref, "id"))
    rev = int(get_field(ref, "revision"))

    turns_before = [
        {"role": "user", "content": "Vis salgsoversigt."},
        {"role": "tool", "tool_call_id": "call-1", "content": store.render_model_token(ref), "ref": ref},
    ]
    prefix_before = store.render_history_messages(turns_before, compact_epoch=0)

    # Klienten hydrerer hele tabellen og modellen laver et opfølgende opslag.
    client_ctx = AccessContext(user_id="bjorn", workspace_id="ws-alpha", audience="client")
    model_ctx = AccessContext(user_id="bjorn", workspace_id="ws-alpha", audience="model")
    store.hydrate_for_html(ref_id, revision=rev, caller=client_ctx)
    followup = store.resolve(ref_id, revision=rev, caller=model_ctx)
    assert get_field(followup, "status") == "ok"

    turns_after = turns_before + [
        {"role": "assistant", "content": "Her er oversigten."},
        {"role": "user", "content": "Hvor mange rækker var der?"},
        {
            "role": "tool",
            "tool_call_id": "call-2",
            "content": json.dumps(get_field(followup, "payload"), ensure_ascii=False),
        },
    ]
    rendered_after = store.render_history_messages(turns_after, compact_epoch=0)

    assert _canonical_bytes(rendered_after[: len(prefix_before)]) == _canonical_bytes(prefix_before)


def test_req4_tilbagekaldelse_eller_udloeb_paa_disk_muterer_ikke_cachet_historik_prefix(
    tmp_path: Path,
) -> None:
    """Krav 4: Revocation eller retention på disken må ikke tavst omskrive det cachede historik-prefix.

    Falsificeres hvis tilbagekaldelse ændrer tidligere gengivne prompt-bytes ved
    uændret compaction-epoke, eller hvis et nyt eksplicit resolve ikke afvises.
    """
    store = open_g2_contract(
        tmp_path,
        req_id="KRAV-4.3",
        behavior=(
            "Revocation håndhæves ved eksplicit opløsning uden at mutere det "
            "eksisterende cachede prompt-prefix."
        ),
        baseline_note="Intet G2-referencelag findes endnu.",
    )
    owner = AccessContext(user_id="bjorn", workspace_id="ws-alpha", audience="client")
    ref = store.put(
        payload={"note": "midlertidigt-artefakt"},
        kind="tool_result",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        model_projection={"note": "midlertidigt-artefakt"},
        provenance={"producer": "native_tool", "run_id": "run-rev-cache"},
    )
    turns = [
        {"role": "user", "content": "Hent noten."},
        {"role": "tool", "tool_call_id": "call-1", "content": store.render_model_token(ref), "ref": ref},
    ]
    before_revoke = store.render_history_messages(turns, compact_epoch=0)

    store.revoke(str(get_field(ref, "id")), caller=owner, reason="ryd op")

    # 1. Cachet prompt-prefix må IKKE ændre byte-form midt i en epoke.
    after_revoke = store.render_history_messages(turns, compact_epoch=0)
    assert _canonical_bytes(after_revoke) == _canonical_bytes(before_revoke)

    # 2. Eksplicit opløsning bagefter skal naturligvis afvise med 'revoked'.
    res = store.resolve(str(get_field(ref, "id")), revision=1, caller=owner)
    assert get_field(res, "status") == "revoked"
    assert get_field(res, "payload") is None


def test_req4_reasoning_content_bevares_uaendret_sammen_med_referencer_over_flere_runder(
    tmp_path: Path,
) -> None:
    """Krav 4: Provider-native reasoning_content bevares ordret og parret gennem reference-runder.

    Falsificeres hvis referencelaget fjerner, erstatter med placeholder eller
    omskriver reasoning_content på tidligere assistant-ture.
    """
    store = open_g2_contract(
        tmp_path,
        req_id="KRAV-4.4",
        behavior="reasoning_content bevares ordret og parret på hver assistant-tur sammen med referencer.",
        baseline_note="Intet G2-referencelag findes endnu til historik-gengivelse.",
    )
    ref_1 = store.put(
        payload={"step": 1},
        kind="tool_result",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        model_projection={"step": 1},
        provenance={"producer": "native_tool", "run_id": "run-r1"},
    )
    ref_2 = store.put(
        payload={"step": 2},
        kind="tool_result",
        media_type="application/json",
        owner_user_id="bjorn",
        workspace_id="ws-alpha",
        model_projection={"step": 2},
        provenance={"producer": "native_tool", "run_id": "run-r2"},
    )
    reasoning_1 = "Første tankerække: verificer trin 1 før trin 2."
    reasoning_2 = "Anden tankerække: trin 1 bestod, fortsæt til trin 2."

    turns = [
        {"role": "user", "content": "Kør begge trin."},
        {"role": "assistant", "content": "", "reasoning_content": reasoning_1},
        {"role": "tool", "tool_call_id": "c1", "content": store.render_model_token(ref_1), "ref": ref_1},
        {"role": "assistant", "content": "", "reasoning_content": reasoning_2},
        {"role": "tool", "tool_call_id": "c2", "content": store.render_model_token(ref_2), "ref": ref_2},
    ]
    rendered = store.render_history_messages(turns, compact_epoch=0)
    assistant_msgs = [m for m in rendered if m.get("role") == "assistant"]

    assert len(assistant_msgs) == 2
    assert assistant_msgs[0].get("reasoning_content") == reasoning_1
    assert assistant_msgs[1].get("reasoning_content") == reasoning_2


def test_req4_ingen_tvungen_omskrivning_af_historik_mellem_compaction_epoker(
    tmp_path: Path,
) -> None:
    """Krav 4: Gentagne ture i samme compaction-epoke er strengt append-only uden recency-omskrivning.

    Falsificeres hvis tilføjelse af tur k ændrer byte-repræsentationen af nogen
    besked fra tur 0..k-1 mens compact_epoch er uændret.
    """
    store = open_g2_contract(
        tmp_path,
        req_id="KRAV-4.5",
        behavior="Flertrins-historik er strengt append-only inden for samme compaction-epoke.",
        baseline_note="Intet G2-referencelag findes endnu.",
    )
    turns: list[dict] = []
    prev_rendered: list[dict] = []

    for i in range(6):
        ref = store.put(
            payload={"turn": i, "values": [i, i + 1]},
            kind="tool_result",
            media_type="application/json",
            owner_user_id="bjorn",
            workspace_id="ws-alpha",
            model_projection={"turn": i},
            provenance={"producer": "native_tool", "run_id": f"run-append-{i}"},
        )
        turns.extend(
            [
                {"role": "user", "content": f"Spørgsmål {i}"},
                {"role": "assistant", "content": "", "reasoning_content": f"Tanker for tur {i}"},
                {
                    "role": "tool",
                    "tool_call_id": f"call-{i}",
                    "content": store.render_model_token(ref),
                    "ref": ref,
                },
            ]
        )
        rendered = store.render_history_messages(turns, compact_epoch=0)
        if prev_rendered:
            assert _canonical_bytes(rendered[: len(prev_rendered)]) == _canonical_bytes(
                prev_rendered
            ), f"Historik-prefix blev omskrevet ved tur {i} uden compaction-epoke!"
        prev_rendered = rendered


def test_req4_regression_eksisterende_cold_stub_roerer_aldrig_disk_og_er_byte_stabil(
    monkeypatch,
) -> None:
    """Krav 4 (eksisterende regression-guard): Kold stub-rendering må aldrig røre disken.

    Falsificeres hvis ``render_tool_result_for_prompt(..., stub=True)`` kalder
    ``get_tool_result`` eller ændrer output når disken er utilgængelig.
    """
    from core.services import tool_result_store as trs

    ref_text = trs.build_tool_result_reference(
        "tool-result-abc123",
        tool_name="read_file",
        summary="Indhold af konfigurationen med 42 linjer",
    )

    def _forbudt_disk_opslag(*args, **kwargs):
        raise AssertionError("Kold stub må ikke læse fra disken — det bryder cache-stabiliteten!")

    monkeypatch.setattr(trs, "get_tool_result", _forbudt_disk_opslag)

    first = trs.render_tool_result_for_prompt(ref_text, expand=False, stub=True)
    second = trs.render_tool_result_for_prompt(ref_text, expand=False, stub=True)

    assert first == second
    assert "tool-result-abc123" in first


def test_req4_regression_eksisterende_cold_floor_beskytter_cache_mellem_compactions() -> None:
    """Krav 4 (eksisterende regression-guard): cold_floor må ikke omskrive prefix mellem compactions.

    Falsificeres hvis ``tool_result_lifecycle.should_advance`` avancerer gulvet
    midt mellem compactions når varme tokens er under det hårde sikkerhedsloft.
    """
    from core.context.tool_result_lifecycle import should_advance

    # Samme epoke og under hårdt loft: må IKKE rykke gulvet (beskytter KV-cache).
    may_advance, _reason = should_advance(
        warm_tool_tokens=5_000,
        current_epoch=12,
        recorded_epoch=12,
        hard_ceiling=120_000,
        only_on_compact=True,
    )
    assert may_advance is False

    # Ny compaction-epoke: nu er omskrivning tilladt.
    may_advance_compact, _reason_c = should_advance(
        warm_tool_tokens=5_000,
        current_epoch=13,
        recorded_epoch=12,
        hard_ceiling=120_000,
        only_on_compact=True,
    )
    assert may_advance_compact is True
