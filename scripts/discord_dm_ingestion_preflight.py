#!/usr/bin/env python3
"""Inventory one owner-stamped DM; this command never authorizes activation."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.services.discord_dm_preflight import inspect


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--uploads', type=Path, required=True)
    parser.add_argument('--owner', required=True)
    parser.add_argument('--session', required=True)
    args = parser.parse_args()
    result = inspect(args.database, args.uploads, owner=args.owner, session=args.session)
    print(json.dumps(result, sort_keys=True))
    return 1  # No OS isolation proof exists in this implementation.


if __name__ == '__main__':
    raise SystemExit(main())
