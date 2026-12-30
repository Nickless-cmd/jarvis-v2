from __future__ import annotations


def test_count_filters_by_auth_profile(isolated_runtime):
    from core.runtime.db_cheap_provider import (
        record_cheap_provider_invocation,
        count_cheap_provider_invocations,
    )

    record_cheap_provider_invocation(
        provider="groq", status="ok", auth_profile="default"
    )
    record_cheap_provider_invocation(
        provider="groq", status="ok", auth_profile="account2"
    )
    since = "1970-01-01"
    assert (
        count_cheap_provider_invocations(
            provider="groq", since=since, auth_profile="default"
        )
        == 1
    )
    assert (
        count_cheap_provider_invocations(
            provider="groq", since=since, auth_profile="account2"
        )
        == 1
    )
    # no filter => counts both (backward compat)
    assert count_cheap_provider_invocations(provider="groq", since=since) == 2


def test_old_signature_gets_stable_public_identifiers(isolated_runtime):
    from core.runtime.db_cheap_provider import record_cheap_provider_invocation

    row = record_cheap_provider_invocation(provider="groq", status="ok")

    assert row["invocation_id"]
    assert row["correlation_id"]
    assert row["attempt"] == 1


def test_profile_quota_uses_covering_index_and_live_cutoffs(isolated_runtime):
    from core.runtime import db_cheap_provider as cheap
    from core.runtime.db import connect
    from datetime import UTC, datetime, timedelta

    now = datetime.now(UTC)
    minute = (now - timedelta(minutes=1)).isoformat()
    day = (now - timedelta(days=1)).isoformat()
    old = (now - timedelta(days=1, microseconds=1)).isoformat()
    with connect() as db:
        cheap._ensure_invocation_schema(db)
        db.execute("DROP INDEX IF EXISTS idx_cheap_invocation_profile_window")
        db.executemany("INSERT INTO cheap_provider_invocations(provider,lane,auth_profile,status,created_at) "
                       "VALUES (?,?,?,?,?)", [
                           ("p", "cheap", "one", "ok", minute), ("p", "cheap", "one", "failed", day),
                           ("p", "cheap", "one", "ok", old), ("p", "cheap", "two", "ok", minute),
                           ("p", "visible", "one", "ok", minute), ("q", "cheap", "one", "ok", minute)])
        cheap._create_invocation_schema(db)
        plan = list(db.execute("EXPLAIN QUERY PLAN SELECT COUNT(*) FROM cheap_provider_invocations "
                               "WHERE provider=? AND lane=? AND created_at>=? AND auth_profile=?",
                               ("p", "cheap", day, "one")))
        assert any("COVERING INDEX idx_cheap_invocation_profile_window" in row[3] for row in plan)

    count = cheap.count_cheap_provider_invocations
    assert count(provider="p", auth_profile="one", since=day) == 2
    assert count(provider="p", auth_profile="one", since=minute) == 1
    assert count(provider="p", auth_profile="two", since=minute) == 1
    assert count(provider="p", since=day) == 3
    assert count(provider="p", auth_profile="one", since=day, status="ok") == 1
    cheap.record_cheap_provider_invocation(provider="p", model="other", status="ok", auth_profile="one")
    assert count(provider="p", auth_profile="one", since=minute) == 2
