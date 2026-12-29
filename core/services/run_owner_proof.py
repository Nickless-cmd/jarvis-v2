"""One strict run-to-owner proof for private reads and derived deletion."""
from __future__ import annotations


def _has_columns(conn, table: str, required: set[str]) -> bool:
    columns = {str(row[1]) for row in conn.execute(f"PRAGMA table_info({table})")}
    return required <= columns


def _sources(conn) -> list[str]:
    return [
        table for table in ("visible_runs", "private_brain_records")
        if _has_columns(conn, table, {"run_id", "user_id"})
    ]


def _links(tables: list[str], *, candidate: bool = False) -> str:
    # Only internal table names from _sources. Keep blank/NULL owners in
    # the proof, otherwise a contradictory link could disappear.
    condition = " AND run_id = r.run_id" if candidate else ""
    return " UNION ALL ".join(
        "SELECT run_id AS linked_run_id, COALESCE(TRIM(user_id), '') AS owner_id "
        f"FROM {table} WHERE run_id != ''{condition}"
        for table in tables
    )


def prompt_owner_predicate(conn) -> str:
    """Check one candidate from outer alias r, in the same SQLite snapshot.

    Read newest first until LIMIT is satisfied, however far back that is.
    Before index migration, keep one bulk proof instead of a scan per row.
    """
    tables = _sources(conn)
    if not tables:
        return "0"
    for table in tables:
        indexed = conn.execute(
            "SELECT 1 FROM pragma_index_list(?) AS i "
            "JOIN pragma_index_info(i.name) AS c "
            "WHERE i.partial = 0 AND c.seqno = 0 AND c.name = 'run_id' LIMIT 1",
            (table,),
        ).fetchone()
        if not indexed:
            return f"r.run_id IN ({proven_owner_runs_sql(conn)})"

    # All owner ids are non-NULL. Both extrema must equal the requested
    # owner. An empty set gives NULL and cannot pass the WHERE clause.
    links = _links(tables, candidate=True)
    return (
        ":owner != '' AND (SELECT MIN(owner_id) = :owner AND MAX(owner_id) = :owner "
        f"FROM ({links}))"
    )


def proven_owner_runs_sql(conn) -> str:
    """Return a run-id subquery using ``:owner``; unknown/conflicting runs fail closed.

    Both visible and private-brain links count as evidence; contradictory
    links invalidate the run for every owner. An empty owner matches nothing.
    """
    links = _links(_sources(conn))
    if not links:
        return "SELECT '' WHERE 0"
    return (
        "SELECT linked_run_id FROM (" + links + ") "
        "GROUP BY linked_run_id "
        "HAVING COUNT(DISTINCT owner_id) = 1 AND MIN(owner_id) = :owner "
        "AND :owner != ''"
    )
