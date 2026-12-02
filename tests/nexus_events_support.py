"""Shared fixtures and fakes for the Nexus MCP Events tests: real persistence in a temp dir, and a fake ChatGPT
callback that VERIFIES every signature with the subscriber's own secret."""
from __future__ import annotations

import base64
import json
import socket
import time

import pytest

from core.runtime import state_store
from core.services import nexus_collaboration as nx
from core.services.nexus_events import callback_guard, emit, signing, subscriptions

SECRET = "whsec_" + base64.b64encode(bytes(range(32))).decode()  # pragma: allowlist secret
OTHER_SECRET = "whsec_" + base64.b64encode(bytes(range(1, 33))).decode()  # pragma: allowlist secret
URL = "https://hooks.example.com/mcp-events/cb_1"
PUBLIC = lambda host, port, type=0: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("52.6.94.121", port))]  # noqa: E731
INTERNAL = lambda host, port, type=0: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.39", port))]  # noqa: E731
T0 = time.time()  # subscriptions are created on the real clock, so the tests run on it too


@pytest.fixture(autouse=True)
def isolated_state(tmp_path, monkeypatch):
    monkeypatch.setattr(state_store, "_STATE_DIR", tmp_path)
    monkeypatch.setattr(callback_guard, "validate_callback",
                        lambda url, resolver=PUBLIC, _real=callback_guard.validate_callback: _real(url, resolver=resolver))
    return tmp_path


class Receiver:
    """A fake ChatGPT callback. Answers the handshake and verifies every delivery's signature."""

    def __init__(self, secret=SECRET, *, status=200, answer_challenge=True, raises=None):
        self.secret, self.status, self.answer_challenge, self.raises = secret, status, answer_challenge, raises
        self.calls: list[dict] = []

    def __call__(self, target, headers, body):
        if self.raises:
            raise self.raises
        payload = json.loads(body)
        self.calls.append({"target": target, "headers": headers, "body": body, "payload": payload,
                           "verified": signing.verify(self.secret, headers, body, now=float(headers["webhook-timestamp"]))})
        if payload.get("type") == "verification":
            return (200, json.dumps({"challenge": payload["challenge"]}).encode()) if self.answer_challenge else (200, b"{}")
        return self.status, b""

    @property
    def deliveries(self):
        return [c for c in self.calls if c["payload"].get("type") != "verification"]


def mandate(principal="external:chatgpt"):
    m = nx.resolve_external(principal)
    assert m is not None
    return m


def params(**over):
    base = {"name": "nexus.message.created", "arguments": {"thread_id": "thr_1"},
            "delivery": {"mode": "webhook", "url": URL, "secret": SECRET}, "ttlMs": 3_600_000}
    base.update(over)
    return base


def subscribe(rx=None, **over):
    return subscriptions.subscribe(mandate(), params(**over), post=rx or Receiver(), resolver=PUBLIC)


def payload(**over):
    base = {"message_id": "msg_1", "thread_id": "thr_1", "message_type": "question", "priority": "normal",
            "sender_principal": "jarvis", "correlation_id": "cor_1", "created_at": "2026-12-02T20:00:00Z"}
    base.update(over)
    return base



def _queued(rx=None, **over):
    rx = rx or Receiver()
    subscribe(rx, **over)
    emit.emit("nexus.message.created", "external:chatgpt", payload(), dedupe_key="msg_1", now=T0)
    return rx


