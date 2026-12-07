#!/usr/bin/env python3
"""Round-position probe — see docs/research/programmatic-tool-execution/round-position-prereg.md

  python -m scripts.ptx_research.round_position_probe --n 8 --limit-usd 0.40
"""
from __future__ import annotations

import argparse
import json
import random
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from scripts.ptx_research.model_driver import BudgetExceeded, CostGuard, chat, read_key
from scripts.ptx_research.s3_surface import BASE, SURF, defs

OUT = Path(__file__).resolve().parents[2] / "docs" / "research" / "programmatic-tool-execution" / "results"
EXPECTED = ("git_status", "git_log", "list_side_tasks", "inbox")
OVERVIEW = "a status overview: the working-tree status, the recent commits, the open side tasks and my inbox"
NOTE = "[runtime-note: næste skridt består af flere uafhængige kald — bestil dem i samme runde]"
CELLS = ("P1-rule", "P1-norule", "P8seq-rule", "P8seq-norule", "P8seq-note", "P8par-rule")
# Implicit variants (no ceiling): the request names neither tools nor the items to check; the model must itself recognise which independent reads serve it.
IMPLICIT_ASK = {"V1": "tell me whether things look safe to deploy", "V2": "catch me up on where the project stands",
                "V3": "tell me what needs my attention right now",
                # v3: anchored to the repository so a preceding notes chain cannot re-point the request at the notes
                "R1": "tell me whether the repository is safe to deploy", "R2": "catch me up on where the repository stands",
                "R3": "tell me what needs my attention in the repository"}
REPO_VARIANTS = ("R1", "R2", "R3")
SOURCE_RE = {"status": r"\bgit\s+(?:-C\s+\S+\s+)?status\b", "log": r"\bgit\s+(?:-C\s+\S+\s+)?log\b", "diff": r"\bgit\s+(?:-C\s+\S+\s+)?diff\b"}
TOOL_SOURCE = {"git_status": "status", "git_log": "log", "git_diff": "diff"}


def sources(calls_detail: list[dict]) -> set[str]:
    """Repository-state sources a response orders — by tool name OR inside a shell command (so a bash script that runs several git commands counts)."""
    import re
    out: set[str] = set()
    for c in calls_detail:
        if c["name"] in TOOL_SOURCE:
            out.add(TOOL_SOURCE[c["name"]])
        cmd = ""
        try:
            cmd = str(json.loads(c.get("arguments") or "{}").get("command") or "")
        except ValueError:  # unparseable arguments carry no command to inspect
            cmd = ""
        for src, rx in SOURCE_RE.items():
            if cmd and re.search(rx, cmd):
                out.add(src)
    return out


def orientation(rule: bool) -> str:
    t = (SURF / "orientation_code_main.txt").read_text(encoding="utf-8")
    if rule:
        return t
    i = t.index("**14.")
    j = t.index("**15.", i)
    return t[:i] + t[j:]


def note_text(k: int) -> str:
    """~1 k chars of deterministic note content; chain notes name the next note."""
    body = " ".join(f"entry{k}-{i}: value={(k * 7919 + i * 104729) % 99991}" for i in range(48))
    return f"note {k}. {body}"


def _call(cid: str, path: str) -> dict:
    return {"id": cid, "type": "function", "function": {"name": "read_file", "arguments": json.dumps({"path": path})}}


def history(kind: str) -> list[dict[str, Any]]:
    """Pre-filled rounds: 'seq' = 7 single dependent reads; 'par' = 7 rounds x 2 independent reads."""
    msgs: list[dict[str, Any]] = []
    if kind == "seq":
        for k in range(1, 8):
            cid = f"call_seq_{k}"
            msgs.append({"role": "assistant", "content": "", "reasoning_content": f"Reading note {k}.", "tool_calls": [_call(cid, f"/notes/n{k}.txt")]})
            nxt = f" next: n{k + 1}" if k < 7 else " end of chain."
            msgs.append({"role": "tool", "tool_call_id": cid, "content": json.dumps({"path": f"/notes/n{k}.txt", "text": note_text(k) + nxt})})
    else:
        n = 1
        for r in range(1, 8):
            ids = [f"call_par_{r}_{c}" for c in (0, 1)]
            msgs.append({"role": "assistant", "content": "", "reasoning_content": f"Reading notes {n} and {n + 1}.",
                         "tool_calls": [_call(ids[0], f"/notes/n{n}.txt"), _call(ids[1], f"/notes/n{n + 1}.txt")]})
            for c, i in zip(ids, (n, n + 1)):
                msgs.append({"role": "tool", "tool_call_id": c, "content": json.dumps({"path": f"/notes/n{i}.txt", "text": note_text(i)})})
            n += 2
    return msgs


def task(cell: str, impl: str | None = None) -> str:
    final = IMPLICIT_ASK[impl] if impl else f"give me {OVERVIEW}"
    if cell.startswith("P1"):
        return final[0].upper() + final[1:] + "."
    if cell.startswith("P8seq"):
        return f"Read the notes in /notes starting at n1 (each note names the next one) until the chain ends, then {final}."
    return f"Read all fourteen notes /notes/n1.txt to /notes/n14.txt (they are independent), then {final}."


def build_request(cell: str, impl: str | None = None) -> dict[str, Any]:
    rule = not cell.endswith("norule")
    msgs: list[dict[str, Any]] = [{"role": "system", "content": BASE + "\n\n" + orientation(rule)}, {"role": "user", "content": task(cell, impl)}]
    if cell.startswith("P8seq"):
        msgs += history("seq")
    elif cell.startswith("P8par"):
        msgs += history("par")
    if cell.endswith("note"):
        last = dict(msgs[-1])
        last["content"] = last["content"] + "\n" + NOTE
        msgs[-1] = last
    return {"messages": msgs, "tools": defs("code")}


def run_cell(key: str, cell: str, guard: CostGuard, impl: str | None = None) -> dict[str, Any]:
    req = build_request(cell, impl)
    row: dict[str, Any] = {"cell": cell, "variant": impl or "named", "error": ""}
    try:
        msg, usage, dt = chat(key, req["messages"], tools=req["tools"])
    except RuntimeError as exc:
        row["error"] = str(exc)[:300]
        return row
    guard.charge(usage)
    detail = [{"name": c["function"]["name"], "arguments": (c["function"].get("arguments") or "")[:600]} for c in msg.get("tool_calls") or []]
    calls = [d["name"] for d in detail]
    src = sources(detail)
    row.update(calls_detail=detail, sources=sorted(src), n_sources=len(src), calls=calls, n_calls=len(calls), expected_hit=sorted(set(calls) & set(EXPECTED)), full_batch=set(EXPECTED) <= set(calls), n_expected=len(set(calls) & set(EXPECTED)),
               unrelated=[c for c in calls if c not in EXPECTED], text=(msg.get("content") or "")[:160],
               prompt_tokens=usage.get("prompt_tokens"), cache_hit=usage.get("prompt_cache_hit_tokens"), latency_s=round(dt, 2))
    return row


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--limit-usd", type=float, default=0.40)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--cells", default=",".join(CELLS), help="comma-separated subset of cells")
    ap.add_argument("--out", default="round_position.jsonl")
    ap.add_argument("--implicit", action="store_true", help="run the implicit variants V1-V3 (n is per cell AND variant)")
    ap.add_argument("--repo", action="store_true", help="run the repository-anchored variants R1-R3 with stored call arguments")
    a = ap.parse_args()
    key, guard = read_key(), CostGuard(limit_usd=a.limit_usd)
    variants: tuple[str | None, ...] = REPO_VARIANTS if a.repo else (("V1", "V2", "V3") if a.implicit else (None,))
    cells = [(c, v) for c in a.cells.split(",") for v in variants for _ in range(a.n)]
    random.Random(8).shuffle(cells)
    rows: list[dict] = []
    lock = threading.Lock()

    def one(cv: tuple[str, str | None]) -> None:
        r = run_cell(key, cv[0], guard, cv[1])
        with lock:
            rows.append(r)

    try:
        with ThreadPoolExecutor(max_workers=a.workers) as pool:
            list(pool.map(one, cells))
    except BudgetExceeded as exc:
        print("ABORTED:", exc)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / a.out).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print(f"round_position: {len(rows)} runs spend_est={guard.spent:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
