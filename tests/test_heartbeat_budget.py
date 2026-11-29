"""Critical runtime truths get their own heartbeat budget lane.

Before this lane existed the critical prefix was merged into self_knowledge and
truncated by that section's 350-character cap, so a critical entry could never
reach the model no matter how important it was.
"""
from __future__ import annotations

from core.services import prompt_heartbeat_self_knowledge as knowledge
from core.services.prompt_sections.heartbeat_budget import (
    append_heartbeat_budget_sections,
)


def _no_section(*_args: object, **_kwargs: object) -> None:
    return None


def test_critical_prefix_is_selected_in_its_own_lane() -> None:
    captured: dict[str, object] = {}

    def run_budget_selection(
        *, profile: str, sections: dict[str, object]
    ) -> tuple[dict[str, str | None], object]:
        captured.update(sections)
        captured["profile"] = profile
        return {"critical_self_knowledge": "CRIT", "self_knowledge": "ORD"}, object()

    critical_text = f"{knowledge._CRITICAL_HEADING}\npresset-lige-nu: hold igen"
    ordinary_text = f"{knowledge._FOREGROUND_HEADING}\nconfidence: 0.6"
    parts: list[str] = []
    derived: list[str] = []

    append_heartbeat_budget_sections(
        context={},
        parts=parts,
        derived_inputs=derived,
        capability_truth_builder=_no_section,
        continuity_builder=_no_section,
        liveness_builder=_no_section,
        private_brain_builder=_no_section,
        self_knowledge_builder=lambda: f"{critical_text}\n{ordinary_text}",
        cognitive_frame_builder=_no_section,
        run_budget_selection=run_budget_selection,
    )

    assert captured["profile"] == "heartbeat"
    assert "presset-lige-nu" in str(captured["critical_self_knowledge"])
    assert "presset-lige-nu" not in str(captured["self_knowledge"])
    assert "confidence" in str(captured["self_knowledge"])
    assert parts[0] == "CRIT"
    assert "critical runtime self-knowledge" in derived


def test_without_critical_prefix_the_lane_stays_empty() -> None:
    captured: dict[str, object] = {}

    def run_budget_selection(
        *, profile: str, sections: dict[str, object]
    ) -> tuple[dict[str, str | None], object]:
        captured.update(sections)
        return {}, object()

    append_heartbeat_budget_sections(
        context={},
        parts=[],
        derived_inputs=[],
        capability_truth_builder=_no_section,
        continuity_builder=_no_section,
        liveness_builder=_no_section,
        private_brain_builder=_no_section,
        self_knowledge_builder=lambda: "kun almindelig tekst",
        cognitive_frame_builder=_no_section,
        run_budget_selection=run_budget_selection,
    )

    assert captured["critical_self_knowledge"] is None
    assert captured["self_knowledge"] == "kun almindelig tekst"
