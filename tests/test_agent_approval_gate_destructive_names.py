"""De ti farlige vaerktoejer gates ved navn (destructive); harmloese laesevaerktoejer er uaendrede."""
import pytest

from core.services.agent_approval_gate import requires_approval

TEN = ["send_mail", "send_discord_dm", "webhook_send", "github_create_pr",
       "delete_event", "gmail_modify", "phone_write_file", "override_gate", "skill_import_from_url"]


@pytest.mark.parametrize("name", TEN)
def test_dangerous_tool_requires_approval(name):
    needed, risk = requires_approval(name, {})
    assert needed is True
    assert risk == "destructive"


@pytest.mark.parametrize("name", ["read_file", "find_files", "search", "web_fetch"])
def test_harmless_read_tool_still_ungated(name):
    assert requires_approval(name, {}) == (False, "")


@pytest.mark.parametrize("action", ["list_entities", "get_state"])
def test_home_assistant_read_actions_ungated(action):
    assert requires_approval("home_assistant", {"action": action}) == (False, "")


def test_home_assistant_call_service_gated():
    assert requires_approval("home_assistant", {"action": "call_service"}) == (True, "destructive")


@pytest.mark.parametrize("args", [None, {}, {"action": ""}, {"action": None}, {"action": "new_action"},
                                  {"action": "GET_STATE"}, {"action": ["get_state"]}])
def test_home_assistant_missing_or_unknown_action_fail_closed(args):
    assert requires_approval("home_assistant", args) == (True, "destructive")
