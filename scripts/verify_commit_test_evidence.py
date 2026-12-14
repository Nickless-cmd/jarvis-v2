#!/usr/bin/env python3
"""Require named test files when a commit message reports test counts."""
from __future__ import annotations

import re
import sys
from pathlib import Path

_COUNT = re.compile(r"\b\d+\s+(?:passed|tests?|grønne|gronne)\b", re.IGNORECASE)
_TEST_FILE = re.compile(
    r"(?:\btest_[\w.-]+\.py\b|\b[\w./-]+\.(?:test|spec)\.(?:[cm]?[jt]sx?)\b)",
    re.IGNORECASE,
)


def has_traceable_test_count(message: str) -> bool:
    """The file names identify what to rerun; they do not prove the count."""
    return not _COUNT.search(message) or bool(_TEST_FILE.search(message))


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("expected commit message file", file=sys.stderr)
        return 2
    message = Path(argv[1]).read_text(encoding="utf-8")
    if not has_traceable_test_count(message):
        print("Testtal i commit skal ledsages af navngivne testfiler, så kørslen kan efterprøves.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
