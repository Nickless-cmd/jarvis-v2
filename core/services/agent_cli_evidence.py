"""Konservativ klassifikation af shell-kommandoer i CLI-evidenssporet."""

from __future__ import annotations

import logging
import os
import shlex

logger = logging.getLogger(__name__)


_TEST_COMMANDS = frozenset({
    "pytest", "py.test", "unittest", "tox", "nox",
})
_WRITE_COMMANDS = frozenset({
    "chmod", "chown", "cp", "install", "mkdir", "mv", "rm", "rmdir",
    "tee", "touch", "truncate",
})
_READ_COMMANDS = frozenset({
    "cat", "file", "find", "grep", "head", "ls", "rg", "stat", "tail", "wc",
})
_SHELLS = frozenset({"bash", "dash", "sh", "zsh"})
_OPERATORS = frozenset({"|", "||", "&", "&&", ";", "(", ")"})


def _tokens(command: str) -> list[str]:
    lexer = shlex.shlex(command, posix=True, punctuation_chars="|&;()<>")
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        return list(lexer)
    except ValueError as exc:  # ubalanceret citering i shell-kommando — klassificeres konservativt som ukendt
        logger.debug("agent_cli_evidence: kunne ikke tokenisere shell-kommando: %s", exc)
        return []


def _command_starts(tokens: list[str]) -> list[int]:
    starts: list[int] = []
    at_start = True
    for index, token in enumerate(tokens):
        if token in _OPERATORS:
            at_start = True
        elif token.startswith(">"):
            at_start = False
        elif at_start:
            starts.append(index)
            at_start = False
    return starts


def command_reads_files(command: str) -> bool:
    """Returnér kun sand for kendte, read-only filkommandoer.

    Ukendte eller syntaktisk tvetydige shell-programmer tæller ikke. Enhver
    kendt skriveoperation diskvalificerer hele kommandolinjen, også når en
    tidligere pipeline-del læser en fil.
    """
    tokens = _tokens(command.strip())
    if not tokens:
        return False

    basenames = [os.path.basename(token) for token in tokens]
    if any(token.startswith(">") for token in tokens):
        return False
    if any(name in _WRITE_COMMANDS for name in basenames):
        return False
    # Semantisk: kun en testkørsel som kommandostart diskvalificerer. «grep pytest
    # fil» læser en fil; ordet «pytest» som argument er ikke en testkørsel.
    if command_runs_tests(command):
        return False
    # ``-i`` er kun en skrivning for sed (in-place); ``grep -i`` er
    # case-insensitiv søgning og må ikke diskvalificere en ren læsning.
    if any(os.path.basename(tokens[i]) == "sed" for i in _command_starts(tokens)) and (
        "--in-place" in tokens or any(t.startswith("-i") for t in tokens)
    ):
        return False
    if any(token in {"-delete", "-exec", "-execdir", "-ok", "-okdir"} for token in tokens):
        return False

    # Codex pakker typisk payloaden som ``/bin/bash -lc '…'``. Klassificér
    # payloaden rekursivt; selve shell-wrapperen er ikke læse-evidens.
    first = os.path.basename(tokens[0])
    if first in _SHELLS:
        for index, token in enumerate(tokens[1:], start=1):
            if token.startswith("-") and "c" in token and index + 1 < len(tokens):
                return command_reads_files(tokens[index + 1])
        return False

    for index in _command_starts(tokens):
        name = os.path.basename(tokens[index])
        if name in _READ_COMMANDS:
            return True
        if name == "sed":
            segment = tokens[index + 1:]
            operator_index = next(
                (i for i, token in enumerate(segment) if token in _OPERATORS),
                len(segment),
            )
            segment = segment[:operator_index]
            if "-n" in segment or "--quiet" in segment or "--silent" in segment:
                return True
    return False


# ---------------------------------------------------------------------------
# Semantisk klassifikation af et værktøjskald (ikke substring på navnet).
#
# Evidens kræver at vi ved HVAD kaldet gjorde. Et værktøjsnavn der blot
# *indeholder* «cat» eller «ls» er ikke en læsning, og «echo pytest» er ikke en
# testkørsel. Navne matches derfor EKSAKT mod kendte lister, og shell-kommandoer
# parses til kommandostart. Alt andet er ``unknown`` og bliver ved med at være det.
# ---------------------------------------------------------------------------

#: Native læseværktøjer, matchet eksakt (case-insensitivt) -> kanonisk operation.
#: Claude: Read/Grep/Glob/LS/NotebookRead. AGY: navnene står i ``init.tools``
#: i den ægte capture. Webværktøjer (search_web, read_url_content, WebFetch)
#: er bevidst IKKE med: de læser ikke kilde i worktreen.
_NATIVE_OPERATIONS = {
    "read": "read", "cat": "read", "notebookread": "read", "view_file": "read",
    "grep": "search", "glob": "search", "ls": "search",
    "grep_search": "search", "find_by_name": "search", "list_dir": "search",
}
#: Værktøjer der kører en shell-kommando i ``input.command``.
_SHELL_TOOLS = frozenset({
    "bash", "run_command", "command_execution", "shell", "exec_command",
})
_PATH_KEYS = (
    "file_path", "path", "AbsolutePath", "TargetFile", "SearchPath",
    "DirectoryPath", "pattern", "Pattern", "Query", "SearchDirectory",
)
_RUNNER_WRAPPERS = frozenset({"uv", "poetry", "pipenv", "conda", "env", "time", "nice"})
_TEST_PREFIXES = (
    ("npm", "test"), ("npm", "run", "test"), ("yarn", "test"), ("pnpm", "test"),
    ("cargo", "test"), ("go", "test"), ("make", "test"),
)


def _segment(tokens: list[str], start: int) -> list[str]:
    seg: list[str] = []
    for token in tokens[start:]:
        if token in _OPERATORS:
            break
        seg.append(token)
    return seg


def _is_assignment(token: str) -> bool:
    head, eq, _ = token.partition("=")
    return bool(eq) and head.replace("_", "a").isalnum() and not head[:1].isdigit()


def _segment_runs_tests(seg: list[str]) -> bool:
    seg = [t for t in seg]
    while seg and _is_assignment(seg[0]):
        seg = seg[1:]
    if not seg:
        return False
    name = os.path.basename(seg[0])
    if name in _TEST_COMMANDS:
        return True
    if name.startswith("python") and "-m" in seg:
        i = seg.index("-m")
        if i + 1 < len(seg) and seg[i + 1] in {"pytest", "unittest"}:
            return True
    if any(tuple(seg[: len(p)]) == p for p in _TEST_PREFIXES):
        return True
    if name in _RUNNER_WRAPPERS:
        return any(os.path.basename(t) in _TEST_COMMANDS for t in seg[1:]) or (
            "-m" in seg and seg[seg.index("-m") + 1:][:1] in (["pytest"], ["unittest"])
        )
    return False


def command_runs_tests(command: str) -> bool:
    """Sand kun når en testkørsel står som et KOMMANDOSTART i kommandolinjen.

    ``echo pytest``, ``grep pytest x`` og ``cat test_pytest.py`` kører ikke
    tests. Skrivninger i samme linje ændrer ikke at testen blev kørt (det er
    derfor dette er adskilt fra ``command_reads_files``).
    """
    tokens = _tokens(command.strip())
    if not tokens:
        return False
    if os.path.basename(tokens[0]) in _SHELLS:
        for index, token in enumerate(tokens[1:], start=1):
            if token.startswith("-") and "c" in token and index + 1 < len(tokens):
                return command_runs_tests(tokens[index + 1])
        return False
    return any(_segment_runs_tests(_segment(tokens, i)) for i in _command_starts(tokens))


def _has_write(command: str) -> bool:
    tokens = _tokens(command.strip())
    if any(t.startswith(">") or t == "<<" for t in tokens):
        return True
    if any(os.path.basename(t) in _WRITE_COMMANDS for t in tokens):
        return True
    if os.path.basename(tokens[0]) in _SHELLS if tokens else False:
        for index, token in enumerate(tokens[1:], start=1):
            if token.startswith("-") and "c" in token and index + 1 < len(tokens):
                return _has_write(tokens[index + 1])
    for i in _command_starts(tokens):
        if os.path.basename(tokens[i]) == "sed" and (
            "--in-place" in tokens or any(t.startswith("-i") for t in _segment(tokens, i))
        ):
            return True
    return any(t in {"-delete", "-exec", "-execdir", "-ok", "-okdir"} for t in tokens)


def classify_command(command: str) -> str:
    """``read`` | ``test`` | ``write`` | ``mixed`` | ``other`` for en shell-kommando."""
    if not str(command or "").strip():
        return "other"
    if _has_write(command):
        return "write"
    tester = command_runs_tests(command)
    laeser = command_reads_files(command)
    if tester and _reads_besides_tests(command):
        return "mixed"
    if tester:
        return "test"
    return "read" if laeser else "other"


def _reads_besides_tests(command: str) -> bool:
    tokens = _tokens(command.strip())
    if tokens and os.path.basename(tokens[0]) in _SHELLS:
        for index, token in enumerate(tokens[1:], start=1):
            if token.startswith("-") and "c" in token and index + 1 < len(tokens):
                return _reads_besides_tests(tokens[index + 1])
    return any(
        os.path.basename(tokens[i]) in _READ_COMMANDS for i in _command_starts(tokens)
    )


def classify_tool_call(name: str, tool_input: object) -> dict[str, str]:
    """Kanonisk operation for et native værktøjskald.

    Returnerer ``operation`` (read | search | test | write | other | unknown),
    ``provenance`` (native_tool | shell_command | none) og ``classified_by``.
    Et ukendt værktøjsnavn giver ``unknown`` — aldrig en gættet læsning.
    """
    native = str(name or "").strip().lower()
    if native in _NATIVE_OPERATIONS:
        return {"operation": _NATIVE_OPERATIONS[native], "provenance": "native_tool",
                "classified_by": "tool_name"}
    if native in _SHELL_TOOLS:
        ind = tool_input if isinstance(tool_input, dict) else {}
        op = classify_command(str(ind.get("command") or ""))
        if op == "mixed":
            op = "other"
        return {"operation": op, "provenance": "shell_command",
                "classified_by": "command_parse"}
    return {"operation": "unknown", "provenance": "none", "classified_by": "none"}


def tool_path(tool_input: object) -> str:
    ind = tool_input if isinstance(tool_input, dict) else {}
    for key in _PATH_KEYS:
        if ind.get(key):
            return str(ind[key]).strip()
    return str(ind.get("command") or "").strip()


def tool_line_range(tool_input: object) -> list[int] | None:
    """Linjeområde som værktøjet selv angav (strukturerede felter), ellers ``None``."""
    ind = tool_input if isinstance(tool_input, dict) else {}

    def _int(*keys: str) -> int | None:
        for k in keys:
            v = ind.get(k)
            if isinstance(v, int) and not isinstance(v, bool):
                return v
        return None

    start = _int("StartLine", "start_line")
    end = _int("EndLine", "end_line")
    if start is not None and end is not None:
        return [start, end]
    offset, limit = _int("offset"), _int("limit")
    if offset is not None and limit is not None:
        return [offset, offset + limit - 1]
    return None
