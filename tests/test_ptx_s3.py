"""S3 surfaces, fixtures and episode loop with a scripted model (no network)."""
from __future__ import annotations

import json

from scripts.ptx_research import s3_runner as rn
from scripts.ptx_research.model_driver import CostGuard
from scripts.ptx_research.s3_surface import CORE6, compact, defs, first_sentence, sdk, search_catalog, surface


def test_surface_sizes_match_the_documented_jarvis_surface():
    assert len(defs("chat")) == 107 and len(defs("code")) == 128
    assert len(surface("K0")["tools"]) == len(CORE6) == 6
    assert len(surface("K1")["tools"]) == 107 and surface("K1")["system"] == surface("K0")["system"]
    assert len(surface("K2")["system"]) > 29000                      # orientation text is present
    assert len(surface("K5")["tools"]) == 6 and surface("K5")["tools"][0]["function"]["name"] == "tool_search"
    assert [t["function"]["name"] for t in surface("K6")["tools"]] == ["run_program"]
    assert len(surface("K7")["tools"]) == 108


def test_compact_shortens_only_descriptions():
    full, short = defs("chat"), compact(defs("chat"))
    assert sum(len(t["function"]["description"]) for t in short) < sum(len(t["function"]["description"]) for t in full) / 2
    assert all(a["function"]["parameters"] == b["function"]["parameters"] for a, b in zip(full, short))
    assert first_sentence("One. Two.") == "One."


def test_sdk_declares_every_tool_and_search_finds_real_tools():
    s = sdk(defs("chat"))
    assert all(f"  {t['function']['name']}(" in s for t in defs("chat"))
    assert "git_log" in [t["function"]["name"] for t in search_catalog("git commit history log", defs("chat"))]


class Scripted:
    def __init__(self, turns):
        self.turns = list(turns)

    def __call__(self, key, messages, *, tools, extra=None, timeout=0):
        return self.turns.pop(0), {"prompt_tokens": 10, "completion_tokens": 5, "prompt_cache_hit_tokens": 4}, 0.01


def _c(i, name, args):
    return {"id": f"c{i}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def test_native_overview_is_scored_and_first_call_accuracy_is_recorded(monkeypatch):
    monkeypatch.setattr(rn, "chat", Scripted([
        {"content": "", "tool_calls": [_c(1, "git_status", {}), _c(2, "git_log", {}), _c(3, "list_side_tasks", {}), _c(4, "inbox", {})]},
        {"content": "On feature/ptx; open task: paste store; 2 recent commits; 2 messages."}]))
    r = rn.episode("k", "K1", 1, CostGuard(1.0))
    assert r["correct"] and r["rounds"] == 2 and r["ops"] == 4 and r["max_native_per_round"] == 4
    assert r["first_call_ok"] and r["irrelevant"] == 0 and r["cache_hit"] == 8 and r["mechanism"] == "native"


def test_irrelevant_and_undeclared_calls_are_counted(monkeypatch):
    monkeypatch.setattr(rn, "chat", Scripted([
        {"content": "", "tool_calls": [_c(1, "git_status", {}), _c(2, "recall", {"query": "x"}), _c(3, "nonexistent", {})]},
        {"content": "feature/ptx"}]))
    r = rn.episode("k", "K1", 10, CostGuard(1.0))
    assert not r["correct"]                      # an extra tool call violates S10's "only git_status"
    assert r["irrelevant"] == 1 and r["malformed"] == 1


def test_discovery_activates_tools_for_the_next_round_only(monkeypatch):
    seen = []

    def chat(key, messages, *, tools, extra=None, timeout=0):
        seen.append([t["function"]["name"] for t in tools])
        return [{"content": "", "tool_calls": [_c(1, "tool_search", {"query": "git branch status"})]},
                {"content": "", "tool_calls": [_c(2, "git_status", {})]},
                {"content": "We are on feature/ptx."}][len(seen) - 1], {"prompt_tokens": 1, "completion_tokens": 1}, 0.0
    monkeypatch.setattr(rn, "chat", chat)
    r = rn.episode("k", "K5", 10, CostGuard(1.0))
    assert "git_status" not in seen[0] and "git_status" in seen[1]
    assert r["correct"] and r["search_calls"] == 1 and r["mechanism"] == "search"
