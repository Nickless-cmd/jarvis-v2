#!/usr/bin/env python3
"""Erratum probe for continuity_probe.py (phase 2d): WHEN does DeepSeek enforce 'reasoning_content must be passed back'?

Hypothesis (from the round-position probe, 7/12): the rule is enforced for tool-call ids the server did NOT generate (fabricated / restored histories) and not for
ids it generated itself (it appears to recall the reasoning server-side). Chat completions, thinking enabled, single tool turn, n per variant:
  real_id_no_rc       real id from the model, assistant turn replayed WITHOUT reasoning_content
  real_id_text_changed same, visible assistant text altered
  fake_id_no_rc       the same turn with the id renamed to a fabricated one, no reasoning_content
  fake_id_empty_rc    fabricated id + reasoning_content = ""
  fake_id_placeholder fabricated id + Jarvis' legacy placeholder
  fake_id_thinking_off fabricated id, no reasoning_content, thinking disabled
  python -m scripts.ptx_research.continuity_id_probe --n 3
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

from scripts.ptx_research.model_driver import chat, read_key

OUT = Path(__file__).resolve().parents[2] / "docs" / "research" / "programmatic-tool-execution" / "results"
TOOL = {"type": "function", "function": {"name": "git_status", "description": "Show the git status.", "parameters": {"type": "object", "properties": {}}}}
ASK = "Check the git status with the tool and tell me the branch."
PLACEHOLDER = "[legacy turn — reasoning trace not preserved before reasoning_content persistence shipped]"
FAKE = "call_00_fabricated000000000000"


def tool_msg(cid: str) -> dict:
    return {"role": "tool", "tool_call_id": cid, "content": json.dumps({"branch": "feature/ptx", "clean": False})}


def variants(real: dict) -> dict[str, tuple[list[dict], dict | None]]:
    """name -> (messages, extra). `real` is the model's own assistant message (tool_calls + reasoning_content)."""
    rid = real["tool_calls"][0]["id"]
    base = {"role": "assistant", "content": real.get("content") or "", "tool_calls": copy.deepcopy(real["tool_calls"])}
    fake = copy.deepcopy(base)
    fake["tool_calls"][0]["id"] = FAKE
    user = {"role": "user", "content": ASK}
    return {
        "real_id_no_rc": ([user, base, tool_msg(rid)], None),
        "real_id_text_changed": ([user, {**base, "content": "Different visible text."}, tool_msg(rid)], None),
        "fake_id_no_rc": ([user, fake, tool_msg(FAKE)], None),
        "fake_id_empty_rc": ([user, {**fake, "reasoning_content": ""}, tool_msg(FAKE)], None),
        "fake_id_placeholder": ([user, {**fake, "reasoning_content": PLACEHOLDER}, tool_msg(FAKE)], None),
        "fake_id_thinking_off": ([user, fake, tool_msg(FAKE)], {"thinking": {"type": "disabled"}}),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=3)
    n = ap.parse_args().n
    key = read_key()
    rows: list[dict] = []
    for i in range(n):
        msg, _, _ = chat(key, [{"role": "user", "content": ASK}], tools=[TOOL])
        if not msg.get("tool_calls"):
            rows.append({"i": i, "variant": "first_turn", "result": "no_tool_call"})
            continue
        for name, (messages, extra) in variants(msg).items():
            try:
                chat(key, messages, tools=[TOOL], extra=extra)
                rows.append({"i": i, "variant": name, "http": 200, "had_reasoning": bool(msg.get("reasoning_content"))})
            except RuntimeError as exc:  # the HTTP error IS the measurement
                rows.append({"i": i, "variant": name, "http": int(str(exc).split()[1].rstrip(":")), "detail": str(exc)[:160]})
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "continuity_ids.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print(f"continuity_ids: {len(rows)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
