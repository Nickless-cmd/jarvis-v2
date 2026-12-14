"""Budget-controlled heartbeat prompt sections.

Extracted from prompt_contract.py before changing its logic, per the Boy Scout
rule. Callbacks preserve prompt_contract's historical monkeypatch seams.
"""
from __future__ import annotations

from collections.abc import Callable


def append_heartbeat_budget_sections(
    *,
    context: dict[str, object],
    parts: list[str],
    derived_inputs: list[str],
    capability_truth_builder: Callable[[dict[str, object]], str | None],
    continuity_builder: Callable[[dict[str, object]], str | None],
    liveness_builder: Callable[[dict[str, object]], str | None],
    private_brain_builder: Callable[[dict[str, object]], str | None],
    self_knowledge_builder: Callable[[], str | None],
    cognitive_frame_builder: Callable[[], str | None],
    run_budget_selection: Callable[..., tuple[dict[str, str | None], object]],
) -> object:
    from core.services.prompt_heartbeat_self_knowledge import (
        partition_heartbeat_self_knowledge_section,
    )

    critical, ordinary = partition_heartbeat_self_knowledge_section(
        self_knowledge_builder()
    )
    raw_sections = {
        "critical_self_knowledge": critical,
        "capability_truth": capability_truth_builder(context),
        "continuity": continuity_builder(context),
        "liveness": liveness_builder(context),
        "private_brain": private_brain_builder(context),
        "self_knowledge": ordinary,
        "cognitive_frame": cognitive_frame_builder(),
        "self_report": None,
        "support_signals": None,
        "inner_visible_bridge": None,
    }
    selected, trace = run_budget_selection(profile="heartbeat", sections=raw_sections)
    labels = {
        "critical_self_knowledge": "critical runtime self-knowledge",
        "capability_truth": "compact capability truth",
        "continuity": "optional compact continuity summary",
        "liveness": "bounded heartbeat liveness support",
        "private_brain": "bounded private brain continuity context",
        "self_knowledge": "bounded runtime self-knowledge map",
        "cognitive_frame": "bounded cognitive frame (mode, salience, affordances)",
    }
    for name in (
        "critical_self_knowledge",
        "capability_truth",
        "cognitive_frame",
        "private_brain",
        "self_knowledge",
        "continuity",
        "liveness",
    ):
        content = selected.get(name)
        if content:
            parts.append(content)
            derived_inputs.append(labels[name])
    return trace
