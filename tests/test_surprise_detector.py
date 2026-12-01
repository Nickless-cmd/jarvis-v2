from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest

import core.services.surprise_detector as sd
from core.runtime import db_approval_bridge as bridge


@pytest.fixture
def env(tmp_path, monkeypatch):
    import core.runtime.db_core as dbc
    monkeypatch.setattr(dbc, "DB_PATH", tmp_path / "t.db", raising=False)
    published = []
    monkeypatch.setattr(sd, "_publish", lambda k, s, d=None: published.append((k, d)))
    store = {}
    monkeypatch.setattr(sd, "load_json", lambda k, d=None: store.get(k, d))
    monkeypatch.setattr(sd, "save_json", lambda k, v: store.__setitem__(k, v))
    return store, published


def _card(store, aid, age_min):
    created = (datetime.now(UTC) - timedelta(minutes=age_min)).isoformat()
    store.setdefault("pending_approvals", {})[aid] = {
        "created_at": created, "tool_name": "bash"}
    return created


def _claim(aid, age_min, ttl_s, state=bridge.PENDING):
    created = datetime.now(UTC) - timedelta(minutes=age_min)
    with bridge.connect() as conn:
        bridge._ensure(conn)
        conn.execute(
            "INSERT INTO approval_claims (approval_id, tool_name, invocation_digest, "
            "state, created_at, expires_at) VALUES (?,?,?,?,?,?)",
            (aid, "bash", "d", state, created.isoformat(),
             (created + timedelta(seconds=ttl_s)).isoformat()))


def test_expired_card_does_not_fire(env):
    store, pub = env
    _card(store, "a1", 70)
    _claim("a1", 70, 3600)  # udloebet for 10 min siden
    assert sd._check_approval_starvation() == 0
    assert pub == []


def test_settled_claim_does_not_fire(env):
    store, pub = env
    _card(store, "a2", 30)
    _claim("a2", 30, 3600, state=bridge.EXPIRED)
    assert sd._check_approval_starvation() == 0


def test_live_pending_over_threshold_fires(env):
    store, pub = env
    _card(store, "a3", 30)
    _claim("a3", 30, 3600)
    assert sd._check_approval_starvation() == 1
    assert pub and pub[0][1]["approval_id"] == "a3"


def test_live_pending_under_threshold_silent(env):
    store, pub = env
    _card(store, "a4", 5)
    _claim("a4", 5, 3600)
    assert sd._check_approval_starvation() == 0
