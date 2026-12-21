#!/usr/bin/env python3
"""Bind legacy baggrundsrutiner til deres ejers eksakte session.

Dry-run som standard. Brug ``--apply`` for at skrive.

    python scripts/repair_routine_booking.py --owner <canonical-id> \
        --origin-session <session-id> --routine <routine-id> [--routine ...] --apply
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner", required=True, help="kanonisk user_id")
    parser.add_argument("--origin-session", default="", help="ejerens session-id (kræves uden --dedicated)")
    parser.add_argument("--routine", action="append", default=[], help="routine_id (kan gentages)")
    parser.add_argument("--wake-allowed", action="store_true", default=True)
    parser.add_argument("--no-wake", dest="wake_allowed", action="store_false")
    parser.add_argument("--apply", action="store_true", help="skriv ændringen (default: dry-run)")
    parser.add_argument(
        "--dedicated", action="store_true",
        help="flyt en allerede booket rutine til sin egen session (routine-<id>)",
    )
    args = parser.parse_args()

    from core.services.routine_booking_repair import (
        rebind_routine_to_dedicated_home,
        repair_routine_home,
    )

    if not args.routine:
        print("ingen --routine angivet", file=sys.stderr)
        return 2
    results = []
    for routine_id in args.routine:
        try:
            if args.dedicated:
                result = rebind_routine_to_dedicated_home(
                    routine_id, owner_user_id=args.owner, apply=args.apply,
                )
            else:
                result = repair_routine_home(
                    routine_id,
                    owner_user_id=args.owner,
                    origin_session_id=args.origin_session,
                    wake_allowed=args.wake_allowed,
                    apply=args.apply,
                )
        except Exception as exc:  # synlig fejl pr. rutine, fortsæt de øvrige
            result = {"status": "error", "routine_id": routine_id,
                      "reason": f"{type(exc).__name__}: {exc}"}
        results.append(result)
        print(json.dumps(result, ensure_ascii=False))
    ok_statuses = {"dry_run", "repaired", "rebound", "already_bound"}
    return 0 if all(r.get("status") in ok_statuses for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
