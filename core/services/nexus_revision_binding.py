"""Fælles revisions-binding for Nexus exec- og test-operationer.

Én kilde til hvad et job er bundet til: commit, tree og om træet var rent.
Både ``exec.start`` (workeren på Nexus) og ``test.run`` (CT105) verificerer mod
de samme tre felter og afviser med de samme reason-koder, så jobbene på hver
side af SSH-kablet kan sammenlignes — eller afvises — mod samme forventede
snapshot.
"""
from __future__ import annotations

import re
from typing import Any

_SHA_RE = re.compile(r"^[0-9a-f]{7,64}$")


class BindingError(Exception):
    """Revisions-bindingen afviste kaldet (samme koder i exec og test)."""

    def __init__(self, code: str, reason: str = "") -> None:
        super().__init__(f"{code}: {reason}" if reason else code)
        self.code = code
        self.reason = reason


def parse_expected(params: dict[str, Any]) -> dict[str, Any]:
    """Læs og validér expected_commit/expected_tree/require_clean_tree fra params."""
    expected_commit = str(params.get("expected_commit") or "").strip()
    expected_tree = str(params.get("expected_tree") or "").strip()
    if expected_commit and not _SHA_RE.fullmatch(expected_commit):
        raise BindingError("INVALID_PARAMS", "expected_commit skal være 7-64 hex-tegn")
    if expected_tree and not _SHA_RE.fullmatch(expected_tree):
        raise BindingError("INVALID_PARAMS", "expected_tree skal være 7-64 hex-tegn")
    raw_clean = params.get("require_clean_tree")
    if raw_clean is not None and not isinstance(raw_clean, bool):
        raise BindingError("INVALID_PARAMS", "require_clean_tree skal være true/false")
    return {
        "expected_commit": expected_commit or None,
        "expected_tree": expected_tree or None,
        "require_clean_tree": bool(raw_clean),
    }


def _matches(actual: str, expected: str) -> bool:
    return actual == expected or (bool(actual) and actual.startswith(expected))


def verify(expected: dict[str, Any], *, revision: str | None, tree: str | None,
           dirty: bool) -> None:
    """Afvis når det faktiske snapshot ikke matcher det forventede."""
    exp_commit = expected.get("expected_commit")
    if exp_commit and not _matches(revision or "", exp_commit):
        raise BindingError(
            "REVISION_MISMATCH",
            f"forventet commit {exp_commit}, faktisk {revision or 'ukendt'}",
        )
    exp_tree = expected.get("expected_tree")
    if exp_tree and not _matches(tree or "", exp_tree):
        raise BindingError(
            "TREE_MISMATCH",
            f"forventet tree {exp_tree}, faktisk {tree or 'ukendt'}",
        )
    if expected.get("require_clean_tree") and dirty:
        raise BindingError("DIRTY_TREE", "træet har lokale ændringer; krævet rent")
