"""The next database reader should not pay for a full GC after thread exit."""
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from core.runtime import db_core as db


@pytest.fixture
def pool(tmp_path, monkeypatch):
    db.close_pooled_connection()
    monkeypatch.setattr(db, "_pool_births", {})
    monkeypatch.setattr(db, "_POOL_DISABLED", False)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "pool.db")
    monkeypatch.setattr(db, "_DB_WAL_INITIALIZED", False)
    collections = []
    monkeypatch.setattr(db, "_gc", SimpleNamespace(collect=lambda: collections.append(1)))
    with db.connect() as conn:
        conn.execute("CREATE TABLE sample (n INTEGER)")
    try:
        yield conn, collections
    finally:
        db.close_pooled_connection()


def test_exiting_thread_releases_uncommitted_write_even_with_live_reference(pool):
    parent, collections = pool
    retained = []

    def writer():
        conn = db.connect()
        with conn:
            conn.execute("INSERT INTO sample VALUES (1)")
        conn.execute("INSERT INTO sample VALUES (2)")
        retained.append(conn)

    t = threading.Thread(target=writer)
    t.start()
    t.join(5)
    assert not t.is_alive() and len(retained) == 1
    parent.execute("PRAGMA busy_timeout = 100")
    with parent:
        parent.execute("INSERT INTO sample VALUES (3)")
    assert [r[0] for r in parent.execute("SELECT n FROM sample ORDER BY n")] == [1, 3]
    assert db._sweep_orphaned_pool_connections()["closed"] == 1
    assert collections == []
    assert db.connect() is parent


def test_new_reader_skips_process_gc_and_preserves_a_live_worker(pool):
    parent, collections = pool

    def use():
        with db.connect() as conn:
            conn.execute("SELECT * FROM sample").fetchall()
        return conn

    with ThreadPoolExecutor(1) as live:
        worker = live.submit(use).result(timeout=5)
        with ThreadPoolExecutor(1) as short:
            other = short.submit(use).result(timeout=5)
            assert worker is not other
        assert db.pool_connection_stats()["orphaned_count"] == 1
        db.close_pooled_connection()
        assert use() is not parent
        assert db.pool_connection_stats()["orphaned_count"] == 0
        assert live.submit(use).result(timeout=5) is worker
    assert collections == []


def test_an_unconfirmed_orphan_keeps_the_full_collection_fallback(pool):
    parent, collections = pool
    db._pool_births[-1] = {"thread_name": "unknown"}
    assert db._sweep_orphaned_pool_connections()["closed"] == 1
    assert collections == [1]
    assert db.connect() is parent


def test_explicit_close_does_not_close_the_replacement_early(pool):
    _, collections = pool

    def twice():
        db.connect()
        db.close_pooled_connection()
        with db.connect() as conn:
            conn.execute("INSERT INTO sample VALUES (7)")
        return conn is db.connect()
    with ThreadPoolExecutor(1) as pool1:
        assert pool1.submit(twice).result(timeout=5)
    assert db._sweep_orphaned_pool_connections()["closed"] == 1
    assert collections == []


def test_foreign_finalization_cannot_close_a_live_connection(pool):
    parent, collections = pool
    record = {"closed_on_exit": False}

    def foreign_teardown():
        guard = db._CloseOnThreadExit(parent, record)
        del guard

    with ThreadPoolExecutor(1) as other:
        other.submit(foreign_teardown).result(timeout=5)
    assert not record["closed_on_exit"]
    assert db.connect() is parent
    assert parent.execute("SELECT COUNT(*) FROM sample").fetchone()[0] == 0
    assert collections == []
