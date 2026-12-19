"""Scoped ledger ciphertext reveal refuses without a verified account and key."""
from __future__ import annotations

import pytest

from core.runtime.session_ledger_safe_reveal import reveal_stamped_event


def _encrypted(monkeypatch):
    from core.services import chat_crypto

    monkeypatch.setattr(chat_crypto, "er_krypteret", lambda v: isinstance(v, str) and v.startswith("enc:"))


def test_non_message_event_is_returned_unchanged():
    event = {"kind": "tool", "payload": {"content": "enc:v1:abc"}}
    assert reveal_stamped_event("s1", event) is event


def test_plain_message_is_returned_unchanged(monkeypatch):
    _encrypted(monkeypatch)
    event = {"kind": "message", "payload": {"content": "hej"}}
    assert reveal_stamped_event("s1", event) is event


def test_owner_mismatch_raises(monkeypatch):
    _encrypted(monkeypatch)
    event = {
        "kind": "message",
        "session_owner": "u1",
        "session_workspace": "w1",
        "payload": {"content": "enc:v1:abc", "user_id": "u2", "workspace_name": "w1"},
    }
    with pytest.raises(RuntimeError, match="session key unavailable"):
        reveal_stamped_event("s1", event)


def test_missing_owner_raises(monkeypatch):
    _encrypted(monkeypatch)
    event = {"kind": "message", "payload": {"content": "enc:v1:abc", "user_id": "u1", "workspace_name": "w1"}}
    with pytest.raises(RuntimeError, match="session key unavailable"):
        reveal_stamped_event("s1", event)
