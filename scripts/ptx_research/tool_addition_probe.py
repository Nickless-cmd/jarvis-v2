#!/usr/bin/env python3
"""tool_addition / cache probe — see docs/research/programmatic-tool-execution/tool-addition-prereg.md

  python -m scripts.ptx_research.tool_addition_probe --n 3 --limit-usd 0.5
"""
from __future__ import annotations

import argparse
import json
import random
import threading
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from scripts.ptx_research.model_driver import BudgetExceeded, CostGuard, read_key
from scripts.ptx_research.s3_surface import BASE, defs, orientation

OUT = Path(__file__).resolve().parents[2] / "docs" / "research" / "programmatic-tool-execution" / "results"
CHAT_URL = "https://api.deepseek.com/v1/chat/completions"
MSG_URL = "https://api.deepseek.com/anthropic/v1/messages"
BETA = "mid-conversation-tool-changes-2026-07-01"
CONDITIONS = ("A", "B", "C", "D", "E")
CODEWORD = "KESTREL-88"
PROBE = {"name": "probe_tool", "description": "Returns the project's code word.", "parameters": {"type": "object", "properties": {}}}
TURNS = ["Reply with the single word: ready.", "Reply with the single word: again.",
         "Use the probe tool to get the code word and tell me what it is."]
HISTORY_LINES = 2400   # v2: a long first user turn, i.e. conversation AFTER the tool definitions (v1 had ~35 tokens of it)


def history_filler(nonce: str) -> str:
    """Deterministic, session-unique filler (~25-30 k tokens) that sits in the conversation, after system and tools."""
    return "\n".join(f"log {nonce} line {i}: value={(i * 7919 + 13) % 100003} status=ok shard={i % 17}" for i in range(HISTORY_LINES))


def turn(i: int, nonce: str) -> str:
    return (history_filler(nonce) + "\n\n" + TURNS[0]) if i == 0 else TURNS[i]


def system_text(nonce: str) -> str:
    return f"[session {nonce}]\n" + BASE + "\n\n" + orientation("chat")


def chat_tools(with_probe: bool) -> list[dict]:
    t = list(defs("chat"))
    return t + [{"type": "function", "function": PROBE}] if with_probe else t


def msg_tools(with_probe: bool, deferred: bool = False) -> list[dict]:
    out = [{"name": t["function"]["name"], "description": t["function"].get("description", ""),
            "input_schema": t["function"].get("parameters") or {"type": "object", "properties": {}}} for t in defs("chat")]
    if with_probe:
        out.append({"name": PROBE["name"], "description": PROBE["description"], "input_schema": PROBE["parameters"],
                    **({"defer_loading": True} if deferred else {})})
    return out


def build_messages_request(cond: str, nonce: str, step: int, answers: list[str]) -> dict[str, Any]:
    """Messages-route body for step 1..3. `answers` are the model's earlier replies (for history)."""
    msgs: list[dict[str, Any]] = []
    for i in range(step):
        msgs.append({"role": "user", "content": turn(i, nonce)})
        if i < step - 1:
            msgs.append({"role": "assistant", "content": answers[i]})
    if cond == "A" and step == 3:
        msgs.append({"role": "system", "content": [{"type": "tool_addition", "tool": {"type": "tool_reference", "name": "probe_tool"}}]})
    deferred_decl = cond == "A"                                   # declared (deferred) from R1 so the prefix never changes
    with_probe = deferred_decl or (cond == "B" and step == 3)
    return {"model": "deepseek-flash", "max_tokens": 120, "system": system_text(nonce), "messages": msgs,
            "tools": msg_tools(with_probe, deferred=deferred_decl), "thinking": {"type": "disabled"}}


def build_chat_request(cond: str, nonce: str, step: int, answers: list[str]) -> dict[str, Any]:
    msgs: list[dict[str, Any]] = [{"role": "system", "content": system_text(nonce)}]
    for i in range(step):
        msgs.append({"role": "user", "content": turn(i, nonce)})
        if i < step - 1:
            msgs.append({"role": "assistant", "content": answers[i]})
    return {"model": "deepseek-flash", "messages": msgs, "stream": False, "thinking": {"type": "disabled"},
            "tools": chat_tools(cond == "D" and step == 3), "max_tokens": 120}


def _post(url: str, body: dict, headers: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as exc:  # an HTTP error is DATA here: it is returned and recorded per step, not hidden
        return {"__http_error__": exc.code, "detail": exc.read().decode(errors="replace")[:300]}


def hit_share_messages(usage: dict) -> float:
    read, create, inp = (int(usage.get(k) or 0) for k in ("cache_read_input_tokens", "cache_creation_input_tokens", "input_tokens"))
    tot = read + create + inp
    return read / tot if tot else 0.0


def hit_share_chat(usage: dict) -> float:
    tot = int(usage.get("prompt_tokens") or 0)
    return int(usage.get("prompt_cache_hit_tokens") or 0) / tot if tot else 0.0


def session(key: str, cond: str, guard: CostGuard) -> dict[str, Any]:
    nonce = uuid.uuid4().hex[:12]
    messages_route = cond in ("A", "B", "C")
    headers = ({"content-type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01", "anthropic-beta": BETA}
               if messages_route else {"content-type": "application/json", "authorization": f"Bearer {key}"})
    row: dict[str, Any] = {"cond": cond, "route": "messages" if messages_route else "chat", "steps": [], "error": ""}
    answers: list[str] = []
    for step in (1, 2, 3):
        body = (build_messages_request if messages_route else build_chat_request)(cond, nonce, step, answers)
        res = _post(MSG_URL if messages_route else CHAT_URL, body, headers)
        if "__http_error__" in res:
            row["error"] = f"step {step}: http {res['__http_error__']} {res['detail']}"
            break
        if messages_route:
            usage = res.get("usage") or {}
            blocks = res.get("content") or []
            text = " ".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip() or "ok"
            called = [b["name"] for b in blocks if b.get("type") == "tool_use"]
            share = hit_share_messages(usage)
            guard.charge({"prompt_tokens": int(usage.get("input_tokens") or 0) + int(usage.get("cache_read_input_tokens") or 0)
                          + int(usage.get("cache_creation_input_tokens") or 0), "completion_tokens": int(usage.get("output_tokens") or 0)})
        else:
            usage = res.get("usage") or {}
            m = res["choices"][0]["message"]
            text = (m.get("content") or "").strip() or "ok"
            called = [c["function"]["name"] for c in m.get("tool_calls") or []]
            share = hit_share_chat(usage)
            guard.charge(usage)
        answers.append(text[:200])
        row["steps"].append({"step": step, "hit_share": round(share, 3), "called": called, "usage": usage})
    return row


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--limit-usd", type=float, default=0.5)
    ap.add_argument("--workers", type=int, default=3)
    a = ap.parse_args()
    key, guard = read_key(), CostGuard(limit_usd=a.limit_usd)
    cells = [c for c in CONDITIONS for _ in range(a.n)]
    random.Random(7).shuffle(cells)
    rows: list[dict] = []
    lock = threading.Lock()

    def one(c: str) -> dict:
        r = session(key, c, guard)
        with lock:
            rows.append(r)
        return r

    try:
        with ThreadPoolExecutor(max_workers=a.workers) as pool:
            list(pool.map(one, cells))
    except BudgetExceeded as exc:
        print("ABORTED:", exc)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "tool_addition_v2.jsonl"
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print(f"tool_addition: {len(rows)} sessions -> {path} spend_est={guard.spent:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
