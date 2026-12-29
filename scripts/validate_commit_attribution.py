#!/usr/bin/env python3
"""Validate commit attribution for commit-msg and pre-push hooks."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core.services.commit_attribution import (  # noqa: E402
    CommitAttribution,
    validate_commit_message,
    validate_trailers,
)


@dataclass(frozen=True)
class MergeCorrection:
    """Reviewed metadata for one immutable, already published merge."""
    parents: str
    fields: CommitAttribution
    evidence: str


# Owner-approved interactive merges. The four manual IDs identify the
# retrospective registrations, not runtime executions. PR 43 supplied its IDs.
MERGE_CORRECTIONS = {
    "085778ab159e076d09ffe84ba4c07bc806d0f12e": MergeCorrection(
        "eac7ce549e3eaeaa01d88c8367efe3cbb076fef8 7b09febdfb9da338485f7363f0a1dad843a5d087",
        CommitAttribution("muse", "agent", "muse-pr43-merge-20261226", "muse-main-20261226", "interactive", "bjorn"),
        "PR 43 / original merge body and approval dated 2026-12-26 21:27 CET",
    ),
    "473f6a1a50cdf0af3d11e70fc020077c357d3079": MergeCorrection(
        "500d4510cb839e476ef14acf48847c50b59f8dd0 87cb3017aaad5bf41a106c40c0f3c3ae90bf2cbf",
        CommitAttribution("muse", "agent", "manual-20261229T141625Z-a6db2c06", "none", "interactive", "bjorn"),
        "PR 58 / nxm_a5549b94b44c40af8cbe",
    ),
    "a34f8f9dd177cf7578ae3b42051def7106827aa8": MergeCorrection(
        "ac8afec462e1315de30b32bf4f5f6d0f6da14d95 63a7bcad7c733d526a7e59972615c376cfa57874",
        CommitAttribution("muse", "agent", "manual-20261229T141625Z-12f72907", "none", "interactive", "bjorn"),
        "PR 63 / nxm_9ec235516cda4cf7ae61",
    ),
    "fdeb38ec8da20ef61131a15379ad3369d4ae43cd": MergeCorrection(
        "c54e6676953727bc0c28e00aec496100e2ada15b daef5de0b03d2ad933b5d32f928b54c36edd911f",
        CommitAttribution("muse", "agent", "manual-20261229T141625Z-bb2b3577", "none", "interactive", "bjorn"),
        "PR 64 / nxm_3a201e1af6b84a4eae14",
    ),
    "6a7e00f7daa90b6e3790e2a44223b45002b39980": MergeCorrection(
        "732d7fd5b184bb3599bbbca518ce99d2a24bf142 8fa69f0a1b492711c8b5d6ff14c119cc6a414df2",
        CommitAttribution("jarvis", "agent", "manual-20261229T141625Z-751a4ea0", "none", "interactive", "bjorn"),
        "PR 68 / nxm_1e315352c36c46c09412 and nxm_7e974ad837e74e038f7a",
    ),
    "d1fac36346a9626e23d0a584a3e942942c2bfd3d": MergeCorrection(  # pragma: allowlist secret
        "53750b33100baf746fe90f3a2447d129a61118c2 f4b3ecc281327d81869cd38d731d3c66b9681b6c",
        CommitAttribution("jarvis", "agent", "manual-20261229T195209Z-1b350568", "none", "interactive", "bjorn"),
        "PR 74 / nxm_e4f96a2861cd4c15945d",
    ),
    "e207985c96d9bc955d7da1eee5c57d7b6538ebb9": MergeCorrection(  # pragma: allowlist secret
        "d1fac36346a9626e23d0a584a3e942942c2bfd3d 227367d71d3c6bcb57a417f8dd5d5bfd28d5cbe4",
        CommitAttribution("jarvis", "agent", "manual-20261229T195209Z-d9521258", "none", "interactive", "bjorn"),
        "PR 75 / https://github.com/Nickless-cmd/jarvis-v2/pull/75",
    ),
}


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        timeout=20,
    )


def validate_message_file(path: Path) -> tuple[str, ...]:
    """Validate one COMMIT_EDITMSG-style file."""

    try:
        message = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        return (f"cannot read commit message {path}: {exc}",)
    return validate_commit_message(message)


def _rev_list(repo: Path, revision: str) -> tuple[str, ...]:
    result = _git(repo, "rev-list", "--reverse", revision)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "git rev-list failed").strip()
        raise ValueError(detail)
    return tuple(line for line in result.stdout.splitlines() if line)


def _default_branch_ref(root: Path) -> str:
    """The remote's default branch ref, or empty when there is none."""
    ref = _git(root, "symbolic-ref", "refs/remotes/origin/HEAD").stdout.strip()
    if not ref:
        for candidate in ("refs/remotes/origin/main", "refs/remotes/origin/master"):
            if _git(root, "rev-parse", "--verify", candidate).returncode == 0:
                ref = candidate
                break
    return ref


def _published_before(root: Path, from_ref: str, to_ref: str) -> set[str]:
    """Commits already on the default branch before this push.

    Når to_ref selv ligger på default-grenen (CI kører efter at pushet er
    landet), er hele rækken ny for fjernen — så er kun historikken op til
    from_ref fritaget. Ellers (en feature-branch) er alt der allerede står på
    default-grenen accepteret og valideres ikke igen.
    """
    ref = _default_branch_ref(root)
    if not ref:
        return set()
    on_default = _git(root, "merge-base", "--is-ancestor", to_ref, ref)
    if on_default.returncode == 0:
        return set(_rev_list(root, from_ref)) if from_ref else set()
    return set(_rev_list(root, ref))


def commits_in_enforced_range(
    repo: Path,
    baseline: str,
    from_ref: str,
    to_ref: str,
) -> tuple[str, ...]:
    """Return pushed commits that are also newer than the activation baseline.

    En merge af main trækker allerede publicerede main-commits ind i
    ``from_ref..to_ref``. De er ikke nye for fjernen og valideres ikke igen —
    ellers ville en feature-branch der fletter main fejle på historik der
    allerede er accepteret på main.
    """

    root = Path(repo).resolve()
    ancestor = _git(root, "merge-base", "--is-ancestor", baseline, to_ref)
    if ancestor.returncode != 0:
        raise ValueError(
            f"commit attribution baseline {baseline[:12]} is not an ancestor of {to_ref}"
        )
    after_baseline = _rev_list(root, f"{baseline}..{to_ref}")
    published = _published_before(root, from_ref, to_ref)
    if not from_ref:
        return tuple(commit for commit in after_baseline if commit not in published)
    pushed = set(_rev_list(root, f"{from_ref}..{to_ref}"))
    return tuple(
        commit for commit in after_baseline
        if commit in pushed and commit not in published
    )


def validate_range(
    repo: Path,
    commits: Sequence[str],
) -> dict[str, tuple[str, ...]]:
    """Return validation failures keyed by commit hash."""

    failures: dict[str, tuple[str, ...]] = {}
    for commit in commits:
        shown = _git(Path(repo), "--no-replace-objects", "show", "-s", "--format=%B", commit)
        if shown.returncode != 0:
            failures[commit] = (
                (shown.stderr or shown.stdout or "cannot read commit").strip(),
            )
            continue
        errors = validate_commit_message(shown.stdout)
        correction = MERGE_CORRECTIONS.get(commit)
        if errors and correction and correction.evidence.strip():
            parents = _git(Path(repo), "--no-replace-objects", "show", "-s", "--format=%P", commit)
            if parents.returncode == 0 and parents.stdout.strip() == correction.parents:
                errors = validate_trailers(correction.fields.as_trailers())
                if not errors:
                    print(f"commit attribution: retrospective record {commit} ({correction.evidence})")
        if errors:
            failures[commit] = errors
    return failures


def _print_failures(failures: dict[str, tuple[str, ...]]) -> None:
    for commit, errors in failures.items():
        print(f"commit attribution failed for {commit}:", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)


def _pre_push(repo: Path) -> int:
    baseline_path = repo / ".commit-attribution-baseline"
    if not baseline_path.is_file():
        print("commit attribution: audit mode (no baseline)")
        return 0
    baseline = baseline_path.read_text(encoding="utf-8").strip()
    if not baseline:
        print("commit attribution: baseline file is empty", file=sys.stderr)
        return 1
    from_ref = os.environ.get("PRE_COMMIT_FROM_REF", "").strip()
    to_ref = os.environ.get("PRE_COMMIT_TO_REF", "").strip()
    if not to_ref:
        local_branch = os.environ.get("PRE_COMMIT_LOCAL_BRANCH", "").strip()
        to_ref = local_branch or "HEAD"
    try:
        commits = commits_in_enforced_range(repo, baseline, from_ref, to_ref)
        failures = validate_range(repo, commits)
    except (OSError, ValueError) as exc:
        print(f"commit attribution: {exc}", file=sys.stderr)
        return 1
    if failures:
        _print_failures(failures)
        return 1
    print(f"commit attribution: validated {len(commits)} pushed commit(s)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--message-file", type=Path)
    mode.add_argument("--pre-push", action="store_true")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    if args.message_file is not None:
        errors = validate_message_file(args.message_file)
        if errors:
            _print_failures({"COMMIT_EDITMSG": errors})
            return 1
        return 0
    return _pre_push(args.repo.resolve())


if __name__ == "__main__":
    raise SystemExit(main())
