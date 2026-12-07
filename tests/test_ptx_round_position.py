"""The probe's cells must differ in exactly what the pre-registration says they differ in."""
from __future__ import annotations

from scripts.ptx_research.round_position_probe import CELLS, EXPECTED, NOTE, build_request, history, orientation


def _sys(cell):
    return build_request(cell)["messages"][0]["content"]


def test_rule_cells_differ_only_by_rule_14():
    assert "Én runde = ALLE" in _sys("P1-rule") and "Én runde = ALLE" not in _sys("P1-norule")
    assert "kald nr. 6 og frem" in _sys("P8seq-rule") and "kald nr. 6 og frem" not in _sys("P8seq-norule")
    a, b = orientation(True), orientation(False)
    assert "**15." in b and "**13." in b and len(a) - len(b) > 1500        # the neighbours survive; ~1.7 k chars are gone


def test_positions_have_the_declared_history():
    p1 = build_request("P1-rule")["messages"]
    seq = build_request("P8seq-rule")["messages"]
    par = build_request("P8par-rule")["messages"]
    assert [m["role"] for m in p1] == ["system", "user"]
    assert sum(1 for m in seq if m["role"] == "assistant") == 7 and all(len(m.get("tool_calls", [])) == 1 for m in seq if m["role"] == "assistant")
    assert sum(1 for m in par if m["role"] == "assistant") == 7 and all(len(m.get("tool_calls", [])) == 2 for m in par if m["role"] == "assistant")


def test_every_prefilled_call_id_is_answered_in_order():
    for kind in ("seq", "par"):
        h = history(kind)
        ids = [c["id"] for m in h if m["role"] == "assistant" for c in m["tool_calls"]]
        answers = [m["tool_call_id"] for m in h if m["role"] == "tool"]
        assert ids == answers


def test_note_only_in_the_note_cell_and_only_on_the_last_tool_result():
    for cell in CELLS:
        msgs = build_request(cell)["messages"]
        has = [i for i, m in enumerate(msgs) if NOTE in str(m.get("content"))]
        assert has == ([len(msgs) - 1] if cell.endswith("note") else [])


def test_tool_surface_is_the_real_code_surface_and_contains_the_expected_tools():
    names = {t["function"]["name"] for t in build_request("P1-rule")["tools"]}
    assert len(names) == 128 and set(EXPECTED) <= names


def test_prefilled_assistant_turns_carry_reasoning_content():
    """DeepSeek rejects (HTTP 400) tool turns with ids it did not generate unless reasoning_content is passed back (round-position run 1 failed on this)."""
    for kind in ("seq", "par"):
        turns = [m for m in history(kind) if m["role"] == "assistant"]
        assert len(turns) == 7 and all(m.get("reasoning_content") for m in turns)


def test_implicit_variants_name_neither_tools_nor_the_items_to_check():
    """The point of the implicit probe is that the independence is NOT handed to the model (the named probe hit a ceiling)."""
    import re
    from scripts.ptx_research.round_position_probe import IMPLICIT_ASK, task
    banned = re.compile(r"git|status|commit|side.?task|inbox|working.?tree|branch|overview", re.IGNORECASE)
    for impl in IMPLICIT_ASK:
        for cell in CELLS:
            text = task(cell, impl)
            assert not banned.search(text), (impl, cell, text)
    assert task("P1-rule", "V1") == "Tell me whether things look safe to deploy."
    assert task("P8seq-rule", "V2").endswith("then catch me up on where the project stands.")


def test_named_task_text_is_unchanged_by_the_refactor():
    from scripts.ptx_research.round_position_probe import task
    assert task("P1-rule").startswith("Give me a status overview")
    assert "until the chain ends, then give me a status overview" in task("P8seq-rule")
