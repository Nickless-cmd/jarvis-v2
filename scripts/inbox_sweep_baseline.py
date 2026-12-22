#!/usr/bin/env python3
"""Skrivebeskyttet BASELINE over indbakkens historiske 6-timers-sweeps (``afgjort_grund LIKE 'informerende post%'``).

Måler hvor mange poster fejeren har droppet pr. kildetype og om de hører til de kildetyper der nu er beskyttet
(``db_inbox.FORPLIGTENDE_KILDETYPER``). Opsamler også svage ledetråde for en UOPFYLDT forpligtelse (aldrig leveret til et run,
intet output). Den GENÅBNER INTET og ændrer INTET; ledetrådene er et udgangspunkt for en særskilt undersøgelse pr. kildetype,
ikke en dom. Åbnes med ``mode=ro`` + ``query_only``.

    python scripts/inbox_sweep_baseline.py [--db <sti>] [--json]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

GRUND = "informerende post%"


def maal(db_path: str | Path) -> dict:
    from core.runtime.db_inbox import FORPLIGTENDE_KILDETYPER

    conn = sqlite3.connect(f"{Path(db_path).resolve().as_uri()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON")
    try:
        rows = conn.execute(
            "SELECT kildetype, COUNT(*) AS n, "
            "SUM(CASE WHEN leveret_til_run_id = '' THEN 1 ELSE 0 END) AS aldrig_leveret, "
            "SUM(CASE WHEN output_sti = '' THEN 1 ELSE 0 END) AS uden_output "
            "FROM inbox_items WHERE status = 'drop' AND afgjort_grund LIKE ? GROUP BY kildetype ORDER BY n DESC", (GRUND,)).fetchall()
    finally:
        conn.close()
    ud = [{"kildetype": r["kildetype"], "antal": r["n"], "nu_beskyttet": r["kildetype"] in FORPLIGTENDE_KILDETYPER,
           "aldrig_leveret_til_run": r["aldrig_leveret"], "uden_output": r["uden_output"]} for r in rows]
    return {
        "i_alt": sum(r["antal"] for r in ud),
        "i_nu_beskyttede_typer": sum(r["antal"] for r in ud if r["nu_beskyttet"]),
        "i_stadig_fejede_typer": sum(r["antal"] for r in ud if not r["nu_beskyttet"]),
        "pr_kildetype": ud,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.db:
        db = a.db
    else:
        from core.runtime import db_core
        db = str(db_core.DB_PATH)
    r = maal(db)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0
    print(f"historiske sweeps: {r['i_alt']} (nu beskyttede typer: {r['i_nu_beskyttede_typer']}, stadig fejede: {r['i_stadig_fejede_typer']})")
    for x in r["pr_kildetype"]:
        print(f"  {x['kildetype']:22} {x['antal']:5}  {'BESKYTTET' if x['nu_beskyttet'] else 'fejes   '}  "
              f"aldrig_leveret={x['aldrig_leveret_til_run']:<5} uden_output={x['uden_output']}")
    print("INTET er genåbnet eller ændret.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
