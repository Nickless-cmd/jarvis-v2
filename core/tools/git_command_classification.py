"""Argument-aware classification of read-only Git commands.

Git subcommand names are not capabilities: ``branch``, ``tag``, ``remote``,
``stash``, and ``reflog`` each contain both queries and mutations.  This module
keeps that distinction out of the already oversized general tool module.
"""

from __future__ import annotations

import shlex


# Backwards-compatible export for callers that imported the old private
# constant.  Complex nouns are intentionally absent: they require arguments.
_READ_ONLY_GIT_SUBCOMMANDS = frozenset({
    "status", "log", "diff", "show", "rev-parse", "blame", "shortlog",
    "describe", "ls-files", "ls-tree", "cat-file", "for-each-ref",
    "count-objects", "check-ignore", "ls-remote",
})

_GLOBAL_OPTIONS_WITH_VALUE = frozenset({
    "-C", "-c", "--git-dir", "--work-tree", "--namespace",
    "--super-prefix", "--config-env",
})
_GLOBAL_FLAG_OPTIONS = frozenset({
    "--bare", "--no-pager", "--paginate", "--literal-pathspecs",
    "--no-replace-objects", "--no-lazy-fetch", "--no-optional-locks",
})

_BRANCH_READ_FLAGS = frozenset({
    "-a", "--all", "-r", "--remotes", "-v", "-vv", "--verbose",
    "--list", "--show-current",
})
_TAG_READ_FLAGS = frozenset({
    "-l", "--list", "--contains", "--no-contains", "--points-at",
    "--merged", "--no-merged", "--sort", "--format", "--column",
    "--ignore-case",
})


def _subcommand_tokens(command: str) -> tuple[str, list[str]] | None:
    if any(operator in command for operator in ("&&", "||", ";", "|")):
        return None
    try:
        tokens = shlex.split(command)
    except ValueError:  # unparseable quoting cannot be proven a safe read
        return None
    if not tokens or tokens[0].lower() != "git":
        return None
    index = 1
    while index < len(tokens) and tokens[index].startswith("-"):
        option = tokens[index]
        option_name = option.split("=", 1)[0]
        if option_name in _GLOBAL_OPTIONS_WITH_VALUE:
            index += 1 if "=" in option else 2
            continue
        if option in _GLOBAL_FLAG_OPTIONS:
            index += 1
            continue
        break
    if index >= len(tokens):
        return None
    return tokens[index].lower(), tokens[index + 1 :]


def _options_are_read_only(args: list[str], allowed: frozenset[str]) -> bool:
    """Accept flags in ``allowed`` and values attached to/after those flags."""
    index = 0
    saw_list_mode = False
    while index < len(args):
        arg = args[index]
        option = arg.split("=", 1)[0]
        if option.startswith("-n") and option != "-n" and option[2:].isdigit():
            index += 1
            continue
        if option not in allowed:
            # Positional filters are safe only after an explicit list mode.
            if not arg.startswith("-") and saw_list_mode:
                index += 1
                continue
            return False
        if option in {"-l", "--list"}:
            saw_list_mode = True
        if "=" not in arg and option in {
            "--contains", "--no-contains", "--points-at", "--merged",
            "--no-merged", "--sort", "--format", "--column",
        } and index + 1 < len(args):
            index += 2
        else:
            index += 1
    return True


def is_read_only_git_command(command: str) -> bool:
    """Return whether one shell-free Git invocation is semantically read-only."""
    parsed = _subcommand_tokens(command)
    if parsed is None:
        return False
    subcommand, args = parsed
    if subcommand in _READ_ONLY_GIT_SUBCOMMANDS:
        return True
    if subcommand == "branch":
        return not args or _options_are_read_only(args, _BRANCH_READ_FLAGS)
    if subcommand == "tag":
        return not args or _options_are_read_only(args, _TAG_READ_FLAGS)
    if subcommand == "stash":
        return bool(args) and args[0] in {"list", "show"}
    if subcommand == "remote":
        return not args or args[0] in {"-v", "--verbose", "show", "get-url"}
    if subcommand == "reflog":
        return not args or args[0] in {"show", "exists"}
    return False
