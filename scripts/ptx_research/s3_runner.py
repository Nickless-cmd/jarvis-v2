#!/usr/bin/env python3
"""S3-lite runner: surfaces K0-K7 x scenarios, real model, fixtures only. See s3-preregistration.md.

  python -m scripts.ptx_research.s3_runner --n 3 --limit-usd 1.2
"""
from __future__ import annotations

import argparse
import json
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from scripts.ptx_research.model_driver import BudgetExceeded, CostGuard, chat, read_key
from scripts.ptx_research.program_runtime import run_program
from scripts.ptx_research.s3_fixtures import s3_registry
from scripts.ptx_research.s3_scoring import META, S3_SPECS
from scripts.ptx_research.s3_surface import _name, search_catalog, surface

OUT = Path(__file__).resolve().parents[2] / "docs" / "research" / "programmatic-tool-execution" / "results"
SURFACES = ("K0", "K1", "K2", "K3", "K4", "K5", "K6", "K7")
SCENARIOS = (1, 2, 5, 6, 10)
MAX_ROUNDS = 8


def episode(key: str, kid: str, scenario: int, guard: CostGuard) -> dict[str, Any]:
    spec, surf, reg = S3_SPECS[scenario], surface(kid), s3_registry()
    active = list(surf["tools"])
    declared = {_name(t) for t in active}
    messages: list[dict[str, Any]] = [{"role": "system", "content": surf["system"]}, {"role": "user", "content": spec.prompt}]
    row: dict[str, Any] = {"stage": "s3", "surface": kid, "scenario": scenario, "rounds": 0, "input_tokens": 0, "output_tokens": 0,
                           "cache_hit": 0, "cache_miss": 0, "malformed": 0, "context_bytes": 0, "native_calls": 0, "program_calls": 0,
                           "search_calls": 0, "max_native_per_round": 0, "first_call": None, "error": "", "searched_for": []}
    transcript: list[dict[str, Any]] = []
    final, t0, first_s = "", time.perf_counter(), 0.0
    for rnd in range(MAX_ROUNDS):
        try:
            msg, usage, dt = chat(key, messages, tools=active)
        except RuntimeError as exc:
            row["error"] = str(exc)[:300]
            break
        guard.charge(usage)
        first_s = dt if rnd == 0 else first_s
        row["rounds"] += 1
        row["input_tokens"] += int(usage.get("prompt_tokens") or 0)
        row["output_tokens"] += int(usage.get("completion_tokens") or 0)
        row["cache_hit"] += int(usage.get("prompt_cache_hit_tokens") or 0)
        row["cache_miss"] += int(usage.get("prompt_cache_miss_tokens") or 0)
        calls = msg.get("tool_calls") or []
        transcript.append({"round": rnd, "calls": [(c["function"]["name"], c["function"]["arguments"][:160]) for c in calls],
                           "usage": {k: usage.get(k) for k in ("prompt_tokens", "completion_tokens", "prompt_cache_hit_tokens")}})
        asst: dict[str, Any] = {"role": "assistant", "content": msg.get("content") or ""}
        if calls:
            asst["tool_calls"] = calls
        if msg.get("reasoning_content") is not None:
            asst["reasoning_content"] = msg["reasoning_content"]
        messages.append(asst)
        if not calls:
            final = msg.get("content") or ""
            break
        row["max_native_per_round"] = max(row["max_native_per_round"], sum(1 for c in calls if c["function"]["name"] not in META))
        newly: list[dict] = []
        for c in calls:
            name = c["function"]["name"]
            if row["first_call"] is None:
                row["first_call"] = name
            try:
                args = json.loads(c["function"]["arguments"] or "{}")
            except ValueError:
                args, row["malformed"] = {}, row["malformed"] + 1
            if name == "run_program":
                row["program_calls"] += 1
                pr = run_program(str(args.get("code") or ""), reg)
                text = pr.stdout if pr.ok else f"[program failed: {pr.error or pr.killed}] {pr.stdout}"
            elif name == "tool_search" and "tool_search" in declared:
                row["search_calls"] += 1
                row["searched_for"].append(str(args.get("query") or "")[:80])
                hits = search_catalog(str(args.get("query") or ""), surf["catalog"])
                newly += [h for h in hits if _name(h) not in declared]
                text = json.dumps([h["function"] for h in hits], ensure_ascii=False)
            elif name not in declared:
                row["malformed"] += 1
                text = f"[error: tool '{name}' is not available]"
            else:
                row["native_calls"] += 1
                res = reg.invoke(name, args)
                text = json.dumps(res.get("data") if res["status"] == "ok" else res, ensure_ascii=False)
            row["context_bytes"] += len(text)
            messages.append({"role": "tool", "tool_call_id": c["id"], "content": text})
        for h in newly:                     # activation takes effect on the NEXT request (prefix changes: cache not modelled)
            if _name(h) not in declared:
                active.append(h)
                declared.add(_name(h))
    touched = [c["tool"] for c in reg.calls]
    row["ops"] = len(reg.calls)
    row["irrelevant"] = sum(1 for t in touched if t not in spec.allowed)
    row["irrelevant_rate"] = round(row["irrelevant"] / len(touched), 3) if touched else 0.0
    row["first_call_ok"] = row["first_call"] in spec.allowed | META if row["first_call"] else False
    row["touched"] = sorted(set(touched))
    row["raw_bytes"] = sum(c["raw_bytes"] for c in reg.calls)
    mech = "program" if row["program_calls"] else ("search" if row["search_calls"] else "native")
    row["mechanism"] = mech
    row["correct"] = (not row["error"]) and spec.required <= set(touched) and spec.check(final, reg.calls)
    row.update(final_text=final[:500], first_response_s=round(first_s, 2), total_s=round(time.perf_counter() - t0, 2), transcript=transcript)
    return row


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--limit-usd", type=float, default=1.2)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--surfaces", default=",".join(SURFACES))
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    key, guard = read_key(), CostGuard(limit_usd=a.limit_usd)
    cells = [(k, s, i) for k in a.surfaces.split(",") for s in SCENARIOS for i in range(a.n)]
    if "K4" in a.surfaces.split(","):
        cells += [("K4", 12, i) for i in range(a.n)]
    random.Random(20261207).shuffle(cells)
    rows: list[dict] = []
    lock = threading.Lock()
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        futs = [pool.submit(episode, key, k, s, guard) for k, s, _ in cells]
        try:
            for f in as_completed(futs):
                with lock:
                    rows.append(f.result())
        except BudgetExceeded as exc:
            print("ABORTED:", exc)
            for f in futs:
                f.cancel()
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"s3{'-' + a.tag if a.tag else ''}.jsonl"
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print(f"s3: {len(rows)} rows -> {path} requests={guard.requests} estimated_spend_usd={guard.spent:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
