"""PT-003: adskillelse mellem kontekstprojektion og autoriseret datavisning.

Krav (Bjoern 9/12-2026):
- En PTC-forespoergsel skal kunne arbejde paa de fulde AUTORISEREDE data,
  uden at disse noedvendigvis returneres til modellen.
- Autorisationsbestemte raekke- og feltbegraensninger skal haandhaeves FOER
  query, filtrering og aggregering.
- Kun eksplicit inspicerede vaerdier naar modelkonteksten; mellemresultater
  bliver i execution-runtime eller referencekontrakten.

Testene bruger den AUTORITATIVE principal-graense (actor-kontekst +
entrypoint-audience), ikke ``test_harness``.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from core.eventbus.context import with_actor_context
from core.services.ptc_run_code import run_code
from core.services.reference_contract import (
    AccessContext,
    create_reference_contract,
    entrypoint_audience,
    principal_from_runtime,
)


def _authoritative(user: str = "u1"):
    return (
        with_actor_context({"principal_id": user, "state": "authenticated"}),
        entrypoint_audience("model"),
    )


def _put_projected(contract, caller, *, payload, projection, client_only=False):
    return contract.put(
        payload=payload,
        kind="tool_result",
        media_type="application/json",
        owner_user_id=caller.user_id,
        workspace_id=caller.workspace_id,
        provenance={"tool": "test"},
        model_projection=projection,
        client_only=client_only,
        ttl_seconds=3600,
    )


def test_path_reaches_authorized_data_while_default_is_projection(tmp_path):
    """Samme reference: standard = projektion, path = de autoriserede data."""
    contract = create_reference_contract(tmp_path)
    actor, audience = _authoritative()
    with actor, audience:
        caller = principal_from_runtime("model")
        ref = _put_projected(
            contract,
            caller,
            payload={"rows": [{"id": 1, "secret": "A"}, {"id": 2, "secret": "B"}]},
            projection={"type": "object", "fields": 1, "keys": {"rows": "array"}},
        )
        default = contract.resolve(ref.id, caller=caller)
        assert default.status == "ok"
        assert default.payload == {"type": "object", "fields": 1, "keys": {"rows": "array"}}
        # PTC-forespoergslen peger paa de faktiske, autoriserede data.
        by_path = contract.resolve(ref.id, caller=caller, path="rows[1].id")
        assert (by_path.status, by_path.payload) == ("ok", 2)


def test_client_only_reference_is_denied_to_model_even_with_path(tmp_path):
    """Autorisationsgraensen ligger over query'en: client_only + intet grant."""
    contract = create_reference_contract(tmp_path)
    actor, audience = _authoritative()
    with actor, audience:
        caller = principal_from_runtime("model")
        ref = _put_projected(
            contract,
            caller,
            payload={"rows": [{"id": 1}]},
            projection={"type": "object", "fields": 1, "keys": {"rows": "array"}},
            client_only=True,
        )
        denied = contract.resolve(ref.id, caller=caller, path="rows[0].id")
        assert denied.status == "denied"
        # Og standardvisningen er heller ikke tilgaengelig for modellen.
        assert contract.resolve(ref.id, caller=caller).status == "denied"


def test_row_grant_is_applied_before_the_query(tmp_path):
    """En raekkebegraensning haandhaeves FOER path — peger udenfor = afvist."""
    contract = create_reference_contract(tmp_path)
    # Ejeren (klient-fladen) opretter referencen OG bevilger raekke 1.
    # En model-kontekst maa ikke udvide sin egen adgang, saa grantet kan
    # ikke komme fra den — praecis den graense der skal virke.
    with with_actor_context({"principal_id": "u1", "state": "authenticated"}), \
            entrypoint_audience("client"):
        owner = principal_from_runtime("client")
        ref = contract.put(
            payload={"rows": [{"row_id": 1, "id": 10}, {"row_id": 2, "id": 20}, {"row_id": 3, "id": 30}]},
            kind="tool_result",
            media_type="application/json",
            owner_user_id=owner.user_id,
            workspace_id=owner.workspace_id,
            provenance={"tool": "test"},
            model_projection={"type": "object", "fields": 1, "keys": {"rows": "array"}},
            ttl_seconds=3600,
        )
        grant_id = contract.grant(
            ref.id,
            grantor=owner,
            grantee_workspace_id=owner.workspace_id,
            selection={"row_ids": [1]},
        )
    # Modellen laeser gennem samme port.
    with with_actor_context({"principal_id": "u1", "state": "authenticated"}), \
            entrypoint_audience("model"):
        # Transporten baerer grantet paa principalen; testen goer det samme.
        model = replace(principal_from_runtime("model"), grants=(grant_id,))
        outside = contract.resolve(ref.id, caller=model, selection={"row_ids": [2]})
        assert outside.status == "denied"
        inside = contract.resolve(
            ref.id, caller=model, selection={"row_ids": [1]}, path="rows[0].id"
        )
        assert (inside.status, inside.payload) == ("ok", 10)


def test_intermediate_results_stay_in_runtime_and_only_inspected_reach_model():
    """Kun ``inspect()`` naar modellen; stdout og lokale variable goer ikke."""
    arguments = {
        "code": (
            "const hidden = 'INTERMEDIATE-SECRET';"
            "console.log('STDOUT-NOISE');"
            "inspect({visible: 1});"
            "inspect([2, 3]);"
        ),
        "description": "d",
    }
    view = run_code(arguments)
    assert view["status"] == "ok"
    assert view["inspected"] == [{"visible": 1}, [2, 3]]
    blob = str(view)
    assert "INTERMEDIATE-SECRET" not in blob
    assert "STDOUT-NOISE" not in blob
    # Stdout'en blev fanget i runtime (antal bytes), ikke leveret som indhold.
    assert view["stdout_bytes"] == len("STDOUT-NOISE\n")
