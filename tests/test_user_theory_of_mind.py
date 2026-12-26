"""The prompt theory of mind reads only the current owner's proven mood."""
from __future__ import annotations

from uuid import uuid4


def test_mental_model_omits_foreign_and_unowned_moods(isolated_runtime):
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime.db import connect
    from core.runtime.db_cognitive import _ensure_cognitive_user_emotional_states_table
    from core.services.user_theory_of_mind import build_user_mental_model

    with connect() as conn:
        _ensure_cognitive_user_emotional_states_table(conn)
        for owner, when in (("mind-a", "2026-12-26T01:00:00Z"),
                            ("mind-b", "2026-12-26T02:00:00Z")):
            run = f"run-{owner}"
            conn.execute(
                "INSERT INTO visible_runs "
                "(run_id, lane, provider, model, status, finished_at, user_id) "
                "VALUES (?, 'chat', 'synthetic', 'synthetic', 'completed', ?, ?)",
                (run, when, owner),
            )
            conn.execute(
                "INSERT INTO cognitive_user_emotional_states "
                "(state_id, detected_mood, run_id, created_at) VALUES (?, ?, ?, ?)",
                (f"mood-{uuid4().hex}", f"mood-{owner}", run, when),
            )
        conn.execute(
            "INSERT INTO cognitive_user_emotional_states "
            "(state_id, detected_mood, run_id, created_at) VALUES (?, 'mood-unknown', '', ?)",
            (f"mood-{uuid4().hex}", "2026-12-26T03:00:00Z"),
        )
        conn.commit()

    for owner, other in (("mind-a", "mind-b"), ("mind-b", "mind-a")):
        token = set_context(workspace_name=f"ws-{owner}", user_id=owner, role="member")
        try:
            model = build_user_mental_model()
        finally:
            reset_context(token)
        assert model["current_state"]["mood"] == f"mood-{owner}"
        assert f"mood-{other}" not in str(model)
        assert "mood-unknown" not in str(model)
