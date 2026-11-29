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
