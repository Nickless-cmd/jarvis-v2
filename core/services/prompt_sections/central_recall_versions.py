"""Transactional source revisions for the three scoped prompt reads.

The idle API worker installs content-free change markers. They are updated by
the writing transaction, including writes from the runtime and other processes.
An absent marker, a changed schema or a missing trigger means read normally.
"""
from __future__ import annotations

from contextlib import closing
import json
import logging
import os
from pathlib import Path
import sqlite3

_log = logging.getLogger("uvicorn.error")
_TABLE = "central_recall_revisions"
_GROUPS = {
    "session_summary": ("session_summaries", "chat_messages", "recall_ownership_quarantine"),
    "chronicle": ("cognitive_chronicle_entries",),
}
_DDL = f"CREATE TABLE {_TABLE}(source TEXT PRIMARY KEY, generation BLOB NOT NULL) WITHOUT ROWID"


def _triggers(group):
    for table in _GROUPS[group]:
        for op in ("INSERT", "UPDATE", "DELETE"):
            name = f"central_recall_{table}_{op.lower()}"
            yield name, (f"CREATE TRIGGER {name} AFTER {op} ON {table} BEGIN "
                         f"UPDATE {_TABLE} SET generation=randomblob(16) WHERE source='{group}'; END")


def _schema(conn):
    return dict(conn.execute(
        "SELECT name,sql FROM main.sqlite_master WHERE name GLOB 'central_recall_*'"
    ).fetchall())


def _complete(schema, group):
    return schema.get(_TABLE) == _DDL and all(schema.get(k) == v for k, v in _triggers(group))


def install(conn):
    """Add missing markers atomically. Do not repair or replace foreign objects."""
    if conn.in_transaction:
        return False
    schema = _schema(conn)
    if all(_complete(schema, group) for group in _GROUPS):
        return True
    tables = {r[0] for r in conn.execute("SELECT name FROM main.sqlite_master WHERE type='table'")}
    if not all(set(names) <= tables for names in _GROUPS.values()):
        return False
    definitions = {_TABLE: _DDL}
    for group in _GROUPS:
        definitions.update(_triggers(group))
    if any(name in schema and schema[name] != sql for name, sql in definitions.items()):
        return False
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        for name, sql in definitions.items():
            if name not in schema:
                conn.execute(sql)
        for group in _GROUPS:
            conn.execute(f"INSERT OR IGNORE INTO {_TABLE} VALUES (?,randomblob(16))", (group,))
            conn.execute(f"UPDATE {_TABLE} SET generation=randomblob(16) WHERE source=?", (group,))
    _log.info("central-recall-revisions ready")
    return True


def prepare():
    """Only during idle API preparation. Never block a prompt or an active writer."""
    try:
        from core.runtime import db_core
        from core.services import central_xproc, assembly_prewarm
        from core.services.visible_stream_gate import visible_streaming

        if (os.getenv("JARVIS_CENTRAL_PROMPT_RECALL") == "0" or visible_streaming()
                or central_xproc.process_role() != "api" or not assembly_prewarm.assembly_prewarm_enabled()):
            return False
        path = Path(db_core.DB_PATH).resolve(strict=True)
        with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=0)) as conn:
            return install(conn)
    except Exception as exc:
        _log.debug("central-recall-revisions unavailable (%s)", type(exc).__name__)
        return False


def stamp(group):
    """Check all trigger definitions and the current generation on the source connection."""
    from core.runtime import db_core

    conn = db_core.connect()
    if conn.in_transaction:
        return None
    with conn:
        return connection_stamp(conn, group)


def connection_stamp(conn, group, *, chat=False):
    """Verify on the caller's own connection without changing transaction state."""
    from core.runtime import db_core

    if conn.in_transaction:
        return None
    # One snapshot and one SQLite row, even with multiple busy Python workers.
    # FTS5 records 1 and 10 describe the averages and the index structure.
    extra = """
        , (SELECT block FROM main.chat_messages_fts_data WHERE id=1)
        , (SELECT block FROM main.chat_messages_fts_data WHERE id=10)
        , EXISTS(SELECT 1 FROM sqlite_temp_master WHERE name COLLATE NOCASE IN
                 ('chat_messages','chat_messages_fts','recall_ownership_quarantine'))
    """ if chat else ""
    row = conn.execute(f"""
        SELECT d.file, p.schema_version, r.generation,
               (SELECT json_group_object(name,sql) FROM main.sqlite_master
                WHERE name GLOB 'central_recall_*')
               {extra}
        FROM main.{_TABLE} AS r, main.pragma_database_list AS d, main.pragma_schema_version AS p
        WHERE r.source=? AND d.name='main'
    """, (group,)).fetchone()
    if not row or not _complete(json.loads(row[3]), group):
        return None
    name, schema, generation = row[:3]
    if not name or not isinstance(generation, bytes) or len(generation) != 16:
        return None
    info = os.stat(name)
    if not os.path.samestat(info, os.stat(db_core.DB_PATH)):
        return None
    stamp = name, info.st_dev, info.st_ino, schema, generation
    if not chat:
        return stamp
    if row[6] or not isinstance(row[4], bytes) or not isinstance(row[5], bytes):
        return None
    return stamp, row[4], row[5]
