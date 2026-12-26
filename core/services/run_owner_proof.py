"""One strict run-to-owner proof for private reads and derived deletion."""
from __future__ import annotations


def _has_columns(conn, table: str, required: set[str]) -> bool:
    columns = {str(row[1]) for row in conn.execute(f"PRAGMA table_info({table})")}
    return required <= columns


def proven_owner_runs_sql(conn) -> str:
    """Return a run-id subquery using ``:owner``; unknown/conflicting runs fail closed.

    Both visible and private-brain links count as evidence; contradictory
    links invalidate the run for every owner. An empty owner matches nothing.
    """
    links = []
    if _has_columns(conn, "visible_runs", {"run_id", "user_id"}):
        links.append(
            "SELECT run_id AS linked_run_id, COALESCE(TRIM(user_id), '') AS owner_id "
            "FROM visible_runs WHERE run_id != ''"
        )
    if _has_columns(conn, "private_brain_records", {"run_id", "user_id"}):
        links.append(
            "SELECT run_id AS linked_run_id, COALESCE(TRIM(user_id), '') AS owner_id "
            "FROM private_brain_records WHERE run_id != ''"
        )
    if not links:
        return "SELECT '' WHERE 0"
    combined = " UNION ALL ".join(links)
    return (
        "SELECT linked_run_id FROM (" + combined + ") "
        "GROUP BY linked_run_id "
        "HAVING COUNT(DISTINCT owner_id) = 1 AND MIN(owner_id) = :owner "
        "AND :owner != ''"
    )
