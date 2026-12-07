#!/usr/bin/env python3
"""Summarise a stage's JSONL: per (arm, prompt, scenario) cell and per arm. Spread is reported, never a mean alone.

  python -m scripts.ptx_research.summarise docs/research/programmatic-tool-execution/results/s1.jsonl
"""
from __future__ import annotations

import json
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

from scripts.ptx_research.scoring import correct_revised

PRICE_IN, PRICE_OUT = 0.14e-6, 0.28e-6


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _cache(row: dict) -> tuple[int, int]:
    hit = miss = 0
    for rd in row.get("transcript") or []:
        u = rd.get("usage") or {}
        hit += int(u.get("prompt_cache_hit_tokens") or 0)
        miss += int(u.get("prompt_cache_miss_tokens") or 0)
    return hit, miss


def _fmt(xs: list[float], nd: int = 1) -> str:
    if not xs:
        return "-"
    sd = st.pstdev(xs) if len(xs) > 1 else 0.0
    return f"{st.mean(xs):.{nd}f}±{sd:.{nd}f}"


def cell(rows: list[dict]) -> dict:
    cost = [r["input_tokens"] * PRICE_IN + r["output_tokens"] * PRICE_OUT for r in rows]
    hit = sum(_cache(r)[0] for r in rows)
    miss = sum(_cache(r)[1] for r in rows)
    return {"n": len(rows), "correct": sum(1 for r in rows if r["correct"]), "ok_rev": sum(1 for r in rows if correct_revised(r)),
            "errors": sum(1 for r in rows if r.get("error")),
            "rounds": _fmt([r["rounds"] for r in rows]), "ops": _fmt([r["tool_calls"] for r in rows]),
            "progs": _fmt([r["program_calls"] for r in rows]), "maxnat": max((r.get("max_native_per_round", 0) for r in rows), default=0),
            "out_tok": _fmt([r["output_tokens"] for r in rows], 0), "cost_milli$": _fmt([c * 1000 for c in cost], 2),
            "ctx_B": _fmt([r["context_bytes"] for r in rows], 0), "raw_B": _fmt([r["raw_bytes"] for r in rows], 0),
            "redund": _fmt([r["redundant_calls"] for r in rows]), "first_s": _fmt([r["first_response_s"] for r in rows]),
            "total_s": _fmt([r["total_s"] for r in rows]), "cache_hit": f"{hit / (hit + miss):.2f}" if hit + miss else "-"}


def main(path: str) -> int:
    rows = load(Path(path))
    by: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        by[(r["arm"], r["prompt"], r["scenario"])].append(r)
    cols = ["n", "correct", "ok_rev", "errors", "rounds", "ops", "progs", "maxnat", "out_tok", "cost_milli$", "ctx_B", "raw_B", "redund",
            "first_s", "total_s", "cache_hit"]
    print("arm prompt scen | " + " ".join(f"{c:>11}" for c in cols))
    for k in sorted(by):
        c = cell(by[k])
        print(f"{k[0]:>3} {k[1]:>6} {k[2]:>4} | " + " ".join(f"{str(c[x]):>11}" for x in cols))
    print("\nper arm x prompt (all scenarios):")
    arm: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        arm[(r["arm"], r["prompt"])].append(r)
    for k in sorted(arm):
        c = cell(arm[k])
        print(f"{k[0]:>3} {k[1]:>6}      | " + " ".join(f"{str(c[x]):>11}" for x in cols))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
