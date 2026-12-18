"""Headless operatør-CLI: print flade-telemetri som JSON (read-only).

Brug: python -m scripts.flade_projektion [dage]
"""
from __future__ import annotations

import json
import sys

from core.services.flade_projektion import projektion


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    try:
        dage = int(args[0]) if args else 7
    except ValueError:
        print("dage skal være et heltal", file=sys.stderr)
        return 2
    print(json.dumps(projektion(dage), ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
