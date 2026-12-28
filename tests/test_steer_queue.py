"""Integration with the isolated runtime_state_kv database."""


def test_recovery_keeps_pending_only_within_the_original_session(isolated_runtime):
    from core.services.visible_runs_sections import steer_queue as queue

    key = "visible_runs.control.recovered"
    first = {"session_id": "a", "active": True, "started_at": "2026-01-01"}
    queue.store_control(key, first)
    assert queue.append(key, "one", session="a", owner="user", attempt="send:1")
    queue.store_control(key, {**first, "started_at": "2026-01-02"})
    assert [entry["content"] for entry in queue.consume(key)] == ["one"]
    assert queue.append(key, "two", session="a", owner="user", attempt="send:2")
    other = {**first, "session_id": "b", "started_at": "2026-01-03"}
    queue.store_control(key, {**other, "steers": [{"content": "stale"}]})
    assert not queue.append(key, "late", session="a", owner="user", attempt="send:3")
    assert queue.consume(key) == []
    assert queue.append(key, "new", session="b", owner="user", attempt="send:2")
    assert [entry["content"] for entry in queue.consume(key)] == ["new"]
