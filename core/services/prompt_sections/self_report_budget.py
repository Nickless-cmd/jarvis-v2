"""Visible section selection with a bounded, typed self-report supplement."""
from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass(frozen=True, slots=True)
class VisibleReport:
    text: str
    facts: str
    catalogue_pending: bool


def _tag(value, limit=48):
    # Runtime identifiers only. No raw titles, command output or user wording.
    value = str(value or "").strip()
    if not value or len(value) > limit or not re.fullmatch(r"[\w./:@+-]+", value):
        return "unknown"
    return value


def current_facts(*, readiness, count, status, regulation, private):
    """Render bounded identifiers and counts from this report's existing inputs."""
    from core.services.prompt_sections.runtime_self_report import _merge_runtime_self_report_state

    state = _merge_runtime_self_report_state(
        regulation_state=_tag(regulation.get("current_state") or "none", 36),
        regulation_pressure=_tag(regulation.get("current_pressure") or "low", 18),
        private_tone=_tag(private.get("current_tone") or "none", 36),
        private_pressure=_tag(private.get("current_pressure") or "low", 18),
    )
    verified = "true" if readiness.get("live_verified") is True else "false"
    number = str(count) if 0 <= count < 10**9 else "unknown"
    return (
        f"- current_runtime_state={state}\n"
        f"- backend_provider={_tag(readiness.get('provider'), 32)}"
        f" | backend_model={_tag(readiness.get('model'), 64)}"
        f" | backend_status={_tag(readiness.get('provider_status'), 32)}"
        f" | live_verified={verified}\n"
        f"- open_loop_count={number} | open_loop_state={_tag(status, 24)}"
    )


def select_visible(*, select, profile, self_report, mode_orientation, chat_tone,
                   capability_truth, output_discipline, cognitive_frame, cognitive_state,
                   self_state, inner_visible_bridge, support_signals, continuity):
    """Allocate exactly the old budget first. No displacement of voice or other sections."""
    report = self_report if isinstance(self_report, VisibleReport) else None
    sections = {
        "mode_orientation": mode_orientation,
        "chat_tone": chat_tone,
        "capability_truth": capability_truth,
        "output_discipline": output_discipline,
        "cognitive_frame": cognitive_frame,
        "cognitive_state": cognitive_state,
        "self_state": self_state,
        "self_report": report.text if report else self_report,
        "inner_visible_bridge": inner_visible_bridge,
        "support_signals": support_signals,
        "continuity": continuity,
        "private_brain": None,
        "self_knowledge": None,
        "liveness": None,
    }
    selected, trace = select(profile=profile, sections=sections)
    block = selected.get("self_report")
    if not report or not block or profile not in ("visible_full", "visible_compact"):
        return selected, trace
    if block == report.text:
        # A failed budgeter passes the entire section through. Restore the
        # complete legacy catalogue before its closing line in this rare case.
        # The untrimmed report already contains all three current facts.
        if not report.catalogue_pending:
            return selected, trace
        from core.services.prompt_sections.runtime_self_report import _visible_self_knowledge_lines
        head, end = block.rsplit("\n", 1)
        full = "\n".join([head, *_visible_self_knowledge_lines(), end])
        return select(profile=profile, sections={**sections, "self_report": full})
    # Keep one contiguous block before the lean boundary. Add no more than
    # 480 characters, including newlines, regardless of the runtime inputs.
    extra = "\n" + report.facts
    if len(extra) > 480:
        return selected, trace
    result = block + extra
    for row in trace.sections:
        if row.name == "self_report":
            row.budgeted_chars = row.chars_used
            row.chars_used = len(result)
            trace.total_chars_used += row.chars_used - row.budgeted_chars
            trace.overshoot_chars = max(0, trace.total_chars_used - trace.total_char_target)
            trace.budget_overshoot = trace.overshoot_chars > 0
            break
    from core.services.prompt_section_accounting import note
    note("self_report", "visible-report", "included", result, reason="bounded current facts")
    return {**selected, "self_report": result}, trace
