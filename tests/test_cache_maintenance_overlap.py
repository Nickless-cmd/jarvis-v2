"""One local tick per process, with a nonwaiting WAL checkpoint."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Barrier, Event, Lock
from time import monotonic

import pytest

from core.services import cache_maintenance_daemon as maintenance


@pytest.fixture
def fresh_cache(isolated_runtime, monkeypatch):
    from core.runtime import db

    monkeypatch.setattr(maintenance, "_last_tick_at", None)
    monkeypatch.setattr(maintenance, "_last_result", {})
    with db.connect() as conn:
        db._ensure_web_cache_table(conn)
        conn.execute(
            "INSERT INTO web_cache(cache_key,query_raw,query_normalized,body,fetched_at,expires_at) "
            "VALUES ('old','x','x','x','2000-01-01','2000-01-01')"
        )
    return db


@pytest.mark.parametrize("workers", [2, 8])
def test_one_tick_wins_while_others_return_immediately(fresh_cache, monkeypatch, workers):
    entered, finish = Event(), Event()
    start = Barrier(workers)
    count_lock = Lock()
    calls = 0
    original = fresh_cache.web_cache_cleanup

    def cleanup(*, conn):
        nonlocal calls
        with count_lock:
            calls += 1
        entered.set()
        if not finish.wait(10):
            raise TimeoutError("test cleanup was not released")
        return original(conn=conn)

    monkeypatch.setattr(fresh_cache, "web_cache_cleanup", cleanup)

    def invoke():
        start.wait(timeout=10)
        return maintenance.tick_cache_maintenance_daemon()

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(invoke) for _ in range(workers)]
        try:
            assert entered.wait(5)
            completed = as_completed(futures, timeout=1.5)
            results = []
            try:
                for _ in range(workers - 1):
                    results.append(next(completed).result())
            except TimeoutError:
                pytest.fail(f"{calls} cleanup calls, {len(results)} immediate returns")
            assert results == [{"maintained": False, "reason": "already_running"}] * (workers - 1)
            assert calls == 1
            assert maintenance.get_cache_maintenance_stats() == {"last_tick_at": "", "last_result": {}}
        finally:
            finish.set()
        winners = [v for f in futures if (v := f.result(timeout=10)).get("maintained")]
    assert len(winners) == 1
    winner = winners[0]
    assert (winner["count_before"], winner["deleted"], winner["count_after"]) == (1, 1, 0)
    assert maintenance.get_cache_maintenance_stats()["last_result"] == {
        k: v for k, v in winner.items() if k != "maintained"
    }
    assert maintenance.tick_cache_maintenance_daemon() == {"maintained": False, "reason": "cadence"}
    assert calls == 1


def test_tick_guard_released_after_exception_and_cadence(fresh_cache, monkeypatch):
    class TickInterrupted(BaseException):
        pass

    def interrupt(*, conn):
        raise TickInterrupted()

    with monkeypatch.context() as local:
        local.setattr(fresh_cache, "web_cache_cleanup", interrupt)
        with pytest.raises(TickInterrupted):
            maintenance.tick_cache_maintenance_daemon()
    assert maintenance.get_cache_maintenance_stats() == {"last_tick_at": "", "last_result": {}}
    now = datetime.now(UTC)
    monkeypatch.setattr(maintenance, "_last_tick_at", now - timedelta(hours=5, minutes=59))
    assert maintenance.tick_cache_maintenance_daemon() == {"maintained": False, "reason": "cadence"}
    monkeypatch.setattr(maintenance, "_last_tick_at", now - timedelta(hours=6))
    result = maintenance.tick_cache_maintenance_daemon()
    assert result["maintained"] and result["deleted"] == 1


def test_checkpoint_while_reader_holds_old_snapshot(isolated_runtime, monkeypatch, tmp_path):
    from core.runtime import db

    path = tmp_path / "checkpoint.db"
    with (
        closing(sqlite3.connect(path, isolation_level=None)) as writer,
        closing(sqlite3.connect(path)) as reader,
    ):
        assert writer.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("PRAGMA busy_timeout=1200")
        writer.execute("CREATE TABLE sample(i INTEGER)")
        writer.execute("INSERT INTO sample VALUES (1)")
        reader.execute("BEGIN")
        assert reader.execute("SELECT i FROM sample").fetchall() == [(1,)]
        writer.execute("INSERT INTO sample VALUES (2)")
        monkeypatch.setattr(db, "connect", lambda: writer)
        started = monotonic()
        result = maintenance.checkpoint_wal()
        elapsed = monotonic() - started
        print(f"reader held {elapsed:.6f}s busy_timeout=1200ms {result}")
        assert result["busy"] == 1
        assert result["wal_frames"] > result["checkpointed"] >= 0
        assert writer.execute("PRAGMA busy_timeout").fetchone()[0] == 1200
        assert reader.execute("SELECT i FROM sample").fetchall() == [(1,)]
        assert elapsed < 0.6
        reader.rollback()
        result = maintenance.checkpoint_wal()
        print(f"reader released {result}")
        assert result == {"busy": 0, "wal_frames": 0, "checkpointed": 0}
        assert Path(str(path) + "-wal").stat().st_size == 0
        assert writer.execute("PRAGMA busy_timeout").fetchone()[0] == 1200
        assert reader.execute("SELECT i FROM sample ORDER BY i").fetchall() == [(1,), (2,)]


def test_checkpoint_error_restores_timeout(isolated_runtime, monkeypatch):
    from core.runtime import db

    with closing(sqlite3.connect(":memory:")) as writer:
        writer.execute("PRAGMA busy_timeout=317")
        monkeypatch.setattr(db, "connect", lambda: writer)
        observations = []

        def authorizer(action, one, two, database, trigger):
            if action == sqlite3.SQLITE_PRAGMA and one == "wal_checkpoint":
                observations.append(writer.execute("PRAGMA busy_timeout").fetchone()[0])
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        writer.set_authorizer(authorizer)
        result = maintenance.checkpoint_wal()
        assert "error" in result
        assert observations == [0]
        assert writer.execute("PRAGMA busy_timeout").fetchone()[0] == 317


def test_checkpoint_on_runtime_pool_restores_normal_timeout(isolated_runtime, monkeypatch, tmp_path):
    from core.runtime import db, db_core

    monkeypatch.setattr(db_core, "_POOL_DISABLED", False)
    monkeypatch.setattr(db_core, "DB_PATH", tmp_path / "pooled.db")
    with db.connect() as writer:
        assert writer.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
        timeout = writer.execute("PRAGMA busy_timeout").fetchone()[0]
        writer.execute("CREATE TABLE sample(i INTEGER)")
    with closing(sqlite3.connect(db_core.DB_PATH)) as reader:
        reader.execute("BEGIN")
        assert reader.execute("SELECT COUNT(*) FROM sample").fetchone()[0] == 0
        with db.connect() as writer:
            writer.execute("INSERT INTO sample VALUES (1)")
            writer.execute("PRAGMA busy_timeout = 973")
        try:
            started = monotonic()
            checkpoint = maintenance.checkpoint_wal()
            elapsed = monotonic() - started
            assert checkpoint["busy"] == 1
            assert db.connect() is writer
            assert writer.execute("PRAGMA busy_timeout").fetchone()[0] == 973
            assert elapsed < 0.5
            reader.rollback()
            assert maintenance.checkpoint_wal() == {"busy": 0, "wal_frames": 0, "checkpointed": 0}
            assert writer.execute("PRAGMA busy_timeout").fetchone()[0] == 973
        finally:
            writer.execute(f"PRAGMA busy_timeout = {timeout}")
