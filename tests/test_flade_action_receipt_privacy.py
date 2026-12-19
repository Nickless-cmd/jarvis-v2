"""Receipt hashes must not expose low-entropy action payloads to DB readers."""
import hashlib
import json

import pytest


@pytest.fixture
def receipt(isolated_runtime, monkeypatch):
    from core.services import flade_action_receipt

    monkeypatch.setenv("JARVISX_AUTH_SECRET", "k" * 64)
    return flade_action_receipt


def _stored(conversation, action):
    from core.runtime.db_core import connect
    with connect() as conn:
        return conn.execute(
            "SELECT payload_hash FROM flade_action_receipts WHERE conversation=? AND action_id=?",
            (conversation, action),
        ).fetchone()[0]


def test_new_receipts_use_scoped_keyed_hash(receipt):
    payload = {"answer": "yes"}
    assert receipt.claim("u", "w", "c", "a", payload)[0] == "claimed"
    assert receipt.claim("u", "w", "c", "b", payload)[0] == "claimed"
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    assert _stored("c", "a") != hashlib.sha256(raw.encode()).hexdigest()
    assert _stored("c", "a").startswith("h1:")
    assert _stored("c", "a") != _stored("c", "b")
    assert receipt.claim("u", "w", "c", "a", payload)[0] == "unknown"
    assert receipt.claim("u", "w", "c", "a", {"answer": "no"})[0] == "conflict"


def test_legacy_digest_is_upgraded_only_after_exact_match(receipt):
    from core.runtime.db_core import connect
    payload = {"answer": "yes"}
    legacy = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False,
                                      separators=(",", ":")).encode()).hexdigest()
    receipt.migrate()
    with connect() as conn:
        conn.execute("INSERT INTO flade_action_receipts VALUES (?, ?, ?, ?, ?, ?)",
                     ("u", "w", "c", "a", legacy, "delivered"))
    assert receipt.claim("u", "w", "c", "a", {"answer": "no"})[0] == "conflict"
    assert _stored("c", "a") == legacy
    assert receipt.claim("u", "w", "c", "a", payload)[0] == "complete"
    assert _stored("c", "a").startswith("h1:")


def test_rotated_secret_never_readmits_action(receipt, monkeypatch):
    assert receipt.claim("u", "w", "c", "a", {"answer": "yes"})[0] == "claimed"
    monkeypatch.setenv("JARVISX_AUTH_SECRET", "z" * 64)
    assert receipt.claim("u", "w", "c", "a", {"answer": "yes"})[0] == "conflict"


def test_missing_durable_key_does_not_create_receipt(receipt, monkeypatch):
    from core.runtime import secrets
    from core.runtime.db_core import connect

    def missing(*_args, **_kwargs):
        raise RuntimeError("key unavailable")

    monkeypatch.setattr(secrets, "read_runtime_key", missing)
    with pytest.raises(RuntimeError):
        receipt.claim("u", "w", "c", "a", {"answer": "yes"})
    with connect() as conn:
        assert not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='flade_action_receipts'"
        ).fetchone()
