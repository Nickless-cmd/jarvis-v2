#!/usr/bin/env python3
"""Read-only feasibility check for the limited SQLite chat rekey prototype."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.services.chat_crypto_rekey_plan import plan_sqlite_rekey


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, required=True)
    parser.add_argument('--settings', type=Path, required=True)
    parser.add_argument('--users', type=Path, required=True)
    parser.add_argument('--paste-dir', type=Path, required=True)
    parser.add_argument('--backend', required=True, choices=['headless'])
    args = parser.parse_args()
    try:
        if args.db.is_symlink() or not args.db.is_file():
            raise ValueError('database unavailable')
        with sqlite3.connect(args.db.resolve().as_uri() + '?mode=ro', uri=True) as conn:
            report = plan_sqlite_rekey(conn, settings_file=args.settings, users_file=args.users,
                                      paste_dir=args.paste_dir, backend=args.backend)
    except Exception:
        # Avoid disclosing identifiers, ciphertext, paths or crypto exceptions.
        print('rekey plan unavailable or incomplete', file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
