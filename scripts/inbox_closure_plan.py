#!/usr/bin/env python3
"""Print every open inbox row's source-specific closure assessment from a read-only DB."""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.services.inbox_closure_plan import assess_all


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--canonical-owner", default="")
    parser.add_argument("--legacy-owner", default="")
    args = parser.parse_args()
    with closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True,
                                timeout=5)) as conn:
        result = assess_all(conn, canonical_owner=args.canonical_owner,
                            legacy_owner=args.legacy_owner)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
