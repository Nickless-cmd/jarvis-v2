"""Connection-bound render reports reject anything but a stamped bearer."""
from types import SimpleNamespace

from core.services.flade_ack_authority import record_scoped


def _scope():
    return SimpleNamespace(principal="p1", workspace="w1", session="s1", run="r1")


def test_non_bearer_authorization_is_rejected():
    scope = _scope()
    assert record_scoped("Basic abc", scope, "conn-1", None, "rendered", None) == "rejected"
    assert record_scoped(None, scope, "conn-1", None, "rendered", None) == "rejected"
    assert record_scoped("Bearer", scope, "conn-1", None, "rendered", None) == "rejected"


def test_invalid_bearer_fails_closed():
    scope = _scope()
    assert record_scoped("Bearer not-a-real-token", scope, "conn-1", None, "rendered", None) == "rejected"
