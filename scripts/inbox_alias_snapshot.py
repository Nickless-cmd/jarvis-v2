#!/usr/bin/env python3
"""Read-only snapshot/diff af de felter en alias-resolveret mutation kan ændre — til at gøre en tilbagerulning af alias-læsning ÅRLIG.

Alias-læsning kan ændre persistente afgørelser (lukning, genåbning, påmindelse, levering) på rækker under et legacy-id, selv med kanonisk
skrivning slukket; en tilbagerulning af flaget ophæver ikke dem. Der findes ingen pr.-række-log af hvilke mutationer der gik via et alias, så
snapshot ved T0 og diff ved hvert tjekpunkt er beviset for HVAD der er ændret i vinduet.

    python scripts/inbox_alias_snapshot.py --snapshot /sti/t0.json [--db <sti>]
    python scripts/inbox_alias_snapshot.py --diff /sti/t0.json [--db <sti>]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

FELTER = ("id", "bruger_id", "kildetype", "kilde_id", "status", "afgjort_at", "afgjort_grund", "kraever_handling", "paamindelser",
          "sidste_vaekning_tur", "vist_at", "leveret_til_run_id", "expires_at", "beskrivelse")


def laes(db: str) -> dict[str, dict]:
    c = sqlite3.connect(f"{Path(db).resolve().as_uri()}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA query_only = ON")
    try:
        return {str(r["id"]): {k: r[k] for k in FELTER} for r in c.execute(f"SELECT {','.join(FELTER)} FROM inbox_items")}
    finally:
        c.close()


def diff(foer: dict[str, dict], nu: dict[str, dict]) -> dict:
    return {
        "nye_raekker": sorted(k for k in nu if k not in foer),
        "forsvundne_raekker": sorted(k for k in foer if k not in nu),
        "aendrede": {k: {f: [foer[k][f], nu[k][f]] for f in FELTER if foer[k][f] != nu[k][f]} for k in nu if k in foer and foer[k] != nu[k]},
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot")
    ap.add_argument("--diff")
    ap.add_argument("--db", default="")
    a = ap.parse_args()
    db = a.db
    if not db:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from core.runtime import db_core
        db = str(db_core.DB_PATH)
    if a.snapshot:
        Path(a.snapshot).write_text(json.dumps(laes(db)))
        print(f"snapshot skrevet: {len(laes(db))} rækker")
        return 0
    if a.diff:
        d = diff(json.loads(Path(a.diff).read_text()), laes(db))
        print(json.dumps({"nye": len(d["nye_raekker"]), "forsvundne": len(d["forsvundne_raekker"]), "aendrede": len(d["aendrede"]), **d}, ensure_ascii=False, indent=1))
        return 0
    ap.error("angiv --snapshot eller --diff")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
