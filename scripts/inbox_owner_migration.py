#!/usr/bin/env python3
"""Dry-run (standard) og kontrolleret udførelse af indbakkens ejer-id-migrering. Se core/services/inbox_owner_migration.py.

    python scripts/inbox_owner_migration.py --owner <kanonisk-id>                    # dry-run, skriver intet
    python scripts/inbox_owner_migration.py --owner <kanonisk-id> --apply --digest <fra dry-run>

``--apply`` udfører præcis den plan der har den angivne digest og afbryder hvis planen er ændret.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.services import inbox_owner_migration as mig  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--owner", required=True, help="det KANONISKE bruger-id (ikke et alias)")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--digest", default="")
    ap.add_argument("--portion", type=int, default=200)
    ap.add_argument("--vis-handlinger", action="store_true", help="udskriv hver planlagt handling")
    a = ap.parse_args()
    try:
        plan = mig.planlaeg(a.owner)
    except mig.MigreringAfvist as exc:
        print(f"AFVIST: {exc}", file=sys.stderr)
        return 2
    oversigt = {k: v for k, v in plan.items() if k != "handlinger"}
    print(json.dumps(oversigt, ensure_ascii=False, indent=1))
    if a.vis_handlinger:
        for h in plan["handlinger"]:
            print(json.dumps(h, ensure_ascii=False))
    if not a.apply:
        print("\nDRY-RUN: intet er skrevet. Udfør med --apply --digest", plan["digest"])
        return 0
    if not a.digest:
        print("AFVIST: --apply kræver --digest fra dry-run", file=sys.stderr)
        return 2
    try:
        print(json.dumps(mig.anvend(a.owner, forventet_digest=a.digest, portion=a.portion), ensure_ascii=False, indent=1))
    except mig.MigreringAfvist as exc:
        print(f"AFVIST: {exc}", file=sys.stderr)
        return 2
    print("rest efter kørsel:", mig.rest(a.owner))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
