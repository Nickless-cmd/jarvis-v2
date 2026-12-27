"""Group only self-contained file inspections. All normal execution gates still run.

A plain shell call is a barrier. Consecutive reads that explicitly enter the
same absolute directory can overlap: the last uses the regular shell (keeping
the final cwd), the rest use the existing single-command path. No speculative
execution, command rewriting or additional tool calls.
"""
from __future__ import annotations

from contextvars import ContextVar
import json
import logging
import re
import shlex

logger = logging.getLogger(__name__)

# The executor sets this inside the worker's own copy_context. Never trust a
# field in model-provided arguments to select the single-command path.
isolated_read: ContextVar[str | None] = ContextVar("isolated_read", default=None)

# Deliberately small grammar. No command/variable expansions, multiline input, redirects,
# background jobs, shell programs, eval, or arbitrary sed/awk expressions.
# Only grep accepts a single filename wildcard in an explicit directory or include filter.
_MAX_SHELL_READS = 3
_TOKEN = re.compile(r"""[ \t]+|&&|\||'[^'\r\n]*'|"(?:[^"\\$`\r\n]|\\[|.()sbdw+*?])*"|[A-Za-z0-9_./,:=+@%*-]+""")
_PATH = re.compile(r"[A-Za-z0-9_./+@-]+")
_FILE_GLOB = re.compile(r"[A-Za-z0-9_./+@-]+/[\w.-]*\*[\w.-]+")
_INCLUDE = re.compile(r"--include=\*\.[A-Za-z0-9_]+")
_COUNT = re.compile(r"-[0-9]{1,5}")
_RANGE = re.compile(r"[0-9]+(?:,[0-9]+)?p")
_GREP = re.compile(r"-[nrhiIFwEivclH]+|-[ABCm][0-9]{1,4}")


def _paths(args: list[str], cwd: str) -> bool:
    return bool(args) and all(
        _PATH.fullmatch(p) and not p.startswith("-") and (cwd or p.startswith("/"))
        for p in args
    )


def _reader(words: list[str], cwd: str, piped: bool) -> bool:
    if not words:
        return False
    cmd, *args = words
    if cmd == "sed":
        if len(args) < 2 or args[0] != "-n" or not _RANGE.fullmatch(args[1]):
            return False
        args = args[2:]
    elif cmd in ("head", "tail"):
        if args and _COUNT.fullmatch(args[0]):
            args = args[1:]
        elif len(args) >= 2 and args[0] == "-n" and re.fullmatch(r"[0-9]{1,5}", args[1]):
            args = args[2:]
    elif cmd == "grep":
        while args and _GREP.fullmatch(args[0]):
            if piped and "r" in args[0]:
                return False
            args = args[1:]
        if not args or args[0].startswith("-"):
            return False
        args = [p for p in args[1:] if not _INCLUDE.fullmatch(p)]
        if not piped:
            return bool(args) and all(
                _paths([p], cwd) or (
                    _FILE_GLOB.fullmatch(p) and not p.startswith("-") and (cwd or p.startswith("/"))
                ) for p in args
            )
    elif cmd == "wc":
        if args and args[0] in ("-c", "-l", "-w"):
            args = args[1:]
    elif cmd != "cat":
        return False
    return not args if piped else _paths(args, cwd)


def read_directory(command: str) -> str | None:
    """Empty string means absolute operands only. None means exclusive."""
    if not isinstance(command, str) or not command or len(command) > 4096:
        return None
    pos = 0
    tokens = []
    for m in _TOKEN.finditer(command):
        if m.start() != pos:
            return None
        pos = m.end()
        if not m[0].isspace():
            if ("*" in m[0] and m[0][0] not in "'\"" and not _FILE_GLOB.fullmatch(m[0])
                    and not _INCLUDE.fullmatch(m[0])):
                return None
            if m.start() and command[m.start() - 1] not in " \t":
                return None
            tokens.append(m[0])
    if pos != len(command) or not tokens:
        return None
    cwd = ""
    if tokens[0] == "cd":
        if len(tokens) < 4 or tokens[2] != "&&":
            return None
        cwd = tokens[1]
        if not cwd.startswith("/") or not _PATH.fullmatch(cwd):
            return None
        tokens = tokens[3:]
    words: list[str] = []
    piped = found = False
    for tok in [*tokens, "&&"]:
        if tok not in ("&&", "|"):
            words.append(shlex.split(tok)[0])
            continue
        if not piped and tok == "&&" and words[:1] == ["echo"]:
            if len(words) != 2 or words[1].startswith("-"):
                return None
        elif _reader(words, cwd, piped):
            found = True
        else:
            return None
        words = []
        piped = tok == "|"
    return cwd if found else None


def _directory(call: dict) -> str | None:
    from core.tools.kaldt_vaerktoej import pak_ud
    fn = call["function"]
    args = fn.get("arguments", {})
    if isinstance(args, str):
        args = json.loads(args)
    if not isinstance(args, dict):
        return None
    name, args = pak_ud(fn["name"], args)
    if name != "bash" or args.get("cwd"):
        return None
    return read_directory(args.get("command", ""))


def group_shell_reads(calls: list[dict], groups: list[list[int]], session_id: str) -> list[list[int]]:
    """Coalesce adjacent eligible singletons, keeping all other barriers."""
    if len(groups) < 2 or not session_id:
        return groups
    try:
        from core.services import operator_channel
        dirs = [_directory(calls[g[0]]) if len(g) == 1 else None for g in groups]
        if sum(d is not None for d in dirs) < 2 or operator_channel.is_open(session_id):
            return groups
        result: list[list[int]] = []
        previous = None
        for group, directory in zip(groups, dirs):
            if directory is not None and directory == previous and len(result[-1]) < _MAX_SHELL_READS:
                result[-1].extend(group)
            else:
                result.append(group.copy())
            previous = directory
        return result
    except Exception as exc:
        logger.warning("Bash read grouping unavailable (%s), using original order", type(exc).__name__)
        return groups


def checked_groups(groups: list[list[int]], kinds: dict[int, str],
                   payloads: dict[int, dict], session_id: str):
    """Validate prepared commands, including calls unpacked by the dispatcher."""
    for group in groups:
        active = [payloads[i] for i in group if kinds.get(i) == "run"]
        if len(active) > 1 and any(p["name"] == "bash" for p in active):
            try:
                from core.services import operator_channel
                dirs = [read_directory(p["arguments"].get("command"))
                        for p in active if p["name"] == "bash" and not p["arguments"].get("cwd")
                        and p["arguments"].get("_runtime_session_id", session_id) == session_id]
                if (len(active) > _MAX_SHELL_READS or len(dirs) != len(active) or None in dirs or len(set(dirs)) != 1
                        or not session_id or operator_channel.is_open(session_id)):
                    yield from ([i] for i in group)
                    continue
            except Exception as exc:
                logger.warning("Bash recheck failed (%s), running sequentially", type(exc).__name__)
                yield from ([i] for i in group)
                continue
        yield group
