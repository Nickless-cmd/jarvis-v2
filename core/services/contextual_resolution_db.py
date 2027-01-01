"""Privat SQLite-forbindelse til ét synkront kald af chatkontrakten."""
from __future__ import annotations

import logging
import os
import sqlite3
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager

_local = threading.local()


def current_prompt() -> PromptDatabase | None:
    return getattr(_local, "prompt", None)


@contextmanager
def prompt_database() -> Iterator[PromptDatabase]:
    """Synkront og trådbundet. Hverken arbejdstråde eller indlejrede kald arver forbindelsen."""
    previous = current_prompt()
    db = PromptDatabase()
    _local.prompt = db
    try:
        yield db
    finally:
        _local.prompt = previous
        db.close()


def _identity(path: str) -> tuple[str, int, int] | None:
    try:
        info = os.stat(path)
        return path, info.st_dev, info.st_ino
    except OSError:  # uden bekræftet filidentitet må næste trin åbne på ny
        return None


class PromptDatabase:
    """Deler kun forbindelsen. Ingen resultater eller åbne transaktioner mellem trin."""

    def __init__(self) -> None:
        self._conn: sqlite3.Connection | None = None
        self._identity: tuple[str, int, int] | None = None
        self.timings: dict[str, float] = {}

    def close(self) -> None:
        conn, self._conn = self._conn, None
        self._identity = None
        if conn is not None:
            try:
                conn.close()
            except sqlite3.Error:
                logging.getLogger(__name__).warning("continuity: lukning fejlede", exc_info=True)

    def connect(self, path: str) -> sqlite3.Connection:
        identity = _identity(path)
        if self._conn is not None:
            if identity and identity == self._identity and not self._conn.in_transaction:
                return self._conn
            self.close()
        self._conn = sqlite3.connect(path, timeout=5.0)
        if identity and identity == _identity(path):
            self._identity = identity
        return self._conn


def transaction_step(
    conn: sqlite3.Connection, sql: str, prompt: PromptDatabase | None, field: str,
) -> None:
    """Skeln ventetid på skrivelåsen fra commit, også ved fejl."""
    if prompt is None:
        conn.execute(sql)
        return
    lane = "valg" if field == "selected_json" else "indsat"
    step = "laas" if sql == "BEGIN IMMEDIATE" else "commit"
    start = time.monotonic()
    try:
        conn.execute(sql)
    finally:
        prompt.timings[f"{lane}_{step}"] = round((time.monotonic() - start) * 1000, 2)
