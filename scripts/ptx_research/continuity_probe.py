#!/usr/bin/env python3
"""Reasoning-continuity probe: what does DeepSeek actually accept when the assistant turn that called a tool is replayed?

Chat completions (Jarvis route), thinking enabled, a two-request tool conversation. Variants of request 2:
  full        reasoning_content returned exactly as received            (the documented contract)
  omitted     assistant turn replayed WITHOUT reasoning_content         (what a lossy history/compaction would send)
  placeholder reasoning_content replaced by Jarvis' legacy placeholder  (visible_model_adapters.py)
  truncated   reasoning_content cut to its first 80 characters          (an interrupted/compacted trace)
  failover    full reasoning_content, but request 2 goes to deepseek-v4-pro (model failover mid-conversation)
Messages route (thinking enabled): full content blocks / thinking block dropped / thinking text altered.
  python -m scripts.ptx_research.continuity_probe --n 3
"""
from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from scripts.ptx_research.model_driver import read_key

OUT = Path(__file__).resolve().parents[2] / "docs" / "research" / "programmatic-tool-execution" / "results"
PLACEHOLDER = "[legacy turn — reasoning trace not preserved before reasoning_content persistence shipped]"
TOOL = {"type": "function", "function": {"name": "git_status", "description": "Show the git status.", "parameters": {"type": "object", "properties": {}}}}
ASK = "Check the git status with the tool, think carefully about whether the tree is clean, then tell me the branch."


def _post(url: str, body: dict, headers: dict) -> tuple[int, Any]:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as exc:  # an HTTP error is the DATA this probe collects
        return exc.code, exc.read().decode(errors="replace")[:240]


def chat_variant(key: str, variant: str) -> dict[str, Any]:
    h = {"content-type": "application/json", "authorization": f"Bearer {key}"}
    base = {"model": "deepseek-flash", "stream": False, "reasoning_effort": "high", "thinking": {"type": "enabled"}, "tools": [TOOL]}
    code, res = _post("https://api.deepseek.com/v1/chat/completions", {**base, "messages": [{"role": "user", "content": ASK}]}, h)
    if code != 200 or not res["choices"][0]["message"].get("tool_calls"):
        return {"variant": variant, "step1": code, "result": "no_tool_call", "detail": str(res)[:160]}
    m = res["choices"][0]["message"]
    asst: dict[str, Any] = {"role": "assistant", "content": m.get("content") or "", "tool_calls": m["tool_calls"]}
    rc = m.get("reasoning_content")
    if variant in ("full", "failover"):
        asst["reasoning_content"] = rc
    elif variant == "placeholder":
        asst["reasoning_content"] = PLACEHOLDER
    elif variant == "truncated":
        asst["reasoning_content"] = (rc or "")[:80]
    tool_msg = {"role": "tool", "tool_call_id": m["tool_calls"][0]["id"], "content": json.dumps({"branch": "feature/ptx", "clean": False})}
    body2 = {**base, "model": "deepseek-v4-pro" if variant == "failover" else "deepseek-flash",
             "messages": [{"role": "user", "content": ASK}, asst, tool_msg]}
    if variant == "failover":
        body2.pop("reasoning_effort", None)
    code2, res2 = _post("https://api.deepseek.com/v1/chat/completions", body2, h)
    out: dict[str, Any] = {"variant": variant, "step1": 200, "had_reasoning": bool(rc), "step2": code2}
    if code2 == 200:
        msg = res2["choices"][0]["message"]
        out["answer_mentions_branch"] = "feature/ptx" in (msg.get("content") or "")
        out["answer"] = (msg.get("content") or "")[:120]
    else:
        out["detail"] = str(res2)[:240]
    return out


def messages_variant(key: str, variant: str) -> dict[str, Any]:
    h = {"content-type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01"}
    tools = [{"name": "git_status", "description": "Show the git status.", "input_schema": {"type": "object", "properties": {}}}]
    base = {"model": "deepseek-flash", "max_tokens": 1500, "tools": tools, "thinking": {"type": "enabled", "budget_tokens": 1024}}
    code, res = _post("https://api.deepseek.com/anthropic/v1/messages", {**base, "messages": [{"role": "user", "content": ASK}]}, h)
    if code != 200 or not any(b.get("type") == "tool_use" for b in res.get("content", [])):
        return {"variant": variant, "step1": code, "result": "no_tool_call", "detail": str(res)[:160]}
    blocks = res["content"]
    if variant == "no_thinking":
        blocks = [b for b in blocks if b.get("type") != "thinking"]
    elif variant == "altered_thinking":
        blocks = [{**b, "thinking": "altered"} if b.get("type") == "thinking" else b for b in blocks]
    tu = next(b for b in res["content"] if b.get("type") == "tool_use")
    msgs = [{"role": "user", "content": ASK}, {"role": "assistant", "content": blocks},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tu["id"], "content": json.dumps({"branch": "feature/ptx", "clean": False})}]}]
    code2, res2 = _post("https://api.deepseek.com/anthropic/v1/messages", {**base, "messages": msgs}, h)
    out: dict[str, Any] = {"variant": variant, "step1": 200, "had_thinking": any(b.get("type") == "thinking" for b in res["content"]), "step2": code2}
    if code2 == 200:
        out["answer_mentions_branch"] = "feature/ptx" in " ".join(b.get("text", "") for b in res2.get("content", []))
    else:
        out["detail"] = str(res2)[:240]
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=3)
    n = ap.parse_args().n
    key = read_key()
    rows: list[dict] = []
    for variant in ("full", "omitted", "placeholder", "truncated", "failover"):
        for i in range(n):
            rows.append({"route": "chat", "i": i, **chat_variant(key, variant)})
    for variant in ("full", "no_thinking", "altered_thinking"):
        for i in range(n):
            rows.append({"route": "messages", "i": i, **messages_variant(key, variant)})
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "continuity.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print(f"continuity: {len(rows)} runs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
