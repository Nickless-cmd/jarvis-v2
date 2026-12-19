"""Private provider execution scope for the disconnected classified pilot."""
from contextvars import ContextVar

private_provider_call = ContextVar('private_classified_provider_call', default=False)
