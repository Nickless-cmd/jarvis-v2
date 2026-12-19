"""Private provider execution scope for the disconnected classified pilot."""
from core.services.routine_classified_provider_scope import private_provider_call


def test_default_is_false_and_scope_is_context_local():
    assert private_provider_call.get() is False
    token = private_provider_call.set(True)
    try:
        assert private_provider_call.get() is True
    finally:
        private_provider_call.reset(token)
    assert private_provider_call.get() is False
