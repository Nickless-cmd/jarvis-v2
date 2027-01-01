"""Short-lived prompt workers should not put full GC on the next reader."""
import threading

import pytest

from core.runtime import db_core
from core.services import prompt_section_stale_cache as sections
from core.services import semantic_vector_index as vectors


@pytest.fixture
def worker_db(monkeypatch, tmp_path):
    db_core.close_pooled_connection()
    monkeypatch.setattr(db_core, "_pool_births", {})
    monkeypatch.setattr(db_core, "DB_PATH", tmp_path / "prompt.db")
    monkeypatch.setattr(db_core, "_POOL_DISABLED", False)
    with db_core.connect() as conn:
        conn.execute("CREATE TABLE sample (body TEXT)")
        conn.execute("INSERT INTO sample VALUES ('new')")
    try:
        yield conn
    finally:
        db_core.close_pooled_connection()


def _read(workers):
    workers.append(threading.current_thread())
    with db_core.connect() as conn:
        return conn.execute("SELECT body FROM sample").fetchone()[0]


def _finished(workers, started, parent):
    assert started.wait(5)
    child, = workers
    assert child is not threading.current_thread()
    child.join(5)
    assert not child.is_alive()
    assert db_core.pool_connection_stats()["orphaned"] == {}
    assert db_core.connect() is parent
    assert parent.execute("SELECT body FROM sample").fetchone()[0] == "new"


@pytest.mark.parametrize("fail", [False, True])
def test_refresh_closes_only_its_own_connection(worker_db, monkeypatch, fail):
    monkeypatch.setattr(sections, "_entries", {})
    workers, started = [], threading.Event()
    key = ("test", "short-refresh", fail)

    def build():
        value = _read(workers)
        started.set()
        if fail:
            raise ValueError("unavailable")
        return value

    assert sections.get_or_refresh(key, lambda: "old", now=10) == "old"
    assert sections.get_or_refresh(key, build, now=50) == "old"
    _finished(workers, started, worker_db)
    assert sections.get_or_refresh(key, lambda: "unexpected", now=11) == ("old" if fail else "new")


@pytest.mark.parametrize("fail", [False, True])
def test_semantic_refresh_releases_reader_on_exit(worker_db, monkeypatch, fail):
    from types import SimpleNamespace

    workers, started = [], threading.Event()
    current = SimpleNamespace(version="v")

    def refresh(idx):
        idx.observed = _read(workers)
        started.set()
        if fail:
            raise ValueError("unavailable")
        return False

    monkeypatch.setattr(vectors, "_current", current)
    monkeypatch.setattr(vectors, "_last_refresh", 0)
    monkeypatch.setattr(vectors, "_refreshing", False)
    monkeypatch.setattr(vectors, "refresh", refresh)
    assert vectors.get("v") is current
    _finished(workers, started, worker_db)
    assert current.observed == "new"
    assert not vectors._refreshing


def test_initial_vector_build_publishes_then_releases_its_reader(worker_db, tmp_path, monkeypatch):
    from types import SimpleNamespace

    workers, started = [], threading.Event()

    def build(version, directory):
        result = SimpleNamespace(version=version, observed=_read(workers))
        started.set()
        return result

    monkeypatch.setattr(vectors, "_cache_dir", lambda: tmp_path / "index")
    monkeypatch.setattr(vectors, "_current", None)
    monkeypatch.setattr(vectors, "_building", False)
    monkeypatch.setattr(vectors, "build", build)
    assert vectors.get("v") is None
    _finished(workers, started, worker_db)
    assert (vectors._current.version, vectors._current.observed) == ("v", "new")
    assert not vectors._building
