"""Unit tests for ``core.services.nexus_delegated_authority``."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from core.services import nexus_delegated_authority as auth

OWNER = "1246415163603816499"
FUTURE = (datetime.now(UTC) + timedelta(hours=2)).isoformat()


def test_multi_hop_grant_chain_enforces_depth_and_rejects_expired_or_missing(isolated_runtime):
    root = auth.issue_root_grant(
        issuer_principal=OWNER,
        issuer_role="owner",
        subject_principal="external:claude",
        allowed_operations=["repo.read"],
        max_side_effect="read",
        can_delegate=True,
        max_depth=2,
        max_fanout=2,
        budget_tokens=1000,
        expires_at=FUTURE,
    )
    hop1 = auth.delegate_grant(
        caller_principal="external:claude",
        params={
            "parent_grant_id": root["grant_id"],
            "subject_principal": "external:codex",
            "can_delegate": True,
            "max_depth": 1,
            "max_fanout": 1,
        },
    )
    hop2 = auth.delegate_grant(
        caller_principal="external:codex",
        params={
            "parent_grant_id": hop1["grant_id"],
            "subject_principal": "external:gemini",
            "can_delegate": False,
            "max_depth": 0,
            "max_fanout": 0,
        },
    )
    assert hop2["depth"] == 2
    assert hop2["root_owner_grant_id"] == root["grant_id"]

    # Hop 3 is refused because max_depth=0 / can_delegate=False
    with pytest.raises(auth.DelegationError) as e_hop3:
        auth.delegate_grant(
            caller_principal="external:gemini",
            params={"parent_grant_id": hop2["grant_id"], "subject_principal": "external:muse"},
        )
    assert e_hop3.value.code == "DELEGATION_NOT_PERMITTED"

    # Missing grant fails closed
    with pytest.raises(auth.DelegationError) as e_missing:
        auth.verify_grant(grant_id="grt-does-not-exist", subject_principal="external:gemini")
    assert e_missing.value.code == "GRANT_NOT_FOUND"

    # Verification after expiry fails closed
    after_expiry = datetime.now(UTC) + timedelta(hours=3)
    with pytest.raises(auth.DelegationError) as e_exp:
        auth.verify_grant(grant_id=hop2["grant_id"], subject_principal="external:gemini", now=after_expiry)
    assert e_exp.value.code == "GRANT_EXPIRED"
