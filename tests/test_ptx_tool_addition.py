"""Request construction for the tool_addition probe: the claim under test depends on EXACTLY what changes between R2 and R3."""
from __future__ import annotations

from scripts.ptx_research.tool_addition_probe import (build_chat_request, build_messages_request, hit_share_chat, hit_share_messages)


def _names(tools):
    return [t.get("name") or t["function"]["name"] for t in tools]


def test_condition_a_keeps_tools_and_system_identical_and_only_appends_after_the_user_turn():
    r2 = build_messages_request("A", "n1", 2, ["ready"])
    r3 = build_messages_request("A", "n1", 3, ["ready", "again"])
    assert r2["tools"] == r3["tools"] and r2["system"] == r3["system"]            # the cached prefix inputs do not change
    assert "probe_tool" in _names(r3["tools"]) and r3["tools"][-1].get("defer_loading") is True
    assert r3["messages"][-1] == {"role": "system", "content": [{"type": "tool_addition", "tool": {"type": "tool_reference", "name": "probe_tool"}}]}
    assert r3["messages"][-2]["role"] == "user"
    assert r3["messages"][: len(r2["messages"])] == r2["messages"]                 # history is a strict extension


def test_condition_b_changes_the_tools_array_between_r2_and_r3():
    r2, r3 = (build_messages_request("B", "n1", s, ["ready", "again"][: s - 1]) for s in (2, 3))
    assert "probe_tool" not in _names(r2["tools"]) and "probe_tool" in _names(r3["tools"])
    assert "defer_loading" not in r3["tools"][-1]


def test_controls_never_change_tools_and_chat_adds_the_probe_only_in_d_r3():
    for cond in ("C",):
        a, b = (build_messages_request(cond, "n", s, ["x", "y"][: s - 1]) for s in (2, 3))
        assert a["tools"] == b["tools"] and "probe_tool" not in _names(b["tools"])
    d2, d3 = (build_chat_request("D", "n", s, ["x", "y"][: s - 1]) for s in (2, 3))
    assert "probe_tool" not in _names(d2["tools"]) and "probe_tool" in _names(d3["tools"])
    e2, e3 = (build_chat_request("E", "n", s, ["x", "y"][: s - 1]) for s in (2, 3))
    assert e2["tools"] == e3["tools"]


def test_nonce_makes_prefixes_unique_per_session():
    assert build_messages_request("C", "a", 1, [])["system"] != build_messages_request("C", "b", 1, [])["system"]


def test_hit_share_formulas():
    assert hit_share_messages({"cache_read_input_tokens": 90, "cache_creation_input_tokens": 0, "input_tokens": 10}) == 0.9
    assert hit_share_messages({}) == 0.0
    assert hit_share_chat({"prompt_tokens": 100, "prompt_cache_hit_tokens": 60}) == 0.6


def test_v2_conversation_after_the_tools_is_long_and_unique_per_session():
    """v1 was blind to tools-before-history invalidation because only ~35 tokens followed the tool definitions."""
    from scripts.ptx_research.tool_addition_probe import history_filler
    b = build_chat_request("D", "n1", 3, ["ready", "again"])
    conv = sum(len(m["content"]) for m in b["messages"] if m["role"] != "system")
    assert conv > 80_000
    assert history_filler("a") != history_filler("b")
