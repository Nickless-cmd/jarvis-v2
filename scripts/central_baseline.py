"""Headless operatør-CLI: print P0.5 Centralen-baseline som JSON (read-only).

Brug: python -m scripts.central_baseline [dage] [--gem]
"""
from __future__ import annotations

import json
import sys

from core.services.central_baseline import baseline, gem_snapshot


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    gem = "--gem" in args
    rene = [a for a in args if a != "--gem"]
    try:
        dage = int(rene[0]) if rene else 1
    except ValueError:
        print("dage skal være et heltal", file=sys.stderr)
        return 2
    if gem:
        print(json.dumps(gem_snapshot(dage), ensure_ascii=False, indent=2, default=str))
        return 0
    print(json.dumps(baseline(dage), ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
