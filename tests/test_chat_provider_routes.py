"""Provider-valg: rolle-bevidst override og visible-baner."""
from apps.api.jarvis_api.routes import chat  # noqa: F401  (loads the shared router first)
from apps.api.jarvis_api.routes import chat_provider_routes as pr


class _U:
    def __init__(self, role):
        self.role = role


def test_member_is_pinned_to_ollama_pro_when_model_mentions_pro(monkeypatch):
    monkeypatch.setattr("core.identity.users.find_user_by_discord_id", lambda uid: _U("member"))
    assert pr._resolve_visible_target("123", "deepseek", "deepseek-v4-pro") == (
        "ollama", "deepseek-v4-pro:cloud")


def test_member_without_pro_hint_gets_flash(monkeypatch):
    monkeypatch.setattr("core.identity.users.find_user_by_discord_id", lambda uid: _U("member"))
    assert pr._resolve_visible_target("123", "deepseek", "") == (
        "ollama", "deepseek-v4.1-flash:cloud")


def test_unknown_uid_is_treated_as_member(monkeypatch):
    monkeypatch.setattr("core.identity.users.find_user_by_discord_id", lambda uid: None)
    assert pr._resolve_visible_target("999", "deepseek", "") == (
        "ollama", "deepseek-v4.1-flash:cloud")


def test_owner_with_no_provider_falls_back_to_global_config():
    assert pr._resolve_visible_target(None, "", "") == ("", "")


def test_owner_ollama_defaults_to_flash():
    assert pr._resolve_visible_target(None, "ollama", "") == (
        "ollama", "deepseek-v4.1-flash:cloud")


def test_owner_copilot_gpt4_is_substituted_for_the_global_model(monkeypatch):
    settings = type("S", (), {"visible_model_name": "gpt-5-mini"})()
    monkeypatch.setattr("core.runtime.settings.load_settings", lambda: settings)
    assert pr._resolve_visible_target(None, "github-copilot", "gpt-4o") == (
        "github-copilot", "gpt-5-mini")


def test_visible_lanes_are_only_visible_and_local():
    assert pr.SYNLIGE_BANER == frozenset({"visible", "local"})


def test_capable_providers_include_the_local_lane():
    capable = pr._visible_capable_providers()
    assert {"ollama", "github-copilot", "openai-codex"} <= capable
