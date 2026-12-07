#!/usr/bin/env python3
"""Arm A baseline from the production event bus: what the model does today, and what the runtime does with it.

Run on the Jarvis host (CT105):  python scripts/ptx_research/baseline.py --days 7

Rounds are delimited by ``runtime.agentic_round_start``; ``tool.completed`` events are assigned to the latest
round start before their timestamp. Never ``content_json`` (pair-ordered, always reads "exactly one").
The eligibility column answers a separate question from the model's behaviour: of the rounds where the model
DID emit 2+ calls, how many does ``tool_concurrency`` actually run in parallel?
"""
from __future__ import annotations

import argparse
import bisect
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from core.services.tool_concurrency import _PARALLEL_SAFE

DB = Path.home() / ".jarvis-v2" / "state" / "jarvis.db"
_SINCE = "strftime('%Y-%m-%dT%H:%M:%S','now',?)"


def rounds_by_run(db: Path, days: int) -> dict[str, list[list[str]]]:
    lim = f"-{int(days)} days"
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as c:
        starts: dict[str, list[tuple[str, int]]] = defaultdict(list)
        for ts, pj in c.execute(f"select created_at,payload_json from events where "
                                f"kind='runtime.agentic_round_start' and created_at>={_SINCE}", (lim,)):
            p = json.loads(pj)
            starts[p["run_id"]].append((ts, int(p["round"])))
        tools: dict[str, list[tuple[str, str]]] = defaultdict(list)
        for ts, pj in c.execute(f"select created_at,payload_json from events where "
                                f"kind='tool.completed' and created_at>={_SINCE}", (lim,)):
            try:
                p = json.loads(pj)
            except ValueError:  # unparseable payload: no tool name, nothing to assign
                continue
            rid = p.get("run_id") or p.get("_runtime_turn_id")
            if rid and p.get("tool"):
                tools[rid].append((ts, str(p["tool"])))
    out: dict[str, list[list[str]]] = {}
    for rid, rs in starts.items():
        rs.sort()
        times = [t for t, _ in rs]
        per: dict[int, list[str]] = {n: [] for _, n in rs}
        for ts, name in tools.get(rid, []):
            i = bisect.bisect_right(times, ts) - 1
            if i >= 0:
                per[rs[i][1]].append(name)
        out[rid] = [per[n] for _, n in rs]
    return out


def summarise(runs: dict[str, list[list[str]]]) -> dict:
    sizes: Counter[int] = Counter()
    blockers: Counter[str] = Counter()
    multi = parallel = calls = 0
    tool_total: Counter[str] = Counter()
    for rounds in runs.values():
        for r in rounds:
            calls += len(r)
            tool_total.update(r)
            sizes[len(r)] += 1
            if len(r) >= 2:
                multi += 1
                bad = {n for n in r if n not in _PARALLEL_SAFE}
                if bad:
                    blockers.update(bad)
                else:
                    parallel += 1
    with_calls = sum(v for k, v in sizes.items() if k >= 1)
    return {"runs": len(runs), "rounds_with_calls": with_calls, "calls": calls,
            "rounds_2plus": multi, "rounds_2plus_parallel_eligible": parallel,
            "size_histogram": dict(sorted(sizes.items())), "blockers": blockers.most_common(10),
            "top_tools": tool_total.most_common(10)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--db", type=Path, default=DB)
    a = ap.parse_args()
    if not a.db.exists():
        print(f"no database at {a.db} — run on the Jarvis host")
        return 2
    print(json.dumps(summarise(rounds_by_run(a.db, a.days)), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
