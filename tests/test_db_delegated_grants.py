"""Unit tests for ``core.runtime.db_delegated_grants`` persistence."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from core.runtime import db_delegated_grants as store

FUTURE = (datetime.now(UTC) + timedelta(hours=2)).isoformat()
NOW = datetime.now(UTC).isoformat()


def test_grant_and_reservation_roundtrip_and_descendant_bfs(isolated_runtime):
    conn = store._conn()
    conn.execute("BEGIN IMMEDIATE")
    root = store.insert_grant_in_tx(
        conn,
        {
            "grant_id": "grt-root",
            "version": 1,
            "authority_kind": "owner_direct",
            "root_owner_grant_id": "grt-root",
            "parent_grant_id": None,
            "issuer_principal": "owner-1",
            "subject_principal": "external:claude",
            "workspace_roots": ["/work/repo"],
            "allowed_operations": ["repo.read"],
            "allowed_tools": ["read_file"],
            "max_side_effect": "read",
            "can_delegate": True,
            "max_depth": 2,
            "max_fanout": 2,
            "depth": 0,
            "budget_tokens": 1000,
            "issued_at": NOW,
            "not_before": NOW,
            "expires_at": FUTURE,
        },
    )
    child = store.insert_grant_in_tx(
        conn,
        {
            "grant_id": "grt-child",
            "version": 1,
            "authority_kind": "delegated",
            "root_owner_grant_id": "grt-root",
            "parent_grant_id": "grt-root",
            "issuer_principal": "external:claude",
            "subject_principal": "external:codex",
            "workspace_roots": ["/work/repo"],
            "allowed_operations": ["repo.read"],
            "allowed_tools": ["read_file"],
            "max_side_effect": "read",
            "can_delegate": False,
            "max_depth": 0,
            "max_fanout": 0,
            "depth": 1,
            "budget_tokens": 500,
            "issued_at": NOW,
            "not_before": NOW,
            "expires_at": FUTURE,
        },
    )
    res = store.insert_reservation_in_tx(
        conn,
        {
            "reservation_id": "gres-1",
            "root_owner_grant_id": "grt-root",
            "grant_id": "grt-child",
            "subject_principal": "external:codex",
            "effect_key": "eff-roundtrip",
            "operation": "repo.read",
            "payload_hash": "h1",
            "reserved_tokens": 250,
        },
    )
    conn.commit()

    assert store.get_grant("grt-root") == root
    assert store.get_grant("grt-child") == child
    assert store.count_direct_children_in_tx(conn, "grt-root") == 1
    assert set(store.list_descendant_ids_in_tx(conn, "grt-root")) == {"grt-root", "grt-child"}
    assert store.root_reserved_tokens_in_tx(conn, "grt-root") == 250
    assert store.get_reservation_by_effect_key_in_tx(conn, "eff-roundtrip") == res
    assert len(store.list_grants_for_principal("external:claude")) == 2
