#!/usr/bin/env python3
"""Skrivebeskyttet revision af indbakkens efterslæb: HVOR langt kom hver åben post? Skriver ALDRIG.

Klasser (første der passer vinder; de er ordnet fra «tættest på afsluttet» til «aldrig set»):

  kilde_terminal_post_aaben  kilden er afsluttet/fyret/væk, men posten står åben (lukning mangler)
  behandlet_uden_afslutning  posten er claimet/admitteret/leveret til et run, men aldrig afgjort
  vist_uden_stillingtagen    vist til Jarvis (``vist_at``), men ingen afgørelse
  ikke_vist                  aldrig vist (``vist_at`` tom) — kan være filtreret, cap'et eller overset

Kilde-opslag (bevis for «kilden er terminal») findes kun for de kildetyper hvor tabellen er kendt:
``vaekning`` med ``task_id=agentwake-<kontrakt>`` (agent_wait_contracts) og ``scheduled`` (scheduled_tasks).
Alt andet får klassen ud fra posten selv, og ``kilde_bevis`` siger «ukendt» — ikke et gæt.

    python scripts/inbox_backlog_audit.py [--db STI] [--json]
"""
from __future__ import annotations

import argparse
import collections
import json
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

KLASSER = ("kilde_terminal_post_aaben", "behandlet_uden_afslutning", "vist_uden_stillingtagen", "ikke_vist")


def _tom(v: object) -> bool:
    return v is None or str(v).strip() == ""


def kilde_bevis(conn: sqlite3.Connection, post: sqlite3.Row) -> tuple[str, str]:
    """(tilstand, bevis). ``tilstand`` er 'terminal' | 'levende' | 'findes_ikke' | 'ukendt'."""
    task = str(post["task_id"] or "")
    kt = str(post["kildetype"] or "")
    try:
        if task.startswith("agentwake-"):
            r = conn.execute("SELECT status FROM agent_wait_contracts WHERE contract_id=?",
                             (task.removeprefix("agentwake-"),)).fetchone()
            if r is None:
                return "findes_ikke", "agent_wait_contracts: ingen kontrakt"
            return ("terminal" if r[0] in ("fired", "cancelled", "expired") else "levende",
                    f"agent_wait_contracts.status={r[0]}")
        if kt == "scheduled":
            r = conn.execute("SELECT status FROM scheduled_tasks WHERE task_id=? OR id=?", (task, task)).fetchone()
            if r is None:
                return "findes_ikke", "scheduled_tasks: ingen raekke"
            return ("terminal" if r[0] in ("fired", "cancelled", "done") else "levende",
                    f"scheduled_tasks.status={r[0]}")
    except sqlite3.OperationalError as exc:  # kilde-tabellen findes ikke i denne base: rapporteres som 'ukendt', aldrig som et gaet
        return "ukendt", f"opslag ikke muligt: {exc}"
    return "ukendt", "ingen kendt kilde-tabel for denne type"


def klassificer(conn: sqlite3.Connection, post: sqlite3.Row) -> dict:
    tilstand, bevis = kilde_bevis(conn, post)
    if tilstand in ("terminal", "findes_ikke"):
        klasse = "kilde_terminal_post_aaben"
    elif not _tom(post["leveret_til_run_id"]) or not _tom(post["admitted_run_id"]) or not _tom(post["claim_token"]):
        klasse = "behandlet_uden_afslutning"
    elif not _tom(post["vist_at"]):
        klasse = "vist_uden_stillingtagen"
    else:
        klasse = "ikke_vist"
    return {"id": post["id"], "kildetype": post["kildetype"], "origin": post["origin"] or "", "klasse": klasse,
            "kilde": tilstand, "kilde_bevis": bevis, "importance": post["importance"],
            "kraever_handling": bool(post["kraever_handling"]), "bloker": bool(post["bloker"]),
            "oprettet": post["created_at"]}


def revider(conn: sqlite3.Connection) -> list[dict]:
    conn.row_factory = sqlite3.Row
    return [klassificer(conn, p) for p in conn.execute(
        "SELECT * FROM inbox_items WHERE status='aaben' ORDER BY created_at")]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(Path.home() / ".jarvis-v2/state/jarvis.db"))
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    conn = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    rows = revider(conn)
    if args.json:
        json.dump(rows, sys.stdout, ensure_ascii=False, indent=1)
        return 0
    nu = datetime.now(UTC)
    tabel: dict[tuple[str, str], list[dict]] = collections.defaultdict(list)
    for r in rows:
        tabel[(r["kildetype"], r["klasse"])].append(r)
    print(f"{len(rows)} åbne poster\n")
    print(f"{'kildetype':20} {'klasse':28} {'antal':>5} {'ældste (t)':>10}  kilde-bevis")
    for (kt, kl), rs in sorted(tabel.items(), key=lambda x: (-len(x[1]), x[0])):
        aeldste = max((nu - datetime.fromisoformat(r["oprettet"].replace("Z", "+00:00"))).total_seconds() / 3600
                      for r in rs if r["oprettet"])
        beviser = collections.Counter(r["kilde_bevis"] for r in rs).most_common(1)[0][0]
        print(f"{kt:20} {kl:28} {len(rs):5} {aeldste:10.0f}  {beviser}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
