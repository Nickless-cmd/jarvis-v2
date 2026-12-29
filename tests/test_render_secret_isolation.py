"""Token signing and render proof must share the per-test runtime path."""
import pytest


@pytest.mark.parametrize("iteration", [1, 2])
def test_render_and_token_share_isolated_runtime(isolated_runtime, monkeypatch, iteration):
    from core.runtime import jarvisx_auth, secrets

    monkeypatch.delenv("JARVISX_AUTH_SECRET", raising=False)
    assert jarvisx_auth._SETTINGS_FILE == isolated_runtime.config.SETTINGS_FILE
    assert secrets.SETTINGS_FILE == isolated_runtime.config.SETTINGS_FILE
    # Compare only the outcome. Never expose a generated key in pytest output.
    key = jarvisx_auth._read_secret()
    matched = secrets.read_runtime_key("jarvisx_auth_secret") == key
    assert matched
