"""Exercise retention while a second client needs SQLite's single WAL writer."""

import sqlite3
from contextlib import closing

import pytest

from core.services.events_retention import prune_table_by_age


def prune(**kwargs):
    return prune_table_by_age("samples", "stamp", max_age_days=14, **kwargs)


@pytest.fixture
def clients(tmp_path, monkeypatch):
    from core.runtime import db

    path = tmp_path / "retention.db"
    with closing(sqlite3.connect(path, timeout=0)) as main, closing(sqlite3.connect(path, timeout=0)) as peer:
        assert main.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
        main.executescript("""
            CREATE TABLE samples(id INTEGER PRIMARY KEY, stamp TEXT);
            CREATE TABLE unrelated(n INTEGER);
        """)
        monkeypatch.setattr(db, "connect", lambda: main)
        yield main, peer


@pytest.mark.parametrize("expired", [False, True])
def test_long_search_does_not_reserve_writer(clients, expired):
    main, peer = clients
    with main:
        main.executemany("INSERT INTO samples(stamp) VALUES (?)", [("2099",)] * 10000)
        if expired:
            main.execute("INSERT INTO samples(stamp) VALUES ('2000')")

    # Probe every long scan, including a possible second scan inside DELETE.
    # No sleep or thread scheduling. Each callback uses a separate connection.
    attempts = []

    def progress():
        try:
            peer.execute("INSERT INTO unrelated VALUES (1)")
            attempts.append("ok")
        except sqlite3.OperationalError as exc:
            attempts.append(exc.sqlite_errorname)
        finally:
            peer.rollback()
        return 0

    main.set_progress_handler(progress, 10000)
    try:
        result = prune()
    finally:
        main.set_progress_handler(None, 0)
    assert attempts and set(attempts) == {"ok"}
    assert result == {"deleted": int(expired), "table": "samples", "retention_days": 14}
    assert peer.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 10000


def test_no_work_during_another_write_is_success(clients):
    main, peer = clients
    main.execute("CREATE INDEX age ON samples(stamp)")
    peer.execute("INSERT INTO unrelated VALUES (1)")
    assert prune() == {"table": "samples", "retention_days": 14, "deleted": 0}
    assert peer.in_transaction


def test_recheck_age_when_peer_refreshes_candidate(clients):
    main, peer = clients
    with main:
        main.executemany("INSERT INTO samples(stamp) VALUES (?)", [("2000",), ("2001",)])
    updates = []

    def refresh(sql):
        if sql.startswith("DELETE") and not updates:
            with peer:
                updates.append(peer.execute("UPDATE samples SET stamp='2099' WHERE id=1").rowcount)

    main.set_trace_callback(refresh)
    result = prune()
    assert updates == [1]
    assert result["deleted"] == 1
    assert peer.execute("SELECT * FROM samples").fetchall() == [(1, "2099")]


def test_batch_order_cap_and_commit_boundaries(clients):
    main, peer = clients
    with main:
        main.executemany("INSERT INTO samples(stamp) VALUES (?)", [("2001",)] * 5200 + [("1999",), (None,)])
    statements = []
    main.set_trace_callback(statements.append)
    result = prune(batch_size=5000, max_delete=5200)
    assert result["deleted"] == 5200
    assert statements.count("COMMIT") == 2
    assert peer.execute("SELECT * FROM samples ORDER BY id").fetchall() == [(5201, "1999"), (5202, None)]


def test_error_mid_batch_rolls_back_previous_chunks(clients):
    main, peer = clients
    with main:
        main.executemany("INSERT INTO samples(stamp) VALUES (?)", [("2001",)] * 1100)
        main.execute("""
            CREATE TRIGGER stop_delete BEFORE DELETE ON samples WHEN OLD.id = 1050
            BEGIN SELECT RAISE(ABORT, 'stop'); END
        """)
    result = prune(batch_size=1000)
    assert result["deleted"] == 1000 and result["error"] == "stop"
    assert peer.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 100

    # A single batch spans several SQL statements. Fail after at least
    # one chunk, and keep the committed result from the first invocation.
    with main:
        main.executemany("INSERT INTO samples(id,stamp) VALUES (?,?)", [(i, "2001") for i in range(1, 1001)])
    result = prune(batch_size=1100)
    assert result["deleted"] == 0 and result["error"] == "stop"
    assert peer.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 1100


@pytest.mark.parametrize("size", [0, -1])
def test_invalid_batch_cannot_remove_unbounded_rows(clients, size):
    main, peer = clients
    with main:
        main.execute("INSERT INTO samples(stamp) VALUES ('2001')")
    assert prune(batch_size=size)["deleted"] == 0
    assert peer.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 1
