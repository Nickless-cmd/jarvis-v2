"""One version-checked metadata scan within a visible prompt build.

The query still goes through visibility, tag, vector and ranking logic every
time. Only the unfiltered SQL rows and identical vector products can be
shared. The per-build observer closes on exit. Centralen may supply the
same rows from a separately verified read-only observer. No worker waits
for another worker's scan.
"""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from threading import Lock
from typing import NamedTuple

from core.services.brain_search import recall_timing


class _Stamp(NamedTuple):
    authority: tuple
    ceiling: str
    identity: tuple
    version: int


class _Read:
    def __init__(self):
        self.lock = Lock()
        self.closed = False
        self.observer = None
        self.identity = None
        self.stamp = None
        self.rows = None
        self.products = {}

    def close(self):
        with self.lock:
            self.closed = True
            self.rows = None
            self.products.clear()
            if self.observer is not None:
                with suppress(sqlite3.Error):
                    self.observer.close()


_current = ContextVar("assembly_index_read", default=None)


@contextmanager
def assembly_index_reads():
    if os.getenv("JARVIS_ASSEMBLY_INDEX_READS", "1") == "0":
        yield
        return
    scope = _Read()
    token = _current.set(scope)
    try:
        yield
    finally:
        _current.reset(token)
        scope.close()


def _authority(*, index=False):
    from core.identity import workspace_context as wc
    from core.services.prompt_owner_cache_epoch import owner_prompt_cache_epoch
    from core.services.prompt_sections import central_prompt_recall as central
    from core.tools.tool_scoping import current_tool_scope

    if central.reading(index=index):
        # A Desk worker can have a verified target without a live tool session.
        # Never fall back to weaker credentials after the target stops matching.
        proof = central.verified_read_binding(index=index)
        return ("central", proof) if proof else None
    user = wc.current_user_id()
    binding = (user, wc.current_workspace_name(), wc.current_session_id(), wc.current_role())
    if not all(binding):
        return None
    epoch = owner_prompt_cache_epoch(user)
    if epoch is not None:
        return "session", binding, epoch, current_tool_scope()
    return None


def _product_key(matrix, count, query):
    binding = _authority()
    if binding is None:
        return None
    stamp = None
    if path := getattr(matrix, "filename", None):
        st = os.stat(path)
        stamp = (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
    return (binding, stamp, count, matrix.shape, matrix.strides,
            query.dtype.str, query.shape, query.strides, query.tobytes())


def _checked_product_key(matrix, count, query):
    try:
        return _product_key(matrix, count, query)
    except Exception:  # No permission/version proof means no reuse.
        return None


def matrix_product(source, matrix, count, query):
    """Reuse only arithmetic on the immutable base for this one prompt.

    Delta rows, visibility, owner masks, deletions, status, top-k and record
    retrieval are all evaluated anew. Never keep results across assemblies.
    """
    scope = _current.get()
    if scope is None or matrix.flags.writeable or source not in ("semantic", "brain"):
        return matrix[:count] @ query
    key = _checked_product_key(matrix, count, query)
    if key is not None:
        with scope.lock:
            item = scope.products.get(source)
            if not scope.closed and item and item[0] is matrix and item[1] == key:
                return item[2]
    result = matrix[:count] @ query
    if key is not None and key == _checked_product_key(matrix, count, query):
        with scope.lock:
            if not scope.closed:
                result.flags.writeable = False
                scope.products[source] = (matrix, key, result)
    return result


def _version(conn):
    # SQLite only permits comparison on the same connection. Never hold a
    # read transaction here or it would keep seeing the old WAL snapshot.
    row = conn.execute("PRAGMA main.data_version").fetchone()
    return row[0] if row else None


def _stamp(scope, path, ceiling):
    binding = _authority(index=True)
    if binding is None:
        return None
    path = path.resolve(strict=True)
    stat = path.stat()
    identity = (path, stat.st_dev, stat.st_ino)
    with scope.lock:
        if scope.closed:
            return None
        if scope.observer is None:
            scope.observer = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True,
                                             check_same_thread=False, timeout=0)
            scope.identity = identity
        if identity != scope.identity:
            return None
        version = _version(scope.observer)
        if version is None:
            return None
        return _Stamp(binding, ceiling, identity, version)


def _checked_stamp(scope, db_path, ceiling):
    try:
        return _stamp(scope, db_path(), ceiling)
    except Exception:  # Every uncertain observer falls back to the regular query.
        return None


@recall_timing.measured("rows")
def read_index_rows(connect_index, db_path, ceiling, kinds, domain, include_archived):
    scope = _current.get()
    recall_timing.index_source("fresh")
    # Only the bound facts section may use the separately prepared, ordered
    # facts SELECT. Never publish this subset as the complete assembly index.
    if scope is not None and kinds == ["fakta"] and not domain and not include_archived:
        from core.services.prompt_sections import central_prompt_recall as central
        if central.reading_facts() and ceiling in ("intimate", "public_safe"):
            from core.services.brain_search import central_index_rows
            before = _checked_stamp(scope, db_path, ceiling)
            if before and before.authority[0] == "central":
                facts = central_index_rows.current(connect_index, db_path, before.identity, facts=True)
                if facts is not None and before == _checked_stamp(scope, db_path, ceiling):
                    recall_timing.index_source("central_facts")
                    return facts
    if scope is None or kinds or domain or include_archived:
        return _fresh(connect_index, kinds, domain, include_archived)

    before = _checked_stamp(scope, db_path, ceiling)
    if before is not None:
        with scope.lock:
            if not scope.closed and scope.stamp == before:
                recall_timing.index_source("assembly")
                return scope.rows
    eligible = before and before.authority[0] == "central" and ceiling in ("personal", "public_safe")
    if eligible:
        from core.services.brain_search import central_index_rows
        prepared = central_index_rows.current(connect_index, db_path, before.identity)
        if prepared is not None and before == _checked_stamp(scope, db_path, ceiling):
            with scope.lock:
                if not scope.closed:
                    scope.stamp, scope.rows = before, prepared
                    recall_timing.index_source("central")
                    return prepared
    rows = _fresh(connect_index, kinds, domain, include_archived)
    if before is not None and before == _checked_stamp(scope, db_path, ceiling):
        if eligible:
            central_index_rows.refresh_from_scan(connect_index, db_path, scope, before, rows)
        with scope.lock:
            if not scope.closed:
                scope.stamp, scope.rows = before, rows
    return rows


def _select(kinds, domain, include_archived):
    # Blob-kolonnen er IKKE med. Vektorerne kommer fra `brain_vector_cache`,
    # som holder dem som én matrix mellem søgninger. `indexed_at` er cachens
    # nøgle sammen med id'et — se modulets docstring for hvorfor det er nok.
    sql = """SELECT id, kind, visibility, salience_base, salience_bumps,
                    last_used_at, embedding_dim, created_at, tags,
                    importance, indexed_at, title
             FROM brain_index
             WHERE embedding IS NOT NULL"""
    params: list = []
    if not include_archived:
        sql += " AND status = 'active'"
    if kinds:
        ph = ",".join("?" * len(kinds))
        sql += f" AND kind IN ({ph})"
        params.extend(kinds)
    if domain:
        sql += " AND domain = ?"
        params.append(domain)

    return sql, params


def _fresh(connect_index, kinds, domain, include_archived):
    sql, params = _select(kinds, domain, include_archived)
    conn = connect_index()
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()
