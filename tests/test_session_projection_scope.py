"""Validate stamped ledger provenance under the projection write lock."""
from __future__ import annotations

import pytest

from core.services.session_projection_scope import prepare_current_event, require_current_event


def test_prepare_returns_none_without_generation():
    assert prepare_current_event({"session_generation": None}) is None


def test_prepare_rejects_missing_event_id():
    with pytest.raises(RuntimeError, match="session event changed"):
        prepare_current_event({"session_generation": 1, "session_id": "s1", "seq": 1})


def test_prepare_rejects_non_positive_seq():
    with pytest.raises(RuntimeError, match="session event changed"):
        prepare_current_event({"session_generation": 1, "session_id": "s1", "event_id": "e1", "seq": 0})


def test_require_current_event_ignores_unstamped():
    require_current_event(None, {"session_generation": None}, None)


class _Conn:
    in_transaction = False


def test_require_current_event_requires_transaction():
    event = {"session_generation": 1, "session_owner": "u1", "seq": 1, "session_id": "s1", "event_id": "e1"}
    with pytest.raises(RuntimeError, match="session generation changed"):
        require_current_event(_Conn(), event, None)


def test_require_current_event_rejects_non_int_generation():
    event = {"session_generation": "1", "session_owner": "u1", "seq": 1, "session_id": "s1", "event_id": "e1"}
    with pytest.raises(RuntimeError, match="session generation changed"):
        require_current_event(_Conn(), event, None)
