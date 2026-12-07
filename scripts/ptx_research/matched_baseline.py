#!/usr/bin/env python3
"""Matched baseline for tool calls ORDERED per round (before the executor's cap), by deploy era — stdlib only.

Source: journal lines `agentic-tools-execute-start run_id=… round=N tool_count=K names=[…]` (K = the model's full order for the round, logged before the
executor slices to the cap). Run on the Jarvis host:

  journalctl -u jarvis-api -u jarvis-runtime --since "-9 days" --no-pager -o short-iso --grep agentic-tools-execute-start \
    | python3 matched_baseline.py

Why this exists (GPT review 7/12): "Bjørn observes more calls/round after a01f539bb — do not claim causality before a pre-truncation matched baseline."
Design: an ERA is a deploy interval; each era's clock window is compared with the SAME clock window on each of the preceding 7 days (the noise floor,
which also absorbs the day/night mix of autonomous work). Lanes are split by run_id prefix (visible-… interactive, autonomous-… runtime) because their
task mix differs. A difference is only called "outside the noise" if it lies beyond the min–max of the 7 baseline days.
"""
from __future__ import annotations

import ast
import re
import statistics as st
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

LINE = re.compile(r"^(\S+)\s+\S+\s+(\S+?)\[\d+\]:.*agentic-tools-execute-start run_id=(\S+) round=(\d+) tool_count=(\d+) names=(\[.*\])\s*$")

# Deploy times on CT105, 2026-12-07 (UTC; CET = UTC+1). Source: the idle-guarded deploy logs of this session.
DEPLOYS = [
    ("T1", "2026-12-07T16:35:55+00:00", "9a421453b rule 14 rewritten: all calls you can already write, 3-8 (up to 12)"),
    ("T2", "2026-12-07T16:52:11+00:00", "629bf25d4 'no upper limit' + bash->bash merge advice"),
    ("T3", "2026-12-07T16:59:33+00:00", "9f22f8eeb compact chat rule gets the same 'no upper limit'"),
    ("T4", "2026-12-07T19:39:29+00:00", "a01f539bb limit derived from the executor; rule 17 no longer fires on pure lookups"),
    ("T5", "2026-12-07T19:52:06+00:00", "c88d44a12 nameless call gets a terminal result"),
    # NOT mine — first restart after Jarvis' own 5f52a31ad (committed 20:05 CET): removes the output word cap from the prompt
    # ("<=25 words between tool calls, <=100 in the final answer"). Restarts of jarvis-api that day (CET): 17:35 17:40 17:52 17:59 18:09 18:17
    # 18:31 18:38 18:49 19:00 19:16 19:22 20:19 20:39 20:52 — Jarvis' own Fase 4 budget deploys are in there too.
    ("T6", "2026-12-07T19:19:56+00:00", "5f52a31ad (Jarvis) word cap removed from the prompt; c40a92058 batch-truncation instrumentation"),
]


def parse(lines) -> list[dict]:
    out = []
    for ln in lines:
        m = LINE.match(ln.strip())
        if not m:
            continue
        ts, unit, run, rnd, k, names = m.groups()
        try:
            t = datetime.fromisoformat(ts).astimezone(timezone.utc)
            nm = ast.literal_eval(names)
        except (ValueError, SyntaxError):  # a truncated or garbled line carries no usable round
            continue
        lane = "visible" if run.startswith("visible-") else ("autonomous" if run.startswith("autonomous-") else "other")
        out.append({"t": t, "unit": unit, "run": run, "round": int(rnd), "k": int(k), "names": nm, "lane": lane})
    return out


def stats(rows: list[dict]) -> dict:
    if not rows:
        return {"n": 0}
    ks = [r["k"] for r in rows]
    n = len(ks)
    by_run: dict[str, list[int]] = defaultdict(list)
    for r in rows:
        by_run[r["run"]].append(r["k"])
    run_means = [st.mean(v) for v in by_run.values()]
    return {"n": n, "runs": len(by_run), "run_mean": round(st.mean(run_means), 3), "mean": round(st.mean(ks), 3), "ge2": round(sum(1 for k in ks if k >= 2) / n, 3),
            "ge4": round(sum(1 for k in ks if k >= 4) / n, 3), "gt5": round(sum(1 for k in ks if k > 5) / n, 4),
            "bash_only": round(sum(1 for r in rows if r["names"] and set(r["names"]) <= {"bash"}) / n, 3)}


def in_window(rows, start: datetime, end: datetime, lane: str | None = None):
    return [r for r in rows if start <= r["t"] < end and (lane is None or r["lane"] == lane)]


def era_vs_baseline(rows, start: datetime, end: datetime, lane: str | None, days: int = 7, min_n: int = 30) -> dict:
    """Era window vs the same clock window on each of the `days` preceding days."""
    era = stats(in_window(rows, start, end, lane))
    base = []
    for d in range(1, days + 1):
        s, e = start - timedelta(days=d), end - timedelta(days=d)
        b = stats(in_window(rows, s, e, lane))
        if b["n"] >= min_n:
            base.append(b)
    out = {"era": era, "baseline_days": len(base)}
    for key in ("mean", "ge2", "ge4", "gt5"):
        vals = [b[key] for b in base]
        out[key] = {"era": era.get(key), "base_mean": round(st.mean(vals), 4) if vals else None,
                    "base_min": min(vals) if vals else None, "base_max": max(vals) if vals else None,
                    "outside_noise": (era.get(key) is not None and bool(vals) and (era[key] > max(vals) or era[key] < min(vals)))}
    return out


def main() -> int:
    rows = parse(sys.stdin)
    if not rows:
        print("no parsable lines")
        return 2
    now = max(r["t"] for r in rows) + timedelta(seconds=1)
    t = {k: datetime.fromisoformat(v) for k, v, _ in DEPLOYS}
    eras = [("E1 prompt-batching era (T1-T4): 'no upper limit' wording live", t["T1"], t["T4"]),
            ("E2 derived-limit + soft rule 17 era (T4-now)", t["T4"], now),
            ("E1a T1-T2 (rule 14 only)", t["T1"], t["T2"]), ("E1b T2-T3 (+no limit +bash chain)", t["T2"], t["T3"]),
            ("E1c T3-T6 (+compact chat; word cap still in the prompt)", t["T3"], t["T6"]),
            ("E1d T6-T4 (word cap REMOVED by Jarvis' 5f52a31ad; my 'no limit' wording still live)", t["T6"], t["T4"])]
    first = min(r["t"] for r in rows)
    print(f"journal rows: {len(rows)}  span: {first:%Y-%m-%d %H:%M}Z .. {now:%Y-%m-%d %H:%M}Z")
    for k, v, why in DEPLOYS:
        print(f"  {k} {v[:19]}Z  {why}")
    for label, s, e in eras:
        print(f"\n== {label}   [{s:%m-%d %H:%M}Z .. {e:%m-%d %H:%M}Z]")
        for lane in (None, "visible", "autonomous"):
            r = era_vs_baseline(rows, s, e, lane)
            nm = lane or "all"
            if r["era"]["n"] == 0:
                print(f"  {nm:10} no rounds")
                continue
            parts = []
            for key in ("mean", "ge2", "ge4", "gt5"):
                x = r[key]
                parts.append(f"{key}={x['era']} (base {x['base_min']}..{x['base_max']}{' OUTSIDE' if x['outside_noise'] else ''})")
            print(f"  {nm:10} n={r['era']['n']:5} runs={r['era']['runs']:3} base_days={r['baseline_days']}  " + "  ".join(parts)
                  + f"  | per-run mean={r['era']['run_mean']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
