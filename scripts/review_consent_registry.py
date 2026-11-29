#!/usr/bin/env python
"""Read-only audit of CONSENT_REGISTRY.json. Deletes and modifies nothing.

Usage: python scripts/review_consent_registry.py [path/to/CONSENT_REGISTRY.json]
Prints JSON (summary + one proposed status per entry) for a human to decide.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.services.consent_registry import review_existing_entries  # noqa: E402


def main() -> int:
    if len(sys.argv) > 1:
        entries = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")).get("entries") or []
    else:
        entries = None
    rows = review_existing_entries(entries)
    summary = {
        "total": len(rows),
        "by_proposed_status": dict(Counter(r["proposed_status"] for r in rows)),
        "duplicates": sum(1 for r in rows if r["duplicate_of"]),
        "suspected_truncated": sum(1 for r in rows if r["suspected_truncated"]),
    }
    print(json.dumps({"summary": summary, "entries": rows}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
