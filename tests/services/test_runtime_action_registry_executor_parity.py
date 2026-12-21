"""Keep the registered runtime actions and executor dispatch in sync."""

import ast
import inspect

import pytest

from core.services import runtime_action_executor as executor
from core.services import runtime_action_registry as registry


def _stub_handler(action_id: str):
    def execute(payload):
        return executor.RuntimeExecutionResult(
            status="executed",
            action_id=action_id,
            summary="parity-test-stub",
            details={},
            side_effects=[],
        )

    return execute


@pytest.mark.parametrize(
    "action_id",
    [spec.action_id for spec in registry.list_runtime_action_specs()],
)
def test_registered_action_reaches_matching_executor(monkeypatch, action_id):
    # Isolate all handlers, including newly added execute_* functions.
    for name, handler in vars(executor).copy().items():
        if (
            name.startswith("execute_")
            and name != "execute_runtime_action"
            and callable(handler)
        ):
            monkeypatch.setattr(
                executor, name, _stub_handler(name.removeprefix("execute_"))
            )

    # The emotional gate, registry policy gate, and event publication are outside the dispatch contract.
    monkeypatch.setattr(executor, "read_emotional_snapshot", lambda: None)
    monkeypatch.setattr(
        executor, "apply_emotional_controls", lambda **kwargs: ("execute", None)
    )
    monkeypatch.setattr(
        executor,
        "evaluate_runtime_action_policy_gate",
        lambda action_spec, **kwargs: executor.RegistryPolicyGateDecision(allowed=True),
    )
    monkeypatch.setattr(executor, "_publish_action_event", lambda result: None)

    result = executor.execute_runtime_action(action_id=action_id, payload={})

    assert result.error != "unknown-action", (
        f"Registered action {action_id!r} has no executor branch"
    )
    assert result.status == "executed", (
        f"Registered action {action_id!r} did not reach a handler: {result}"
    )
    assert result.summary == "parity-test-stub", (
        f"Action {action_id!r} did not reach a stubbed handler"
    )
    assert result.action_id == action_id, (
        f"Action {action_id!r} dispatched to {result.action_id!r}"
    )


def test_executor_dispatch_ids_match_registry():
    # Inspect literal action comparisons in the dispatcher to catch orphaned
    # branches and duplicate IDs even when no registry entry can call them.
    tree = ast.parse(inspect.getsource(executor.execute_runtime_action))
    dispatched_ids = []
    for node in ast.walk(tree):
        match node:
            case ast.If(test=ast.Compare(
                left=ast.Name(id="action"),
                ops=[ast.Eq()],
                comparators=[ast.Constant(value=str(action_id))],
            )):
                dispatched_ids.append(action_id)

    registered_ids = [spec.action_id for spec in registry.list_runtime_action_specs()]
    assert sorted(dispatched_ids) == sorted(registered_ids), (
        "Registry and executor dispatch IDs differ: "
        f"registry={sorted(registered_ids)}, executor={sorted(dispatched_ids)}"
    )
    assert len(registered_ids) == len(set(registered_ids)), "Duplicate registered runtime action IDs"
