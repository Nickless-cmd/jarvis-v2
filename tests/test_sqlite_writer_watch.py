"""Local WAL integration. Hold real locks and verify PID, attribution and privacy."""
import logging
import os
from pathlib import Path
import sqlite3
import sys
import time

import pytest

from core.runtime import db_core, sqlite_writer_watch as watch


def test_owner_excludes_waiter_reader_checkpoint_other_database():
    lines = [
        "1: POSIX ADVISORY READ 11 00:0f:44 120 120",
        "2: POSIX ADVISORY WRITE 12 00:0f:44 121 121",
        "3: POSIX ADVISORY WRITE 13 00:0f:45 120 120",
        "4: -> POSIX ADVISORY WRITE 14 00:0f:44 120 120",
        "5: POSIX ADVISORY WRITE 15 00:0e:44 120 120",
    ]
    assert watch._owner(lines, os.makedev(0, 15), 44) is None
    lines.append("6: POSIX ADVISORY WRITE 16 00:0f:44 120 121")
    assert watch._owner(lines, os.makedev(0, 15), 44) == 16


@pytest.mark.parametrize("finish", ["commit", "rollback", "context", "exception"])
def test_writer_site_tracks_only_successful_transactions(tmp_path, monkeypatch, finish):
    db = tmp_path / "sample.db"
    monkeypatch.setattr(watch, "_watch_path", str(db))
    conn = sqlite3.connect(db, factory=db_core.PooledConnection, timeout=0.01)
    conn._watch_db = str(db)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("CREATE TABLE sample (private_column TEXT)")
        assert conn._write_site is None
        with sqlite3.connect(db) as other:
            other.execute("BEGIN IMMEDIATE")
            with pytest.raises(sqlite3.OperationalError, match="locked"):
                conn.execute("UPDATE sample SET private_column='never-log'")
            assert conn._write_site is None
        other.close()
        try:
            with conn:
                conn.executemany("INSERT INTO sample VALUES (?)", [("never-log",)])
                details = watch._details(os.getpid(), time.monotonic())
                assert "test_sqlite_writer_watch.py" in details
                assert "never-log" not in details and "private_column" not in details
                assert "site=external" == watch._details(os.getpid()+12345, time.monotonic())
                if finish in ("commit", "rollback"):
                    getattr(conn, finish)()
                    assert conn._write_site is None
                if finish == "exception":
                    raise RuntimeError("forced")
        except RuntimeError as exc:
            assert finish == "exception" and str(exc) == "forced"
        assert conn._write_site is None
        assert conn.execute("SELECT COUNT(*) FROM sample").fetchone()[0] == int(finish in ("commit", "context"))
    finally:
        sqlite3.Connection.close(conn)


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="requires Linux procfs")
def test_long_wal_writer_reports_once_and_stops(tmp_path, caplog):
    db = tmp_path / "sample.db"
    conn = sqlite3.connect(db, factory=db_core.ClosingConnection)
    conn._watch_db = str(db)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE sample (private_column TEXT)")
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    stop = watch.start(db)
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("INSERT INTO sample VALUES ('not-for-logs')")
        shm = Path(str(db) + "-shm")
        assert watch._read_owner(shm) == (shm.stat().st_ino, os.getpid())
        until = time.monotonic() + 6
        while "sqlite_writer pid=" not in caplog.text and time.monotonic() < until:
            time.sleep(0.1)
        assert caplog.text.count(f"sqlite_writer pid={os.getpid()} ") == 1
        assert "test_long_wal_writer_reports_once_and_stops" in caplog.text
        assert "not-for-logs" not in caplog.text
        conn.rollback()
        assert watch._read_owner(shm) is None
    finally:
        stop()
        conn.close()
    assert watch._watch_path is None


def test_first_statement_is_inflight_not_confirmed(tmp_path, monkeypatch):
    db = tmp_path / "sample.db"
    monkeypatch.setattr(watch, "_watch_path", str(db))
    conn = sqlite3.connect(db, factory=watch.ObservedConnection)
    conn._watch_db = str(db)
    samples = []

    def sample():
        samples.append(watch._details(os.getpid(), time.monotonic()))
        return 1

    try:
        conn.execute("CREATE TABLE sample (private_column TEXT)")
        conn.create_function("sample_lock", 0, sample)
        conn.execute("INSERT INTO sample VALUES (sample_lock() || 'never-log')")
        assert "site=unknown candidates=0 inflight=" in samples[0]
        assert "test_first_statement_is_inflight_not_confirmed" in samples[0]
        assert "private_column" not in samples[0] and "never-log" not in samples[0]
    finally:
        conn.close()
