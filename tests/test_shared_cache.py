"""An expired quota must be recomputed, with no DELETE before its replacement."""
from datetime import datetime, timedelta, timezone

import pytest

from core.runtime.db import connect
from core.services import shared_cache
from core.services.weighted_slot_health import decode_state_metadata, quota_snapshot


def test_readiness_scope_never_reuses_db_schema_after_replacement(isolated_runtime, monkeypatch, tmp_path):
    import sqlite3
    from contextlib import closing
    from core.runtime import db

    key = "cheap_lane:quota:example/m/default"
    with closing(sqlite3.connect(tmp_path / "first")) as a, closing(sqlite3.connect(tmp_path / "second")) as b:
        monkeypatch.setattr(db, "connect", lambda: a)
        with shared_cache.quota_schema_scope():
            shared_cache.set(key, {"n": 1}, ttl_seconds=1)
            assert shared_cache.get(key) == {"n": 1}
            a.execute("DROP TABLE shared_cache")
            shared_cache.set(key, {"n": 2}, ttl_seconds=1)
            assert shared_cache.get(key) == {"n": 2}
            monkeypatch.setattr(db, "connect", lambda: b)
            assert shared_cache.get(key) is None
            shared_cache.set(key, {"n": 3}, ttl_seconds=1)
            assert shared_cache.get(key) == {"n": 3}
    assert shared_cache._quota_schema.proof is None


def test_expired_quota_refreshed_in_place_and_failed_refresh_stays_expired(isolated_runtime):
    key = "test:quota:p/m/a"
    candidate = {"provider": "p", "model": "m", "auth_profile": "a",
                 "rpm_limit": 4, "daily_limit": 15}
    calls = []

    def count(*, provider, since, auth_profile):
        assert (provider, auth_profile) == ("p", "a")
        calls.append(since)
        return 2 if len(calls) % 2 else 15

    def read(state):
        return quota_snapshot(candidate, get_state=state, count_invocations=count,
                              decode_metadata=decode_state_metadata, cache_prefix="test:quota:",
                              cache_ttl_seconds=2, reset_hours=24)

    def expire():
        with connect() as db:
            db.execute("UPDATE shared_cache SET expires_at=1 WHERE cache_key=?", (key,))

    shared_cache.set(key, {"blocked": False, "status": "ready"}, ttl_seconds=2)
    expire()
    with connect() as db:
        db.execute("CREATE TABLE quota_deletes(k TEXT)")
        db.execute("CREATE TRIGGER quota_deleted AFTER DELETE ON shared_cache "
                   "BEGIN INSERT INTO quota_deletes VALUES (OLD.cache_key); END")
    result = read(lambda **kw: {})
    assert result["blocked"] and result["status"] == "daily-exhausted"
    assert result["requests_last_minute"] == 2 and result["requests_last_day"] == 15
    assert datetime.fromisoformat(calls[0]) - datetime.fromisoformat(calls[1]) == timedelta(hours=23, minutes=59)
    assert shared_cache.get(key) == result
    assert read(lambda **kw: pytest.fail("fresh quota reloaded")) == result
    assert len(calls) == 2
    with connect() as db:
        assert not db.execute("SELECT 1 FROM quota_deletes WHERE k=?", (key,)).fetchone()
        assert db.execute("SELECT expires_at-created_at FROM shared_cache WHERE cache_key=?",
                          (key,)).fetchone()[0] == pytest.approx(2)
    expire()

    def failure(**kw):
        raise RuntimeError("unavailable")

    with pytest.raises(RuntimeError, match="unavailable"):
        read(failure)
    assert shared_cache.get(key) is None
    with connect() as db:
        assert db.execute("SELECT COUNT(*) FROM quota_deletes WHERE k=?", (key,)).fetchone()[0] == 1
    future = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    result = read(lambda **kw: {"cooldown_until": future})
    assert result["blocked"] and result["status"] == "cooldown-active"
