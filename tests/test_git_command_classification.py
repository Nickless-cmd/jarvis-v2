"""Semantic read-only classification of Git invocations.

The regression this guards: ``branch`` used to sit in a prefix-based
read-only list, so ``git branch -f main <commit>`` was classified as
read-only and reached the shell gate as a harmless read.  Classification is
now decided from the arguments, not from the subcommand name alone.
"""

from __future__ import annotations

import pytest

from core.tools.git_command_classification import is_read_only_git_command


@pytest.mark.parametrize(
    "command",
    [
        "git branch -f main abc123",
        "git branch --force main abc123",
        "git branch -D main",
        "git branch -m main old",
        "git tag -f v1 abc123",
        "git tag -d v1",
        "git stash drop",
        "git remote add x url",
        "git remote set-url origin url",
        "git reflog expire --all",
        "git push origin main",
        "git merge --ff-only side",
    ],
)
def test_mutating_commands_are_not_read_only(command: str) -> None:
    assert is_read_only_git_command(command) is False


@pytest.mark.parametrize(
    "command",
    [
        "git status",
        "git log --oneline -5",
        "git diff",
        "git show HEAD",
        "git rev-parse HEAD",
        "git branch",
        "git branch -a",
        "git branch --list",
        "git tag",
        "git tag -l",
        "git stash list",
        "git remote",
        "git remote -v",
        "git remote show origin",
        "git reflog",
        "git reflog show",
        "git ls-remote origin",
    ],
)
def test_pure_reads_are_read_only(command: str) -> None:
    assert is_read_only_git_command(command) is True


@pytest.mark.parametrize(
    "command",
    ["", "   ", "git", "not-a-git-command", "git branch -f"],
)
def test_unknown_or_incomplete_invocations_fail_closed(command: str) -> None:
    """Anything unparseable must not be treated as a safe read."""
    assert is_read_only_git_command(command) is False
