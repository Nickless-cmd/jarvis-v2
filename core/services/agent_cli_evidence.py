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
    if any(name in _TEST_COMMANDS for name in basenames):
        return False
    if "-i" in tokens or "--in-place" in tokens:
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
