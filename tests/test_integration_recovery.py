"""Owner-authorized recovery for integrations that landed without a record.

A recovery is NOT an approval. It is the record of a deviation that the owner
accepted afterwards, and the reference gate may lean on it only for the exact
OID, ref and base it names. These tests assert that boundary: recovery rows are
kept apart from the approval table, consumed once, and never authorize a commit
whose base has moved.
"""

from __future__ import annotations

import pytest

from core.services.integration_authorization import (
    consume_authorized_commits,
    find_authorization,
    record_authorization,
)
from core.services.integration_recovery import (
    consume_recoveries,
    find_recovery,
    record_recovery,
)


@pytest.fixture
def rec(isolated_runtime):
    return {
        "recovery_id": "rec-1",
        "approval_id": "appr-owner-1",
        "repo": "/tmp/repo-recovery",
        "target_ref": "refs/heads/main",
        "integrate_commit": "1" * 40,
        "target_commit": "2" * 40,
        "diff_sha256": "3" * 64,
        "measured_at": "2026-12-09T12:00:00Z",
    }


def test_recovery_requires_an_explicit_owner_approval(rec) -> None:
    with pytest.raises(ValueError):
        record_recovery(**{**rec, "approval_id": "  "})


def test_recorded_recovery_is_found_with_exact_values(rec) -> None:
    stored = record_recovery(**rec)

    assert stored["approval_id"] == rec["approval_id"]
    assert stored["integrate_commit"] == rec["integrate_commit"]
    assert stored["target_commit"] == rec["target_commit"]
    assert stored["diff_sha256"] == rec["diff_sha256"]
    assert stored["measured_at"] == rec["measured_at"]
    assert stored["consumed_at"] is None
    assert find_recovery(
        repo=rec["repo"],
        target_ref=rec["target_ref"],
        integrate_commit=rec["integrate_commit"],
    ) is not None


def test_a_recovery_is_not_an_approval_record(rec) -> None:
    record_recovery(**rec)

    assert find_authorization(
        repo=rec["repo"],
        target_ref=rec["target_ref"],
        integrate_commit=rec["integrate_commit"],
    ) is None


def test_consumed_recovery_is_no_longer_authorizing(rec) -> None:
    record_recovery(**rec)
    pairs = [(rec["target_ref"], rec["integrate_commit"])]

    assert consume_recoveries(repo=rec["repo"], target_ref_commits=pairs) is True
    assert find_recovery(
        repo=rec["repo"],
        target_ref=rec["target_ref"],
        integrate_commit=rec["integrate_commit"],
    ) is None
    assert consume_recoveries(repo=rec["repo"], target_ref_commits=pairs) is False


def test_consumption_covers_both_provenances_in_one_call(rec) -> None:
    approval = {
        "approval_id": "apr-2",
        "assignment_id": "asg-2",
        "repo": rec["repo"],
        "target_ref": rec["target_ref"],
        "target_commit": "4" * 40,
        "integrate_commit": "5" * 40,
        "diff_sha256": "6" * 64,
    }
    record_authorization(**approval)
    record_recovery(**rec)
    pairs = [
        (rec["target_ref"], approval["integrate_commit"]),
        (rec["target_ref"], rec["integrate_commit"]),
    ]

    assert consume_authorized_commits(repo=rec["repo"], target_ref_commits=pairs) is True
    assert find_authorization(
        repo=rec["repo"],
        target_ref=rec["target_ref"],
        integrate_commit=approval["integrate_commit"],
    ) is None
    assert find_recovery(
        repo=rec["repo"],
        target_ref=rec["target_ref"],
        integrate_commit=rec["integrate_commit"],
    ) is None


def test_a_commit_with_neither_row_burns_nothing(rec) -> None:
    record_recovery(**rec)
    unknown = "7" * 40
    pairs = [
        (rec["target_ref"], rec["integrate_commit"]),
        (rec["target_ref"], unknown),
    ]

    assert consume_authorized_commits(repo=rec["repo"], target_ref_commits=pairs) is False
    # The refusal must leave the recovery row unconsumed: otherwise a refused
    # update would burn the owner's acceptance and the ref could never move.
    assert find_recovery(
        repo=rec["repo"],
        target_ref=rec["target_ref"],
        integrate_commit=rec["integrate_commit"],
    ) is not None
