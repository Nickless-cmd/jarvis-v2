import sqlite3
from contextlib import closing, nullcontext
from datetime import UTC, datetime, timedelta

import pytest

from core.runtime import db_runtime_misc as misc

INSERT = "INSERT INTO signal_archive(source_table,signal_id,archived_at) VALUES(?,?,?)"
OLD = "2001-01-01"
NEW = "2099-01-01"


@pytest.fixture
def archive(tmp_path, monkeypatch):
    path = tmp_path / "signals.db"
    with closing(sqlite3.connect(path, timeout=0)) as main, closing(sqlite3.connect(path, timeout=0)) as peer:
        main.execute("PRAGMA journal_mode=WAL")
        misc._ensure_signal_archive_table(main)
        main.execute("CREATE TABLE unrelated(n INTEGER)")
        monkeypatch.setattr(misc, "connect", lambda: nullcontext(main))
        yield main, peer


@pytest.mark.parametrize("old", [0, 1])
def test_big_scan_allows_peer_writes(archive, old):
    main, peer = archive
    with main:
        main.executemany(INSERT, ((str(i % 8), str(i), NEW) for i in range(12000)))
        if old:
            main.execute(INSERT, ("3", "expired", OLD))
    probes = []

    def probe():
        try:
            peer.execute("INSERT INTO unrelated VALUES (1)")
            probes.append("ok")
        except sqlite3.OperationalError as exc:
            probes.append(exc.sqlite_errorname)
        finally:
            peer.rollback()
        return 0

    main.set_progress_handler(probe, 10000)
    try:
        assert misc.signal_archive_cleanup() == old
    finally:
        main.set_progress_handler(None, 0)
    assert probes and set(probes) == {"ok"}
    assert peer.execute("SELECT COUNT(*) FROM signal_archive").fetchone()[0] == 12000


def test_no_work_during_peer_write(archive):
    main, peer = archive
    peer.execute("INSERT INTO unrelated VALUES (1)")
    assert misc.signal_archive_cleanup() == 0
    assert peer.in_transaction and not main.in_transaction


def test_recheck_age_and_multiple_sources(archive):
    main, peer = archive
    recent = (datetime.now(UTC) - timedelta(days=8)).isoformat()
    with main:
        main.executemany(INSERT, [("one", "old1", OLD), ("one", "keep", OLD),
                                  ("two", "old2", OLD), ("two", "recent", recent)])
    updates = []

    def refresh(sql):
        if sql.startswith("DELETE") and not updates:
            with peer:
                updates.append(peer.execute(
                    "UPDATE signal_archive SET archived_at=? WHERE signal_id='keep'", (NEW,)
                ).rowcount)

    main.set_trace_callback(refresh)
    try:
        assert misc.signal_archive_cleanup(max_age_days=9) == 2
    finally:
        main.set_trace_callback(None)
    assert updates == [1]
    assert peer.execute("SELECT signal_id FROM signal_archive ORDER BY 1").fetchall() == [
        ("keep",), ("recent",),
    ]


def test_real_pool_many_sources_and_atomic_rollback(isolated_runtime):
    from core.runtime import db_core

    rows = [(str(i % 25), str(i), OLD) for i in range(1200)]
    with db_core.connect() as conn:
        misc._ensure_signal_archive_table(conn)
        conn.executemany(INSERT, rows)
        conn.execute(INSERT, ("5", "recent", NEW))
        conn.execute("""CREATE TEMP TRIGGER fail_one BEFORE DELETE ON signal_archive
            WHEN OLD.source_table='5' BEGIN SELECT RAISE(ABORT, 'triggered'); END""")
        conn.commit()
    with pytest.raises(sqlite3.IntegrityError, match="triggered"):
        misc.signal_archive_cleanup()
    with db_core.connect() as conn:
        conn.execute("DROP TRIGGER fail_one")
        assert conn.execute("SELECT COUNT(*) FROM signal_archive").fetchone()[0] == 1201
    assert misc.signal_archive_cleanup() == 1200
    assert misc.signal_archive_cleanup() == 0
    with db_core.connect() as conn:
        assert conn.execute("SELECT signal_id FROM signal_archive").fetchone()[0] == "recent"
