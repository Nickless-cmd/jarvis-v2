def test_compact_trace_and_legacy(monkeypatch):
    from core.services.prompt_sections.attention_frame import (
        _run_budget_selection,
        get_last_attention_traces,
    )
    from core.services.attention_budget import (
        get_attention_budget,
        apply_section_budget,
    )

    for v2 in ("1", "0", "1"):
        monkeypatch.setenv("JARVIS_PROMPT_MODE_LAYOUT_V2", v2)
        for profile in ("visible_compact", "visible_full", "heartbeat"):
            text = "ø" * 55000
            cut, _ = apply_section_budget(
                name="mode_orientation",
                content=text,
                budget=get_attention_budget(profile).mode_orientation,
            )
            chosen, t = _run_budget_selection(
                profile=profile, sections={"mode_orientation": text}
            )
            report = t.summary()
            assert get_last_attention_traces()[profile] == report
            row = next(
                x for x in report["section_details"] if x["name"] == "mode_orientation"
            )
            if v2 == "1" and profile != "heartbeat":
                assert chosen["mode_orientation"] == text
                assert row["budgeted_chars"] == len(cut or "")
                assert (
                    row["restored"] and not row["trimmed"] and row["chars"] == len(text)
                )
                assert report["total_chars_used"] == len(text)
                assert (
                    report["overshoot_chars"] == len(text) - report["total_char_target"]
                )
            else:
                assert chosen["mode_orientation"] == cut
                assert "restored" not in row


def test_untrimmed_orientation_does_not_change_budget_account(monkeypatch):
    from core.services.prompt_sections.attention_frame import _run_budget_selection

    monkeypatch.setenv("JARVIS_PROMPT_MODE_LAYOUT_V2", "1")
    selected, trace = _run_budget_selection(
        profile="visible_full", sections={"mode_orientation": "abc"}
    )
    assert selected["mode_orientation"] == "abc"
    row = next(
        s for s in trace.summary()["section_details"] if s["name"] == "mode_orientation"
    )
    assert row["chars"] == 3 and not row["trimmed"]
    assert "restored" not in row
