"""Trinity reads counters for the existing candidates in their original order."""

from core.services import central_trinity as t


def test_trinity_reads_only_mature_keys_without_changing_the_latest_40(monkeypatch):
    import sqlite3
    import contextlib
    from core.runtime import db

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    monkeypatch.setattr(db, "connect", lambda: contextlib.nullcontext(conn))
    monkeypatch.setattr(t, "_is_enforced", lambda: False)
    conn.execute("CREATE TABLE central_hypotheses (hyp_id, statement, confidence, "
                 "grounded_samples, sample_size, status, created_at)")
    t._ensure_table()
    conn.executemany("INSERT INTO trinity_affirmations(pattern_key, affirm_count) VALUES (?,?)",
                     [(f"hyp:{i}", i) for i in range(3100)] + [(None, 4444)])
    conn.executemany("INSERT INTO central_hypotheses VALUES (?,?,?,3,5,'active',?)",
                     [(str(i), f"candidate {i}", .93, i) for i in range(41)])
    conn.execute("UPDATE central_hypotheses SET grounded_samples=2 WHERE created_at=33")
    conn.execute("UPDATE central_hypotheses SET hyp_id=? WHERE created_at=40", ("' OR 1=1 --",))
    conn.execute("UPDATE trinity_affirmations SET affirm_count=164, contradiction_count=3 "
                 "WHERE pattern_key='hyp:39'")
    conn.commit()
    original = t._ledger
    with monkeypatch.context() as mpatch:
        mpatch.setattr(t, "_ledger", lambda *args, **kw: original())
        expected = t.build_trinity_surface()
    assert len(expected["affirmations"]) == 39 and expected["summary"]["near_key"] == 1
    assert expected["affirmations"][0]["track_record"] == {"affirmations": 0, "contradictions": 0}
    assert expected["affirmations"][1]["track_record"] == {"affirmations": 164, "contradictions": 3}
    assert expected["affirmations"][-1]["pattern_key"] == "hyp:1"
    fetched = []
    def row_factory(cursor, row):
        if cursor.description[0][0] == "pattern_key":
            fetched.append(row[0])
        return sqlite3.Row(cursor, row)
    conn.row_factory = row_factory
    try:
        assert t.build_trinity_surface() == expected
        assert len(fetched) == 38
        assert set(fetched) == {f"hyp:{i}" for i in range(1, 40) if i != 33}
        conn.execute("UPDATE trinity_affirmations SET affirm_count=166 WHERE pattern_key='hyp:39'")
        assert t.assess_affirmations()[1]["progress_to_key"] == "166/150"
        # A low SQLite parameter limit must not silently reset streaks.
        conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 4)
        assert t.assess_affirmations()[1]["progress_to_key"] == "166/150"
        conn.execute("UPDATE central_hypotheses SET grounded_samples=0")
        fetched.clear()
        assert not t.build_trinity_surface()["active"] and not fetched
    finally:
        conn.close()
