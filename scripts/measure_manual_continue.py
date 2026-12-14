#!/usr/bin/env python3
"""Manual "continue" messages per day — the owner typing "fortsæt" to restart work that stopped (spec part F, before/after).

Read-only. Run on the Jarvis host:  python3 scripts/measure_manual_continue.py --days 14 [--since 2026-12-08T15:00]

Definition (stricter than `in_flight_runs.classify_resume_intent`, whose word list matches substrings such as "igen" and would count
ordinary sentences): a USER message, at most 40 characters after whitespace normalisation, that is nothing but a request to keep going —
it contains one of CONTINUE_WORDS and no more than six words. Runtime-written wake messages ("[SYSTEM …") are never counted.
The denominator is all user messages of the day, so a day with more conversation does not look worse.
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

DB = Path.home() / ".jarvis-v2" / "state" / "jarvis.db"
CONTINUE_WORDS = ("fortsæt", "fortsaet", "forsæt", "continue", "go on", "kør videre", "kor videre", "videre", "carry on", "keep going")
MAX_CHARS = 40
MAX_WORDS = 6
_STRIP = re.compile(r"[^\w\sæøåÆØÅ]+")


def is_manual_continue(text: str) -> bool:
    raw = " ".join(str(text or "").split())
    if not raw or raw.startswith("[SYSTEM") or len(raw) > MAX_CHARS:
        return False
    norm = _STRIP.sub("", raw.lower()).strip()
    if not norm or len(norm.split()) > MAX_WORDS:
        return False
    return any(w in norm for w in CONTINUE_WORDS)


def daily(conn: sqlite3.Connection, days: int, since: str = "") -> list[dict]:
    lim = f"-{int(days)} days"
    rows = conn.execute(
        "select substr(m.created_at,1,10), s.kind, m.content from chat_messages m join chat_sessions s on s.session_id = m.session_id "
        "where m.role = 'user' and m.created_at >= strftime('%Y-%m-%dT%H:%M:%S','now',?)" + (" and m.created_at >= ?" if since else ""),
        (lim, since) if since else (lim,),
    )
    per: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    for day, kind, content in rows:
        key = (day, str(kind or "?"))
        per[key][0] += 1
        if is_manual_continue(content if isinstance(content, str) else ""):
            per[key][1] += 1
    return [{"day": d, "kind": k, "user_messages": a, "manual_continue": b, "share": round(b / a, 4) if a else 0.0}
            for (d, k), (a, b) in sorted(per.items())]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--since", default="", help="ISO timestamp: count only messages from then on (e.g. the deploy time)")
    ap.add_argument("--db", type=Path, default=DB)
    a = ap.parse_args()
    if not a.db.exists():
        print(f"no database at {a.db} — run on the Jarvis host", file=sys.stderr)
        return 2
    with sqlite3.connect(f"file:{a.db}?mode=ro", uri=True) as conn:
        rows = daily(conn, a.days, a.since)
    print(f"{'day':12}{'kind':8}{'user msgs':>10}{'manual continue':>17}{'share':>8}")
    for r in rows:
        print(f"{r['day']:12}{r['kind']:8}{r['user_messages']:10d}{r['manual_continue']:17d}{r['share']:8.3f}")
    code = [r for r in rows if r["kind"] == "code"]
    if code:
        n, c = sum(r["user_messages"] for r in code), sum(r["manual_continue"] for r in code)
        print(f"\ncode sessions, whole window: {c} manual continue of {n} user messages ({100 * c / n:.1f} %)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
