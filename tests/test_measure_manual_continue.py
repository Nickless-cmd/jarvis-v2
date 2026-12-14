"""The measurement definition: short pure 'keep going' messages count; sentences that merely contain the word, and system wakes, do not."""
from __future__ import annotations

import sqlite3

import pytest

from scripts.measure_manual_continue import daily, is_manual_continue


@pytest.mark.parametrize("text, expected", [
    ("fortsæt", True), ("Fortsæt!", True), ("ok fortsæt", True), ("continue", True), ("kør videre", True), ("go on", True),
    ("fortsæt med det du lavede", True),
    ("fortsæt med at bygge den nye komponent og test den bagefter", False),     # long: a real instruction
    ("jeg vil gerne have det igen", False),                                      # "igen" is not "continue"
    ("[SYSTEM — opgavefortsættelse, ikke en besked fra brugeren]\nfortsæt", False),
    ("", False), ("   ", False), ("hej", False), (None, False),
])
def test_definition(text, expected):
    assert is_manual_continue(text) is expected


def test_daily_counts_per_kind_and_ignores_assistant_messages():
    c = sqlite3.connect(":memory:")
    c.execute("create table chat_sessions (session_id text, kind text)")
    c.execute("create table chat_messages (session_id text, role text, content text, created_at text)")
    c.executemany("insert into chat_sessions values (?,?)", [("a", "code"), ("b", "chat")])
    from datetime import UTC, datetime
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S")
    c.executemany("insert into chat_messages values (?,?,?,?)", [
        ("a", "user", "fortsæt", now), ("a", "user", "byg den nye flade", now), ("a", "assistant", "fortsæt", now), ("b", "user", "continue", now)])
    rows = {r["kind"]: r for r in daily(c, 2)}
    assert (rows["code"]["user_messages"], rows["code"]["manual_continue"]) == (2, 1)
    assert (rows["chat"]["user_messages"], rows["chat"]["manual_continue"]) == (1, 1)
