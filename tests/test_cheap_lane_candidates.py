"""Preserve registry and static candidates, auth reuse, ordering and profile rotation."""
from unittest.mock import Mock, call

from core.services import cheap_provider_runtime_selection as select
from core.services import cheap_lane_timing as timing


def test_candidate_builder_preserves_profile_order_and_never_resurrects_disabled_slots(
    isolated_runtime, monkeypatch,
):
    registry = {
        "providers": [{"provider": "p"}, {"provider": "off", "enabled": False}],
        "models": [{"provider": "p", "model": "chosen", "lane": "cheap", "routing_bias": 0.3},
                   {"provider": "p", "model": "removed", "lane": "cheap", "enabled": False}],
    }
    settings = {"priority": 2, "rpm_limit": 8, "daily_limit": 120,
                "static_models": ["chosen", "removed", "extra"]}
    auth = Mock(return_value=True)
    profiles = Mock(return_value=["default", "account2"])
    monkeypatch.setattr(select, "load_provider_router_registry", lambda: registry)
    monkeypatch.setattr(select, "CHEAP_PROVIDER_DEFAULTS", {"p": settings, "off": settings})
    monkeypatch.setattr(select, "provider_runtime_defaults", lambda p: settings)
    monkeypatch.setattr(select, "provider_auth_ready", auth)
    monkeypatch.setattr(select, "_flag_multiprofile", lambda: True)
    monkeypatch.setattr(select, "_flag_profile_roundrobin", lambda: True)
    monkeypatch.setattr(select, "_PROFILE_RR", {"p": 1})
    monkeypatch.setattr("core.services.auth_profile_scan.ready_profiles_for", profiles)
    base = dict(provider="p", active=True, lane="cheap", auth_mode="", base_url="",
                credentials_ready=True, priority=2, rpm_limit=8, daily_limit=120,
                daily_neurons=None, updated_at="")
    expected = [
        dict(base, auth_profile=account, **params)
        for params in (dict(model="chosen", routing_bias=0.3, source="provider-router-registry"),
                       dict(model="extra", source="provider-defaults-static-models"))
        for account in ("account2", "default")
    ]
    token = timing.begin()
    try:
        actual = select._configured_cheap_candidates(include_public_proxy=True)
    finally:
        sample = timing.finish(token)
    assert actual == expected
    assert profiles.call_args_list == [call("p")]
    assert auth.call_args_list == [call(provider="p", auth_profile=p) for p in ("account2", "default")]
    assert select._PROFILE_RR == {"p": 1}
    calls = {step[0]: step[1] for step in sample.rows()}
    assert calls["profiles"] == calls["registry_models"] == calls["static_models"] == 1
    assert calls["auth_ready"] == 2
    assert select._configured_cheap_candidates(include_public_proxy=True) == expected
