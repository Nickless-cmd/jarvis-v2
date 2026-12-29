"""Grant-scoped capabilities for external principals (2026-12-28).

Measured before this: the gateway only verified a delegated grant when
``delegated_grant_id`` was set on the mandate, and nothing in production ever
set it — so a grant could narrow a mandate but never widen one. These tests pin
the opposite direction for the owner-approved audit grant: a capability enters
the effective mandate ONLY while an active, unexpired, unrevoked grant names an
operation behind it, and the standing tuple in EXTERNAL_PRINCIPALS is untouched.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from core.services import nexus_collaboration as nx
from core.services import nexus_delegated_authority as auth

OWNER = "1246415163603816499"
AUDIT_OPS = [
    "runtime.inspect",
    "workspace.inventory",
    "workspace.excerpt",
    "brain.trace",
    "db.view",
    "tools.audit",
]


@pytest.fixture(autouse=True)
def _ingen_tilbagekaldelser(monkeypatch):
    monkeypatch.setattr(nx, "_revocations", lambda: frozenset())


def _grant(
    subject: str = "external:chatgpt",
    *,
    expires_in_hours: float = 24,
    ops: list[str] | None = None,
    not_before_hours: float = 0,
) -> dict:
    now = datetime.now(UTC)
    kwargs = {}
    if not_before_hours:
        kwargs["not_before"] = (now + timedelta(hours=not_before_hours)).isoformat()
    return auth.issue_root_grant(
        issuer_principal=OWNER,
        issuer_role="owner",
        subject_principal=subject,
        allowed_operations=list(ops or AUDIT_OPS),
        max_side_effect="read",
        can_delegate=False,
        max_depth=0,
        max_fanout=0,
        budget_tokens=0,
        expires_at=(now + timedelta(hours=expires_in_hours)).isoformat(),
        **kwargs,
    )


def test_active_grant_adds_capability_to_effective_mandate(isolated_runtime):
    grant = _grant()
    m = nx.resolve_external("external:chatgpt")
    assert m is not None
    assert "nexus.audit.read" in m["capabilities"]
    assert "nexus.audit.read" in m["grant_scoped_capabilities"]
    assert grant["grant_id"] in m["grant_ids"]


def test_standing_tuple_is_not_widened(isolated_runtime):
    _grant()
    assert "nexus.audit.read" not in nx.EXTERNAL_PRINCIPALS["external:chatgpt"]["capabilities"]


def test_other_peers_do_not_inherit_the_grant(isolated_runtime):
    _grant()
    claude = nx.resolve_external("external:claude")
    assert claude is not None
    assert "nexus.audit.read" not in claude["capabilities"]
    assert claude["grant_scoped_capabilities"] == ()


def test_expired_grant_gives_nothing(isolated_runtime):
    _grant(not_before_hours=-3, expires_in_hours=-1)
    m = nx.resolve_external("external:chatgpt")
    assert "nexus.audit.read" not in m["capabilities"]
    assert m["grant_scoped_capabilities"] == ()
    assert m["grant_ids"] == ()


def test_revoked_grant_gives_nothing(isolated_runtime):
    grant = _grant()
    assert "nexus.audit.read" in nx.resolve_external("external:chatgpt")["capabilities"]
    auth.revoke_grant(grant_id=grant["grant_id"], actor_principal=OWNER, actor_role="owner", reason="test")
    m = nx.resolve_external("external:chatgpt")
    assert "nexus.audit.read" not in m["capabilities"]


def test_grant_for_capability_outside_closed_set_gives_nothing(isolated_runtime):
    # observability.trace bærer nexus.observability.read, som ikke er i den lukkede
    # eksterne liste — et grant må ikke kunne trække den ind.
    _grant(ops=["observability.trace"])
    m = nx.resolve_external("external:chatgpt")
    assert "nexus.observability.read" not in m["capabilities"]
    assert m["grant_scoped_capabilities"] == ()


def test_no_grant_means_no_scoped_capabilities(isolated_runtime):
    m = nx.resolve_external("external:chatgpt")
    assert m is not None
    assert m["grant_scoped_capabilities"] == ()
    assert m["grant_ids"] == ()
