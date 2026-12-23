#!/usr/bin/env python3
"""Dry-run, apply eller rollback af chat_sessions.owner_user_id-migrationen."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from core.services.chat_session_owner_migration import apply, classify, rollback


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--dry-run", action="store_true")
    modes.add_argument("--apply", action="store_true")
    modes.add_argument("--rollback", default="")
    args = parser.parse_args(argv)

    if args.dry_run:
        plan = classify()
        summary = {
            "total": plan["total"],
            "would_update": len(plan["moves"]),
            "skips": plan["skips"],
            "database_rows_changed": 0,
        }
    elif args.apply:
        result = apply()
        summary = {
            "updated": result["updated"],
            "by_owner": result["by_owner"],
            "already_applied": result["already_applied"],
            "report": result["report"],
        }
    else:
        result = rollback(args.rollback)
        summary = {"restored": result["restored"], "report": result["report"]}
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
