"""One ranked list of authorized chat IDs inside a verified prompt assembly.

The decision query, tools and later builds do their own search. Each consumer
still reads live message bodies, checks ownership and quarantine, and searches
its own encrypted messages. No text or plaintext from decryption is retained.
"""
from __future__ import annotations

import json
import sqlite3

from core.services.prompt_sections import central_prompt_recall as central
from core.services.prompt_sections import central_recall_versions as versions


def _index_stamp(conn):
    # The existing summary generation includes every INSERT, UPDATE and DELETE
    # of chat_messages and quarantine. Also notice an FTS-only rebuild/reset.
    return versions.connection_stamp(conn, "session_summary", chat=True)


def _live_rows(conn, ranks, principals):
    marks = ",".join("?" for _ in principals)
    ids = ",".join("?" for _ in ranks)
    packed = conn.execute(
        "SELECT json_group_array(json_array(m.id,m.message_id,m.session_id,"
        "m.role,m.content,m.created_at)) "
        f"FROM main.chat_messages m WHERE m.id IN ({ids}) "
        "AND EXISTS (SELECT 1 FROM main.chat_messages own "
        f"WHERE own.session_id=m.session_id AND own.user_id IN ({marks})) "
        "AND NOT EXISTS (SELECT 1 FROM main.chat_messages other "
        "WHERE other.session_id=m.session_id AND other.user_id IS NOT NULL "
        f"AND other.user_id<>'' AND other.user_id NOT IN ({marks}))",
        [*(rid for rid, _ in ranks), *principals, *principals],
    ).fetchone()[0]
    by_id = {row[0]: row for row in json.loads(packed)}
    if len(by_id) == len(ranks) and all(rid in by_id for rid, _ in ranks):
        return [(*by_id[rid], rank) for rid, rank in ranks]
    return None


def ranked_rows(conn, sql, params, owner, principals):
    """Reuse only eligible IDs and rank, preserving the original tie order."""
    from core.runtime import db_fts
    from core.services.scoped_recall_policy import require_private_scope

    def live():
        return conn.execute(sql, params).fetchall()

    if not central.reading() or not owner or not principals:
        return live()

    def same_scope():
        try:
            return (owner == require_private_scope()
                    and principals == db_fts._equivalent_principals(conn, owner))
        except Exception:
            return False  # A lost scope must stop the encrypted supplement too.

    def stamp():
        # params already contains both sets of principals resolved by this
        # caller. Verify them again after the actual read, before delivery.
        version = _index_stamp(conn)
        if version is not None:
            return version, owner, tuple(params)
        return None

    fetched = None

    def search():
        nonlocal fetched
        fetched = live()
        return [(r[0], r[6]) for r in fetched]

    # Tie the short re-read to the version that Centralen actually matched.
    matched = None

    def checked():
        nonlocal matched
        matched = stamp()
        return matched

    ranks = central.collect("chat", checked, search)
    if fetched is not None:
        return fetched if same_scope() else None
    try:
        rows = _live_rows(conn, ranks, principals)
        if (rows is not None and matched is not None and stamp() == matched
                and central.verified_read_binding()):
            return rows if same_scope() else None
    except (sqlite3.Error, OSError, ValueError, TypeError):
        pass  # Use the ordinary scoped search on observer failure.
    if not same_scope():
        return None
    rows = live()
    return rows if same_scope() else None
