"""Restore the stable prefix after selection, before publishing the visible trace."""

from __future__ import annotations

from core.services.prompt_mode_layout import mode_layout_v2_enabled


def restore_prefix(profile, sections, selected, trace):
    """Keep the original V2/V3 prefix and account for its final character count."""
    orientation = sections.get("mode_orientation")
    if (
        profile not in ("visible_full", "visible_compact")
        or not orientation
        or not mode_layout_v2_enabled()
        or selected.get("mode_orientation") == orientation
    ):
        return selected
    # The warmer uses the untrimmed text. Preserve every byte, including whitespace.
    for row in trace.sections:
        if row.name != "mode_orientation":
            continue
        row.budgeted_chars = row.chars_used
        row.chars_used = len(orientation)
        row.trimmed = False
        row.included = True
        row.omission_reason = ""
        trace.total_chars_used += row.chars_used - row.budgeted_chars
        trace.overshoot_chars = max(0, trace.total_chars_used - trace.total_char_target)
        trace.budget_overshoot = trace.overshoot_chars > 0
        from core.services.prompt_section_accounting import note

        note(
            row.name, "visible-prefix", "restored", orientation, reason="stable prefix"
        )
        break
    return {**selected, "mode_orientation": orientation}
