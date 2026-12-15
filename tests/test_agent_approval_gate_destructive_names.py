"""De ti farlige vaerktoejer gates ved navn (destructive); harmloese laesevaerktoejer er uaendrede."""
import pytest

from core.services.agent_approval_gate import requires_approval

TEN = ["send_mail", "send_discord_dm", "webhook_send", "github_create_pr", "home_assistant",
       "delete_event", "gmail_modify", "phone_write_file", "override_gate", "skill_import_from_url"]


@pytest.mark.parametrize("name", TEN)
def test_dangerous_tool_requires_approval(name):
    needed, risk = requires_approval(name, {})
    assert needed is True
    assert risk == "destructive"


@pytest.mark.parametrize("name", ["read_file", "find_files", "search", "web_fetch"])
def test_harmless_read_tool_still_ungated(name):
    assert requires_approval(name, {}) == (False, "")
