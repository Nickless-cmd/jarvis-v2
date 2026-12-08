"""PT-003: ``run_code``-overfladen — kun inspicerede vaerdier naar modellen."""
from __future__ import annotations

import copy

import pytest

from core.services import ptc_runtime
from core.services.ptc_run_code import MAX_INSPECT_CHARS, run_code
from core.services.ptc_runtime import Limits
from core.services.reference_contract import (
    AccessContext,
    create_reference_contract,
    entrypoint_audience,
    principal_from_runtime,
)
from core.eventbus.context import with_actor_context

def test_invalid_arguments_never_execute_and_input_is_not_mutated(monkeypatch):
    monkeypatch.setattr(ptc_runtime, "execute", lambda *a, **k: pytest.fail("kørte"))
    for arguments in (None, {}, {"code": "1"}, {"code": " ", "description": "d"},
                      {"code": 1, "description": "d"},
                      {"code": "1", "description": "d", "timeout": 999}):
        before = copy.deepcopy(arguments)
        assert run_code(arguments)["status"] == "denied"
        assert arguments == before


def test_only_inspected_values_reach_the_model():
    arguments = {"code": "console.log('NOISE'); inspect({a: 1}); inspect('two')", "description": "d"}
    before = copy.deepcopy(arguments)
    view = run_code(arguments)
    assert arguments == before
    assert view["status"] == "ok" and view["inspected"] == [{"a": 1}, "two"]
    assert "NOISE" not in str(view) and view["stdout_bytes"] == 6
    assert view["full_result"] == "ikke tilgængeligt"


def test_large_inspect_is_bounded_and_full_result_is_retrievable(tmp_path):
    """Den integrerede vej maales med AUTORITATIV identitet, ikke harness.

    Bjoern 9/12-2026: PTC-vejen skal bevises gennem den rigtige
    principal-graense. Actor-konteksten er den mekanisme transporten selv
    saetter, og entrypoint-audiencen er den der erklaerer hvilken flade der
    spoerger. Testen laaner dem — den slaar ikke fail-closed fra.
    """
    from core.eventbus.context import with_actor_context
    from core.services.reference_contract import entrypoint_audience, principal_from_runtime

    contract = create_reference_contract(tmp_path)
    with with_actor_context({"principal_id": "u1", "state": "authenticated"}), \
            entrypoint_audience("model"):
        caller = principal_from_runtime("model")
        view = run_code(
            {"code": "inspect('x'.repeat(50_000)); inspect(2)", "description": "d"},
            references=contract, caller=caller,
        )
        assert view["truncated"] is True and view["inspected_omitted"] == 2
        assert len(view["inspected"][0]["head"]) == MAX_INSPECT_CHARS
        ref_id = view["full_result"].split("ref:")[1].split("@")[0]
        # PTC-forespoergslen arbejder paa de AUTORISEREDE data.
        resolved = contract.resolve(ref_id, caller=caller, path="inspected[1]")
        assert (resolved.status, resolved.payload) == ("ok", 2)
        # Standardvisningen (uden path) er projektionen — kontekstbesparelse.
        default = contract.resolve(ref_id, caller=caller)
        assert default.status == "ok" and "keys" in default.payload


def test_inspect_overflow_is_marked_and_not_stored(tmp_path):
    view = run_code(
        {"code": "inspect(1); inspect('x'.repeat(5000))", "description": "d"},
        references=create_reference_contract(tmp_path),
        caller=AccessContext(user_id="u", workspace_id="w"),
        limits=Limits(max_inspect_bytes=1000),
    )
    assert view["inspected"] == [1] and view["truncated"] is True
    assert view["full_result"] == "ikke tilgængeligt"


def test_stdout_bytes_counts_before_truncation():
    view = run_code({"code": "process.stdout.write('x'.repeat(5000))", "description": "d"},
                    limits=Limits(max_stdout_bytes=100))
    assert view["stdout_bytes"] == 5000 and view["truncated"] is True


def test_failure_returns_bounded_error():
    view = run_code({"code": "throw new Error('y'.repeat(10_000))", "description": "d"})
    assert view["status"] == "error" and len(view["error"]) <= 2000 and view["truncated"]
