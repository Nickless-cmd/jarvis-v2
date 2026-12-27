"""Ownership evidence at the shared boundary of the two tool-event readers."""
import pytest

from core.services.prompt_tool_events import tool_event_matches_prompt


def matches(payload, *, owners=("account-a", "alias-a"), workspace="space-a"):
    return tool_event_matches_prompt(payload, owner_ids=owners, workspace=workspace)


def test_matching_receipt_and_legacy_alias_need_no_session_fallback():
    assert matches({"owner": "account-a", "workspace": "space-a"})
    assert matches({"user_id": "alias-a"})
    assert matches({
        "owner": "account-a", "user_id": "alias-a",
        "workspace": "space-a", "workspace_name": "space-a",
    })


@pytest.mark.parametrize("payload", [
    None,
    "account-a",
    {},
    {"session_id": "session-a", "workspace": "space-a"},
    {"owner": "account-b", "workspace": "space-a"},
    {"owner": "account-a", "user_id": "account-b"},
    {"owner": "account-b", "user_id": "account-a"},
    {"owner": "account-a", "user_id": None},
    {"owner": "account-a", "workspace": "space-b"},
    {"user_id": "account-a", "workspace": "space-a", "workspace_name": "space-b"},
])
def test_unbound_malformed_or_conflicting_proof_is_excluded(payload):
    assert not matches(payload)


@pytest.mark.parametrize("marker", ["", "  ", "UKENDT", "unknown", " Unknown "])
def test_placeholder_is_not_an_identity_even_when_the_reader_has_the_same_marker(marker):
    assert not matches({"user_id": marker}, owners=(marker,))


def test_unscoped_reader_cannot_consume_a_valid_receipt():
    receipt = {"owner": "account-a"}
    assert not matches(receipt, owners=())
    assert not matches(receipt, workspace="")
