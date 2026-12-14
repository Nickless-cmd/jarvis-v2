"""Durable protected-ref authorizations: one approval, one exact OID.

The reference gate consumes these records.  A record that matches on
something coarser than (repo, ref, commit) would authorize a move the human
never approved, so every dimension is asserted here.
"""

from __future__ import annotations

import pytest

from core.services.integration_authorization import (
    find_authorization,
    is_authorized,
    record_authorization,
)


@pytest.fixture
def authz(isolated_runtime):
    return {
        "approval_id": "apr-1",
        "assignment_id": "asg-1",
        "repo": "/tmp/repo-a",
        "target_ref": "refs/heads/main",
        "target_commit": "a" * 40,
        "integrate_commit": "b" * 40,
        "diff_sha256": "c" * 64,
    }


def test_no_record_means_not_authorized(authz) -> None:
    assert find_authorization(
        repo=authz["repo"],
        target_ref=authz["target_ref"],
        integrate_commit=authz["integrate_commit"],
    ) is None
    assert is_authorized(
        repo=authz["repo"],
        target_ref=authz["target_ref"],
        integrate_commit=authz["integrate_commit"],
    ) is False


def test_recorded_approval_is_found_with_exact_values(authz) -> None:
    stored = record_authorization(**authz)

    assert stored["approval_id"] == authz["approval_id"]
    assert stored["assignment_id"] == authz["assignment_id"]
    assert stored["target_ref"] == authz["target_ref"]
    assert stored["target_commit"] == authz["target_commit"]
    assert stored["integrate_commit"] == authz["integrate_commit"]
    assert stored["diff_sha256"] == authz["diff_sha256"]
    assert is_authorized(
        repo=authz["repo"],
        target_ref=authz["target_ref"],
        integrate_commit=authz["integrate_commit"],
    ) is True


@pytest.mark.parametrize(
    "override",
    [
        {"repo": "/tmp/repo-b"},
        {"target_ref": "refs/heads/other"},
        {"integrate_commit": "d" * 40},
    ],
)
def test_authorization_does_not_leak_across_dimensions(authz, override) -> None:
    record_authorization(**authz)
    query = {
        "repo": authz["repo"],
        "target_ref": authz["target_ref"],
        "integrate_commit": authz["integrate_commit"],
        **override,
    }

    assert find_authorization(**query) is None


def test_repo_path_is_normalized_through_realpath(authz) -> None:
    record_authorization(**{**authz, "repo": "/tmp/../tmp/repo-a"})

    assert is_authorized(
        repo="/tmp/repo-a",
        target_ref=authz["target_ref"],
        integrate_commit=authz["integrate_commit"],
    ) is True


def test_one_approval_can_authorize_the_merge_and_the_agent_commit(authz) -> None:
    """An agent integration covers two commits, so one approval needs two records.

    The gate asks per commit.  Keying the table on the approval id alone made the
    second record collide, and the fast-forward was refused with «no approval
    record for <agent commit>» (measured 29/11-2026).
    """
    merge_commit = "b" * 40
    agent_commit = "e" * 40

    record_authorization(**{**authz, "integrate_commit": merge_commit})
    record_authorization(**{**authz, "integrate_commit": agent_commit})

    for commit in (merge_commit, agent_commit):
        assert is_authorized(
            repo=authz["repo"],
            target_ref=authz["target_ref"],
            integrate_commit=commit,
        ) is True


def test_legacy_approval_id_primary_key_is_migrated_in_place() -> None:
    """A table created by the old schema is rewritten, keeping its rows."""
    import sqlite3

    from core.services.integration_authorization import (
        ensure_integration_authorization_tables,
    )

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE agent_integration_authorizations (
            approval_id TEXT PRIMARY KEY,
            assignment_id TEXT NOT NULL,
            repo_path TEXT NOT NULL,
            target_ref TEXT NOT NULL,
            target_commit TEXT NOT NULL,
            integrate_commit TEXT NOT NULL,
            diff_sha256 TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE (repo_path, target_ref, integrate_commit)
        )
        """
    )
    conn.execute(
        "INSERT INTO agent_integration_authorizations VALUES (?,?,?,?,?,?,?,?)",
        ("apr-1", "asg-1", "/tmp/r", "refs/heads/main", "a" * 40, "b" * 40, "c" * 64,
         "2026-01-01T00:00:00Z"),
    )

    ensure_integration_authorization_tables(conn)

    rows = conn.execute("PRAGMA table_info(agent_integration_authorizations)").fetchall()
    assert [r[1] for r in sorted((r[5], r[1]) for r in rows if r[5])] == [
        "repo_path", "target_ref", "integrate_commit"
    ]
    kept = conn.execute("SELECT * FROM agent_integration_authorizations").fetchone()
    assert (kept["approval_id"], kept["integrate_commit"]) == ("apr-1", "b" * 40)
    assert kept["consumed_at"] is None

    # The migrated table accepts a second commit under the same approval.
    conn.execute(
        "INSERT INTO agent_integration_authorizations (approval_id, assignment_id, "
        "repo_path, target_ref, target_commit, integrate_commit, diff_sha256, created_at) "
        "VALUES (?,?,?,?,?,?,?,?)",
        ("apr-1", "asg-1", "/tmp/r", "refs/heads/main", "a" * 40, "e" * 40, "c" * 64,
         "2026-01-01T00:00:00Z"),
    )
    assert conn.execute(
        "SELECT COUNT(*) FROM agent_integration_authorizations"
    ).fetchone()[0] == 2


def test_consumed_authorization_cannot_authorize_again(authz) -> None:
    from core.services.integration_authorization import (
        consume_authorization,
        has_any_authorization_record,
    )

    record_authorization(**authz)
    key = dict(
        repo=authz["repo"],
        target_ref=authz["target_ref"],
        integrate_commit=authz["integrate_commit"],
    )
    assert consume_authorization(**key) is True
    assert consume_authorization(**key) is False
    assert find_authorization(**key) is None
    assert is_authorized(**key) is False
    assert has_any_authorization_record(**key) is True
    with pytest.raises(Exception):  # UNIQUE still holds: no re-recording
        record_authorization(**authz)


# --- transaction semantics --------------------------------------------------

def _rec(authz, commit):
    record_authorization(**{**authz, "approval_id": f"apr-{commit[:4]}", "integrate_commit": commit})
    return (authz["target_ref"], commit)


def _consumed(authz, commit) -> bool:
    return find_authorization(
        repo=authz["repo"], target_ref=authz["target_ref"], integrate_commit=commit
    ) is None


def test_multi_consume_is_atomic_no_partial_consumption(authz) -> None:
    from core.services.integration_authorization import (
        consume_authorization,
        consume_authorizations,
    )

    c1, c2, c3 = "1" * 40, "2" * 40, "3" * 40
    pairs = [_rec(authz, c) for c in (c1, c2, c3)]
    # c2 is already spent by someone else
    assert consume_authorization(
        repo=authz["repo"], target_ref=authz["target_ref"], integrate_commit=c2
    )
    assert consume_authorizations(repo=authz["repo"], target_ref_commits=pairs) is False
    # c1 (processed BEFORE the failing c2) must NOT have been consumed
    assert not _consumed(authz, c1)
    assert not _consumed(authz, c3)


def test_multi_consume_success_consumes_all_and_replay_is_rejected(authz) -> None:
    from core.services.integration_authorization import consume_authorizations

    pairs = [_rec(authz, c * 40) for c in "ab"]
    assert consume_authorizations(repo=authz["repo"], target_ref_commits=pairs) is True
    assert all(_consumed(authz, c) for _, c in pairs)
    assert consume_authorizations(repo=authz["repo"], target_ref_commits=pairs) is False


def test_multi_consume_missing_record_rolls_back(authz) -> None:
    from core.services.integration_authorization import consume_authorizations

    pair = _rec(authz, "a" * 40)
    ghost = (authz["target_ref"], "f" * 40)
    assert consume_authorizations(repo=authz["repo"], target_ref_commits=[pair, ghost]) is False
    assert not _consumed(authz, "a" * 40)


def test_concurrent_consumers_exactly_one_wins(authz) -> None:
    import threading

    from core.services.integration_authorization import consume_authorizations

    pairs = [_rec(authz, c * 40) for c in "xy"]
    results: list[bool] = []
    barrier = threading.Barrier(8)

    def worker() -> None:
        barrier.wait()
        results.append(
            consume_authorizations(repo=authz["repo"], target_ref_commits=pairs)
        )

    threads = [threading.Thread(target=worker) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert results.count(True) == 1 and results.count(False) == 7


def test_any_state_record_check_still_sees_consumed(authz) -> None:
    from core.services.integration_authorization import (
        consume_authorization,
        has_any_authorization_record,
    )

    record_authorization(**authz)
    key = dict(repo=authz["repo"], target_ref=authz["target_ref"],
               integrate_commit=authz["integrate_commit"])
    consume_authorization(**key)
    # classification must stay True after consumption (replay stays "integration")
    assert has_any_authorization_record(**key) is True
    assert is_authorized(**key) is False
