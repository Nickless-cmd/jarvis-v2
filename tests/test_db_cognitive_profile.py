"""The original DB facade and the extracted profile read and write the same data."""
from core.runtime import db, db_cognitive as legacy, db_cognitive_profile as profile


def test_profile_facades_preserve_complete_fresh_versions(isolated_runtime):
    for name in vars(profile):
        if name.startswith(("_ensure_cognitive_", "get_latest_cognitive_", "list_cognitive_",
                            "upsert_cognitive_", "insert_cognitive_")):
            assert getattr(legacy, name) is getattr(profile, name)
    assert db.get_latest_cognitive_personality_vector() is None
    original = {
        "confidence_by_domain": '{"work":0.93}', "communication_style": '{"tone":"quiet"}',
        "learned_preferences": '["a"]', "recurring_mistakes": '["b"]',
        "strengths_discovered": '["c"]', "current_bearing": "first", "emotional_baseline": '{"v":1}',
    }
    one = db.upsert_cognitive_personality_vector(**original)
    two = legacy.upsert_cognitive_personality_vector(current_bearing="second")
    rows = [{**original, **two, "current_bearing": "second"}, {**original, **one}]
    assert profile.list_cognitive_personality_vectors() == rows
    assert db.get_latest_cognitive_personality_vector() == rows[0]
    assert legacy.get_latest_cognitive_personality_vector() == rows[0]
    assert two["version"] == one["version"] + 1


def test_latest_vector_uses_index_and_same_tie_break_after_upgrade(isolated_runtime):
    with db.connect() as conn:
        profile._ensure_cognitive_personality_vector_table(conn)
        conn.execute("DROP INDEX IF EXISTS idx_personality_version")
        conn.executemany("INSERT INTO cognitive_personality_vectors(vector_id,version,updated_at) VALUES (?,?,?)",
                         [("first", 3, "2026"), ("middle", 1, "2026"), ("last", 3, "2026")])
        query = "SELECT * FROM cognitive_personality_vectors ORDER BY version DESC LIMIT 1"
        expected = profile._personality_vector_from_row(conn.execute(query).fetchone())
        profile._ensure_cognitive_personality_vector_table(conn)
        plan = list(conn.execute("EXPLAIN QUERY PLAN " + query))
        assert any("idx_personality_version" in r[3] for r in plan)
        assert not any("TEMP B-TREE" in r[3] for r in plan)
    assert db.get_latest_cognitive_personality_vector() == expected
    assert [r["vector_id"] for r in db.list_cognitive_personality_vectors()] == ["first", "last", "middle"]


def test_mood_reads_newest_proven_row_beyond_foreign_tail_and_preserves_ties(isolated_runtime, monkeypatch):
    from contextlib import nullcontext
    from core.runtime.db_private_brain import _ensure_private_brain_records_table
    from core.services.cognitive_mood_owner_reader import latest_owner_mood_state, recent_owner_mood_states
    from core.services.run_owner_proof import proven_owner_runs_sql

    with db.connect() as conn:
        _ensure_private_brain_records_table(conn)
        profile._ensure_cognitive_user_emotional_states_table(conn)
        conn.execute("DROP INDEX IF EXISTS idx_mood_created")
        conn.executemany(
            "INSERT INTO visible_runs(run_id,user_id,lane,provider,model,status,finished_at) "
            "VALUES (?,?,'chat','synthetic','test','completed','2026')",
            [("own", " A "), ("foreign", "B"), ("conflict", "A"), ("blank", "A")])
        conn.executemany(
            "INSERT INTO private_brain_records(record_id,record_type,run_id,user_id,created_at,updated_at) "
            "VALUES (?,'test',?,?,'2026','2026')",
            [("c", "conflict", "B"), ("b", "blank", " "), ("p", "private", "A")])
        ids = ["own", "private"] + ["foreign"] * 400 + ["conflict", "blank", "unknown", ""]
        conn.executemany("INSERT INTO cognitive_user_emotional_states(state_id,run_id,created_at) VALUES (?,?,?)",
                         [(str(i), run, "2025" if i < 2 else str(3000 + i)) for i, run in enumerate(ids)])
        conn.commit()
        old = f"SELECT * FROM cognitive_user_emotional_states WHERE run_id IN ({proven_owner_runs_sql(conn)}) "
        old += "ORDER BY created_at DESC, rowid DESC LIMIT 20"
        expected = {o: [dict(r) for r in conn.execute(old, {"owner": o})] for o in ("A", "B", "unknown")}
        profile._ensure_cognitive_user_emotional_states_table(conn)

        class Capture:
            plan = []

            def execute(self, query, *params):
                if "FROM cognitive_user_emotional_states AS" in query:
                    self.plan = [r[3] for r in conn.execute("EXPLAIN QUERY PLAN " + query, *params)]
                return conn.execute(query, *params)

        reader = Capture()
        monkeypatch.setattr(db, "connect", lambda: nullcontext(reader))
        for owner, rows in expected.items():
            assert recent_owner_mood_states(owner) == rows
        assert latest_owner_mood_state("A") == expected["A"][0]
        assert [x["state_id"] for x in expected["A"]] == ["1", "0"]
        assert any("idx_mood_created" in line for line in reader.plan)
        assert not any("TEMP B-TREE" in line for line in reader.plan)
        assert not any("SCAN visible_runs" in line or "SCAN private_brain_records" in line for line in reader.plan)


def test_unscoped_mood_preserves_original_order_for_tied_times(isolated_runtime):
    with db.connect() as conn:
        profile._ensure_cognitive_user_emotional_states_table(conn)
        conn.executemany(
            "INSERT INTO cognitive_user_emotional_states(state_id,detected_mood,created_at) VALUES (?,?,?)",
            [("a", "first", "2026"), ("b", "second", "2026")],
        )
    assert db.get_latest_cognitive_user_emotional_state()["detected_mood"] == "first"
    assert [r["detected_mood"] for r in db.list_cognitive_user_emotional_states()] == ["first", "second"]
