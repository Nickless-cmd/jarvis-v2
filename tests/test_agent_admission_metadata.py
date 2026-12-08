"""Admission metadata reports decisions; it must never change authority."""
import pytest
from core.services import agent_admission_metadata as admission


@pytest.mark.parametrize("requested", [None, 0, -1, 16000, 60000])
def test_reporting_never_raises_the_effective_budget(requested):
    report = admission.budget_view(16000, requested)
    assert report["effective_tokens"] == 16000
    assert report["adjusted"] is (requested == 60000)
    if requested == 60000:
        assert report["requested_tokens"] == 60000 and report["reason"]


def test_replay_preserves_first_admission_even_after_failover(monkeypatch):
    from core.runtime import db_agent_route
    first = {"route_source": "explicit", "provider": "claude-cli", "model": "sonnet",
             "budget": {"effective_tokens": 16000}}
    latest = {"route_source": "agent_pool", "provider": "other", "model": "other"}
    monkeypatch.setattr(db_agent_route, "attempts_for_assignment",
                        lambda aid: [{"decision": first}, {"decision": latest}])
    report = admission.replay_route("asg-test")
    assert (report["provider"], report["model"]) == ("claude-cli", "sonnet")
    assert report["budget"] == first["budget"]
    assert "substitution" not in first  # projection must not rewrite durable input


@pytest.mark.parametrize("provider,checks", [
    ("claude-cli", "before_retry"), ("codex-cli", "before_retry"),
    ("agy-cli", "before_retry"), ("copilot-premium", "between_tool_rounds_and_before_retry"),
])
def test_accounting_threshold_never_claims_a_verified_provider_ceiling(provider, checks):
    info = admission.budget_enforcement(provider)
    assert info["hard_token_cap"] is False
    assert info["provider_token_limit"] is None
    assert info["provider_token_limit_status"] == "not_verified"
    assert info["checks"] == checks
    assert info["warning"]
