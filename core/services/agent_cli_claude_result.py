"""Interpret Claude terminal metadata independently of intermediate tool outcomes."""
from __future__ import annotations

from typing import Any


def terminal_failure(result: dict[str, Any]) -> str | None:
    """Return bounded terminal diagnostics, or None for a non-error result.

    Claude's result union discriminates failures by subtype as well as is_error.
    Legacy JSON results may omit subtype. Intermediate tool failures must not be
    passed here: a later successful terminal can legitimately recover them.
    """
    subtype = str(result.get("subtype") or "")
    if not result.get("is_error") and not subtype.startswith("error_"):
        return None
    errors = result.get("errors")
    if isinstance(errors, str):
        errors = [errors]
    details = [entry.strip()[:200] for entry in errors[:3]
               if isinstance(entry, str) and entry.strip()] if isinstance(errors, list) else []
    if not details:
        details = [str(result.get("result") or "uden tekst")[:200]]
    return f"{subtype or 'is_error'}: {'; '.join(details)}"[:400]
