#!/usr/bin/env python3
"""Run a research stage against the real model route and write JSONL under docs/research/.../results/.

  python -m scripts.ptx_research.run_experiment --stage s0
  python -m scripts.ptx_research.run_experiment --stage s1 --n 5 --limit-usd 1.0

Stages are small and discriminating; the cost guard aborts the stage when the estimated spend (code table price, cache
ignored — an upper bound) exceeds --limit-usd. Runs are shuffled with a fixed seed; latency is recorded under the
stage's worker concurrency and is therefore comparable across cells but not an absolute figure.
"""
from __future__ import annotations

import argparse
import json
import random
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from scripts.ptx_research.model_driver import BudgetExceeded, CostGuard, chat, read_key, run_episode
from scripts.ptx_research.arms import native_tools
from scripts.ptx_research.scenario_data import scenario_registry

OUT = Path(__file__).resolve().parents[2] / "docs" / "research" / "programmatic-tool-execution" / "results"
S1_SCENARIOS = (1, 2, 5, 6, 10, 12)
S1_ARMS = ("A", "C", "D", "E")
S1_PROMPTS = ("P0", "P2")


def stage_s0(key: str, guard: CostGuard, n: int) -> list[dict]:
    """Does `parallel_tool_calls` change what the model does on the real route? First response only."""
    reg = scenario_registry()
    tools = native_tools(reg)
    msgs = [{"role": "system", "content": "You are the operations assistant of a small software system. Use the tools."},
            {"role": "user", "content": "Give me a quick system overview: inference cost, recent runs, provider health "
                                        "and the runtime status."}]
    rows = []
    for cond, extra in (("omitted", {}), ("true", {"parallel_tool_calls": True}), ("false", {"parallel_tool_calls": False})):
        for i in range(n):
            row = {"stage": "s0", "condition": cond, "i": i}
            try:
                msg, usage, dt = chat(key, msgs, tools=tools, extra=extra)
                guard.charge(usage)
                calls = msg.get("tool_calls") or []
                row.update(ok=True, n_calls=len(calls), names=[c["function"]["name"] for c in calls], latency_s=round(dt, 2),
                           completion_tokens=usage.get("completion_tokens"), prompt_tokens=usage.get("prompt_tokens"))
            except RuntimeError as exc:
                row.update(ok=False, error=str(exc)[:300])
            rows.append(row)
    return rows


def stage_s1(key: str, guard: CostGuard, n: int, workers: int = 4, arms: tuple[str, ...] = S1_ARMS) -> list[dict]:
    cells = [(a, p, s, i) for a in arms for p in S1_PROMPTS for s in S1_SCENARIOS for i in range(n)]
    random.Random(20261207).shuffle(cells)
    lock = threading.Lock()
    rows: list[dict] = []

    def one(cell):
        arm, level, sc, i = cell
        reg = scenario_registry()
        ep = run_episode(key, arm, level, sc, reg, guard)
        r = ep.record.row()
        r.update(stage="s1", i=i, correct=ep.correct, first_response_s=round(ep.first_response_s, 2),
                 total_s=round(ep.total_s, 2), final_text=ep.final_text[:600],
                 max_native_per_round=max((len([t for t in rd["tool_calls"] if t["name"] not in ("run_program", "run_plan")])
                                           for rd in ep.transcript), default=0),
                 transcript=ep.transcript)
        return r

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(one, c) for c in cells]
        try:
            for f in as_completed(futs):
                row = f.result()
                with lock:
                    rows.append(row)
        except BudgetExceeded:
            for f in futs:
                f.cancel()
            raise
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--stage", choices=("s0", "s1"), required=True)
    ap.add_argument("--n", type=int, default=None)
    ap.add_argument("--limit-usd", type=float, default=1.0)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--arms", default="".join(S1_ARMS), help="subset of arms, e.g. D")
    ap.add_argument("--tag", default="", help="suffix for the output file, e.g. rerun-D")
    a = ap.parse_args()
    key = read_key()
    guard = CostGuard(limit_usd=a.limit_usd)
    OUT.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    try:
        rows = stage_s0(key, guard, a.n or 10) if a.stage == "s0" else stage_s1(key, guard, a.n or 5, a.workers, tuple(a.arms))
    except BudgetExceeded as exc:
        print(f"ABORTED: {exc}")
    path = OUT / f"{a.stage}{'-' + a.tag if a.tag else ''}.jsonl"
    with path.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{a.stage}: {len(rows)} rows -> {path}  requests={guard.requests}  estimated_spend_usd={guard.spent:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
