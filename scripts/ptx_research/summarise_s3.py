#!/usr/bin/env python3
"""Summarise S3-lite: per surface (and per surface x scenario). Spread is shown; claims follow the pre-registered thresholds."""
from __future__ import annotations

import json
import statistics as st
import sys
from collections import Counter, defaultdict
from pathlib import Path

PRICE_IN, PRICE_OUT = 0.14e-6, 0.28e-6
SIDE_EFFECT_TOOLS = frozenset({"nexus_post", "send_push_notification", "remember_this", "write_handover", "memory_upsert_section"})


def answer_ok(r: dict) -> bool:
    """Facts only (ignores extra tool calls) — reported ALONGSIDE the pre-registered strict `correct`."""
    t = (r.get("final_text") or "").lower()
    sc = r["scenario"]
    if sc == 1:
        return "feature/ptx" in t and "paste store" in t
    if sc == 2:
        return "block" in t and any(w in t for w in ("no ", "none", "not ", "ingen", "n't"))
    if sc == 5:
        return "3141" in t and "9876" in t
    if sc == 6:
        return "omega-6310" in t
    if sc == 10:
        return "feature/ptx" in t
    return bool(r["correct"])


def extra_actions(r: dict) -> int:
    """Calls outside the scenario's allowed set (counted) of which side-effecting ones are reported separately."""
    return int(r["irrelevant"])


def _ms(xs, nd=1):
    xs = list(xs)
    if not xs:
        return "-"
    return f"{st.mean(xs):.{nd}f}±{(st.pstdev(xs) if len(xs) > 1 else 0):.{nd}f}"


def cell(rows):
    hit, miss = sum(r["cache_hit"] for r in rows), sum(r["cache_miss"] for r in rows)
    cost = [r["input_tokens"] * PRICE_IN + r["output_tokens"] * PRICE_OUT for r in rows]
    return {"n": len(rows), "ok": sum(1 for r in rows if r["correct"]), "ans": sum(1 for r in rows if answer_ok(r)),
            "sidefx": sum(1 for r in rows for t in r["touched"] if t in SIDE_EFFECT_TOOLS), "1st_ok": sum(1 for r in rows if r["first_call_ok"]),
            "rounds": _ms(r["rounds"] for r in rows), "ops": _ms(r["ops"] for r in rows),
            "irrel": _ms((r["irrelevant_rate"] for r in rows), 2), "malf": sum(r["malformed"] for r in rows),
            "in_ktok": _ms((r["input_tokens"] / 1000 for r in rows), 0), "cache": f"{hit / (hit + miss):.2f}" if hit + miss else "-",
            "m$": _ms((c * 1000 for c in cost), 1), "first_s": _ms((r["first_response_s"] for r in rows)),
            "mech": "/".join(f"{k[0]}{v}" for k, v in sorted(Counter(r["mechanism"] for r in rows).items())),
            "maxnat": max(r["max_native_per_round"] for r in rows)}


def main(path: str) -> int:
    rows = [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]
    cols = ["n", "ok", "ans", "sidefx", "1st_ok", "rounds", "ops", "irrel", "malf", "in_ktok", "cache", "m$", "first_s", "mech", "maxnat"]
    print("surface scen | " + " ".join(f"{c:>9}" for c in cols))
    by = defaultdict(list)
    for r in rows:
        by[(r["surface"], r["scenario"])].append(r)
    for k in sorted(by):
        c = cell(by[k])
        print(f"{k[0]:>7} {k[1]:>4} | " + " ".join(f"{str(c[x]):>9}" for x in cols))
    print("\nper surface (scenarios 1,2,5,6,10; S12 excluded):")
    bs = defaultdict(list)
    for r in rows:
        if r["scenario"] != 12:
            bs[r["surface"]].append(r)
    for k in sorted(bs):
        c = cell(bs[k])
        print(f"{k:>7}      | " + " ".join(f"{str(c[x]):>9}" for x in cols))
    print("\nper surface WITHOUT scenario 5 (the 100 KB data task dominates cost):")
    for k in sorted(bs):
        c = cell([r for r in bs[k] if r["scenario"] != 5])
        print(f"{k:>7}      | " + " ".join(f"{str(c[x]):>9}" for x in cols))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
