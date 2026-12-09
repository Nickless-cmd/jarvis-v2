from core.services import self_review_unified as sr
from core.runtime.db import connect

def test_scoped_reviews_do_not_enter_global_contradiction_or_continuity(isolated_runtime):
    sr._ensure_table()
    with connect() as conn:
        conn.execute("INSERT INTO cognitive_self_reviews(period,lessons_json,created_at) VALUES ('reaction-scoped','private','2099-01-01T00:00:00+00:00')")
        conn.commit()
    from core.services.contradiction_engine import _fetch_recent_self_reviews
    assert _fetch_recent_self_reviews()==[]
    assert sr.list_self_reviews()==[]
