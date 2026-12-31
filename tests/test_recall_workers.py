"""One real SQLite connection per independent source, scoped to one live build."""
import contextvars
import sqlite3
import threading
from collections import defaultdict

import pytest

from core.runtime import db_core
from core.services import recall
from core.services.prompt_sections import central_prompt_recall as central


@pytest.fixture
def world(isolated_runtime, monkeypatch):
    monkeypatch.setattr(recall, "recall_enabled", lambda: True)
    monkeypatch.setattr(recall, "require_private_scope", lambda sid: "owner")
    monkeypatch.setattr("core.services.recall_observability.emit_recall_outcome", lambda **kw: None)
    proof = [8, "owner", 1]
    monkeypatch.setattr(central, "_binding", lambda sid: tuple(proof))
    monkeypatch.setattr(recall, "_default_sources_for_query", lambda q: ["workspace", "brain"])
    with db_core.connect() as db:
        db.execute("CREATE TABLE prompt_fixture(value TEXT)")
        db.execute("INSERT INTO prompt_fixture VALUES ('havn')")
    seen = defaultdict(list)
    marker = contextvars.ContextVar("test_marker", default="unexpected")

    def source(name, score):
        def read(query, limit):
            conn = db_core.connect()
            seen[name].append((threading.current_thread(), conn, marker.get()))
            value = conn.execute("SELECT value FROM prompt_fixture").fetchone()[0]
            return [dict(source=name, score=score, text=f"{value} {name}", ref=name)]
        return read

    monkeypatch.setitem(recall.SOURCE_FUNCS, "workspace", source("workspace", 1.0))
    monkeypatch.setitem(recall.SOURCE_FUNCS, "brain", source("brain", .93))

    def lookup(label):
        token = marker.set(label)
        try:
            return central.lookup("havn", limit=5, session_id="s")
        finally:
            marker.reset(token)

    yield seen, proof, lookup
    for items in seen.values():
        for worker, conn, _ in items:
            worker.join(timeout=2)
            assert not worker.is_alive()
            with pytest.raises(sqlite3.ProgrammingError, match="closed"):
                _ = conn.in_transaction


def test_repeated_sources_see_commits_and_fresh_context_without_reopening_schema(world):
    seen, proof, lookup = world
    with central.assembly("havn", "s", 8):
        first = lookup("bundle")
        assert {r["text"] for r in first["results"]} == {"havn workspace", "havn brain"}
        with db_core.connect() as db:
            db.execute("UPDATE prompt_fixture SET value='havn ny'")
        second = lookup("chat")
        assert {r["text"] for r in second["results"]} == {"havn ny workspace", "havn ny brain"}
        assert lookup("code") == second
        for items in seen.values():
            assert [v[2] for v in items] == ["bundle", "chat", "code"]
            assert len({v[1] for v in items}) == 1
        assert seen["workspace"][0][1] is not seen["brain"][0][1]
    with central.assembly("havn", "s", 8):
        assert lookup("next") == second
        for items in seen.values():
            assert items[0][1] is not items[-1][1]


@pytest.mark.parametrize("change", ["binding", "disabled", "query", "failed", "transaction"])
def test_cannot_borrow_previous_connection(world, monkeypatch, change):
    seen, proof, lookup = world
    original = recall.SOURCE_FUNCS["brain"]

    def reader(q, k):
        rows = original(q, k)
        if len(seen["brain"]) == 1:
            if change == "failed":
                raise RuntimeError("unavailable")
            if change == "transaction":
                db_core.connect().execute("UPDATE prompt_fixture SET value='uncommitted'")
        return rows

    monkeypatch.setitem(recall.SOURCE_FUNCS, "brain", reader)
    with central.assembly("havn", "s", 8):
        lookup("bundle")
        if change == "binding":
            proof[2] += 1
        if change == "disabled":
            monkeypatch.setenv("JARVIS_CENTRAL_RECALL_WORKERS", "0")
        if change == "query":
            central.lookup("other", limit=5, session_id="s")
        else:
            assert "havn brain" in lookup("chat")["text"]
        assert seen["brain"][0][1] is not seen["brain"][1][1]


def test_deadline_retires_late_reader_without_stalling_next_lookup(world, monkeypatch):
    seen, proof, lookup = world
    entered, finish = threading.Event(), threading.Event()
    real = recall.recall
    read = recall.SOURCE_FUNCS["brain"]

    def blocking(q, k):
        result = read(q, k)
        if not entered.is_set():
            entered.set()
            finish.wait(5)
        return result

    monkeypatch.setitem(recall.SOURCE_FUNCS, "brain", blocking)
    monkeypatch.setattr(recall, "recall", lambda *a, **k: real(*a, deadline_s=.3, **k))
    try:
        with central.assembly("havn", "s", 8):
            assert lookup("first")["delivery_status"] == "partial"
            assert entered.is_set()
            assert lookup("second")["delivery_status"] == "delivered"
            assert seen["brain"][0][1] is not seen["brain"][1][1]
    finally:
        finish.set()


def test_unconsumed_cursor_does_not_pin_old_wal_snapshot(world, monkeypatch):
    seen, proof, lookup = world
    with db_core.connect() as db:
        assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        db.execute("INSERT INTO prompt_fixture VALUES ('second')")
    cursors = []
    read = recall.SOURCE_FUNCS["brain"]

    def reader(q, k):
        result = read(q, k)
        if not cursors:
            conn = db_core.connect()
            cursor = conn.execute("SELECT value FROM prompt_fixture ORDER BY rowid")
            assert cursor.fetchone()[0] == "havn" and not conn.in_transaction
            cursors.append(cursor)
        return result

    monkeypatch.setitem(recall.SOURCE_FUNCS, "brain", reader)
    with central.assembly("havn", "s", 8):
        assert lookup("bundle")["delivery_status"] == "delivered" and cursors
        with db_core.connect() as db:
            db.execute("UPDATE prompt_fixture SET value='new'")
        assert "new brain" in lookup("chat")["text"]
        assert seen["brain"][0][1] is not seen["brain"][1][1]


def test_same_prefix_uses_declared_source_order_independent_of_completion(world, monkeypatch):
    _, _, lookup = world
    original = recall.wait
    prefix = "havn " * 18
    reverse = [False]

    def ordered_wait(fs, timeout):
        done, pending = original(fs, timeout=timeout)
        assert not pending
        return sorted(done, key=lambda future: list(fs).index(future), reverse=reverse[0]), pending

    def source(name, score):
        return lambda q, limit: [dict(source=name, text=prefix+name, ref=name, score=score)]

    monkeypatch.setattr(recall, "wait", ordered_wait)
    monkeypatch.setitem(recall.SOURCE_FUNCS, "workspace", source("workspace", 1.0))
    monkeypatch.setitem(recall.SOURCE_FUNCS, "brain", source("brain", .93))
    for enabled in ("0", "1"):
        monkeypatch.setenv("JARVIS_CENTRAL_RECALL_WORKERS", enabled)
        with central.assembly("havn", "s", 8):
            reverse[0] = False
            first = lookup("bundle")
            assert [r["source"] for r in first["results"]] == ["workspace"]
            reverse[0] = True
            assert lookup("chat") == first
