from types import SimpleNamespace
import pytest
from core.services import nexus_collaboration as nx
from core.identity import users

@pytest.fixture
def registered_owner(monkeypatch):
    monkeypatch.setattr(users, "get_owner", lambda: SimpleNamespace(discord_id="house-owner", name="Owner", role="owner"))
    monkeypatch.setattr(nx, "_revocations", lambda: frozenset())

def test_registered_human_owner_keeps_own_identity_and_read_only_scope(registered_owner):
    mandate = nx.resolve_principal("house-owner")
    assert mandate is not None
    assert mandate["principal_id"] == "house-owner"
    assert mandate["principal_id"] != "jarvis"
    assert "nexus.shared.read" in mandate["capabilities"]
    assert "*" not in mandate["capabilities"]
    assert "nexus.mutate" not in mandate["capabilities"]
    assert "nexus.shared.write" not in mandate["capabilities"]
    assert mandate["runtime_authority"] == "none"
    assert mandate["delegation"] == "none"

def test_role_like_names_and_unknown_accounts_do_not_gain_mandates(registered_owner):
    for principal in ("owner", "member", "external:unknown", "someone-else"):
        assert nx.resolve_principal(principal) is None

@pytest.mark.parametrize("revoked", [None, frozenset({"house-owner"})])
def test_owner_revocation_and_unreadable_state_fail_closed(registered_owner, monkeypatch, revoked):
    monkeypatch.setattr(nx, "_revocations", lambda: revoked)
    assert nx.resolve_principal("house-owner") is None

def test_registered_owner_lookup_failure_is_not_an_authority_fallback(registered_owner, monkeypatch):
    def broken():
        raise OSError("fixture registry unavailable")
    monkeypatch.setattr(users, "get_owner", broken)
    assert nx.resolve_principal("house-owner") is None

def test_human_mandate_cannot_write_through_owner_gateway(registered_owner):
    from core.services import nexus_operations
    result = nexus_operations.act(nx.resolve_principal("house-owner"), "owner", "house-owner",
        "shared.file.write", {"workspace_id":"fixture", "path":"x.txt", "content":"not written"})
    assert result["status"] == "error"

def test_read_profile_is_checked_before_even_a_permissive_mutation_handler(registered_owner, monkeypatch):
    from dataclasses import replace
    from core.services import nexus_operations
    called = []
    operation = replace(nexus_operations.OPERATIONS["shared.file.write"], load=lambda *args: called.append(True) or {"status":"ok"})
    monkeypatch.setitem(nexus_operations.OPERATIONS, operation.id, operation)
    result = nexus_operations.act(nx.resolve_principal("house-owner"), "owner", "house-owner", operation.id, {})
    assert result["status"] == "error"
    assert not called
