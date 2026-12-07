"""The id-probe variants must differ ONLY in the id / reasoning field they claim to vary."""
from scripts.ptx_research.continuity_id_probe import FAKE, PLACEHOLDER, variants


def _real():
    return {"content": "", "reasoning_content": "thinking…", "tool_calls": [{"id": "call_00_real", "type": "function", "function": {"name": "git_status", "arguments": "{}"}}]}


def test_variants_vary_only_what_they_name():
    v = variants(_real())
    assert v["real_id_no_rc"][0][1]["tool_calls"][0]["id"] == "call_00_real" and "reasoning_content" not in v["real_id_no_rc"][0][1]
    assert v["real_id_text_changed"][0][1]["content"] == "Different visible text." and v["real_id_text_changed"][0][2]["tool_call_id"] == "call_00_real"
    for k in ("fake_id_no_rc", "fake_id_empty_rc", "fake_id_placeholder", "fake_id_thinking_off"):
        msgs = v[k][0]
        assert msgs[1]["tool_calls"][0]["id"] == FAKE and msgs[2]["tool_call_id"] == FAKE
    assert v["fake_id_empty_rc"][0][1]["reasoning_content"] == "" and v["fake_id_placeholder"][0][1]["reasoning_content"] == PLACEHOLDER
    assert "reasoning_content" not in v["fake_id_no_rc"][0][1] and v["fake_id_thinking_off"][1] == {"thinking": {"type": "disabled"}}
