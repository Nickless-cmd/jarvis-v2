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
