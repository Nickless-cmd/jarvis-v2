import sqlite3


def test_visible_self_state_excludes_unmeasured_goals(monkeypatch):
    from core.services import visible_self_state_summary as summary

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE long_horizon_goals (title TEXT, progress_pct INTEGER, progress_measured INTEGER, updated_at TEXT, status TEXT)")
    conn.execute("INSERT INTO long_horizon_goals VALUES ('measured', 60, 1, '', 'active')")
    conn.execute("INSERT INTO long_horizon_goals VALUES ('unknown', 0, 0, '', 'active')")
    monkeypatch.setattr(summary, "connect", lambda: conn)
    result = summary._goals_summary()
    assert result["avg_progress_pct"] == 60 and result["measured_count"] == 1
    conn.execute("UPDATE long_horizon_goals SET progress_measured=0")
    result = summary._goals_summary()
    assert result["avg_progress_pct"] is None and result["measured_count"] == 0
