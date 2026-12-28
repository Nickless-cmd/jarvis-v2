"""PT-003: ``run_code``-overfladen — kun inspicerede vaerdier naar modellen."""
from __future__ import annotations

import copy

import pytest

from core.services import ptc_runtime
from core.services.ptc_run_code import MAX_INSPECT_CHARS, run_code
from core.services.ptc_runtime import Limits
from core.services.reference_contract import AccessContext, create_reference_contract


def test_missing_binding_guidance_and_real_batch_counts(monkeypatch):
    from core.services import ptc_dispatch, ptc_bridge

    calls = []

    def dispatch(call):
        calls.append(call.tool)
        return ptc_bridge.DispatchResult(True, "ok")

    monkeypatch.setattr(ptc_dispatch, "bindings_for", lambda ctx: ("read_file",))
    monkeypatch.setattr(ptc_dispatch, "build_dispatch", lambda *a, **kw: dispatch)
    for unknown in ("gmail_search", "get_news", "geocode"):
        result = run_code({"code": f"await tools.{unknown}({{}})", "description": "test"},
                          dispatch_ctx=object())
        assert result["status"] == "error" and result["subcalls"] == 0
        assert "read_file" in result["hint"] and unknown not in result["hint"]
        assert "directly" in result["hint"]
    assert not calls
    result = run_code({"code": "inspect(await Promise.all([tools.read_file({}),tools.read_file({})]))",
                       "description": "test"}, dispatch_ctx=object())
    assert result["status"] == "ok" and result["subcalls"] == 2
    assert 1 <= result["peak_concurrency"] <= 2
    assert result["inspected"] == [["ok", "ok"]]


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


def test_handler_skraeller_runtime_stempler_af_foer_validering(monkeypatch):
    """Runtime stempler `_runtime_`-nøgler i argumenterne — de må ikke nå valideringen.

    Målt 8/12-2026: `_validate` kræver PRÆCIS `{code, description}`, og
    handleren gav de stemplede argumenter videre ufiltreret. Resultatet var at
    hvert eneste PTC-kald i drift blev afvist med «præcis felterne 'code' og
    'description' kræves» — en afvisning der så ud som en kontraktfejl fra
    modellen, men var vores egen.
    """
    from core.services import ptc_run_code as prc
    from core.services import run_autonomy_context as rac

    setet: list[dict] = []

    monkeypatch.setattr(rac, "current_run_id", lambda: "run-test-1")
    monkeypatch.setattr(rac, "current_round_key", lambda: "round-test-1")
    monkeypatch.setattr(prc, "principal_from_runtime", lambda *a, **kw: _principal())
    monkeypatch.setattr(prc, "create_reference_contract", lambda *a, **kw: object())
    monkeypatch.setattr(prc, "run_code", lambda args, **kw: setet.append(dict(args)) or {"status": "ok"})

    prc._exec_run_code({
        "_runtime_user_id": "bjorn",
        "_runtime_trust_all": True,
        "_runtime_tool_use_id": "call-ABC",
        "code": "inspect(1);",
        "description": "d",
    })

    assert setet, "handleren kaldte ikke run_code"
    assert set(setet[0]) == {"code", "description"}, setet[0]
    assert setet[0]["code"] == "inspect(1);"


def _principal():
    from core.services.reference_contract import AccessContext
    return AccessContext(user_id="bjorn", workspace_id="bjorn", audience="model")


def test_shell_guidance_is_explicit_before_and_after_unknown_binding(monkeypatch):
    from core.services import ptc_dispatch
    from core.services.ptc_run_code import RUN_CODE_DEFINITION

    description = RUN_CODE_DEFINITION["function"]["description"]
    assert "tools.bash(" not in description
    assert "bash_read" in description and "SSH" in description and "native" in description
    monkeypatch.setattr(ptc_dispatch, "bindings_for", lambda ctx: ("read_file",))
    monkeypatch.setattr(ptc_dispatch, "build_dispatch", lambda *a, **kw: pytest.fail)
    result = run_code({"code": "await tools.bash({})", "description": "test"}, dispatch_ctx=object())
    assert result["status"] == "error" and result["subcalls"] == 0
    assert "native" in result["hint"] and "SSH" in result["hint"]
    assert "bash_read" not in result["hint"]
