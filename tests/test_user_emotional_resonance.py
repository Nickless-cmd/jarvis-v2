"""The resonance surface uses the current owner's proven mood rows."""
from __future__ import annotations

from uuid import uuid4


def test_resonance_surface_never_uses_another_owners_newer_mood(isolated_runtime):
    from core.identity.workspace_context import reset_context, set_context
    from core.runtime.db import connect
    from core.runtime.db_cognitive import _ensure_cognitive_user_emotional_states_table
    from core.services.user_emotional_resonance import build_user_emotional_resonance_surface

    with connect() as conn:
        _ensure_cognitive_user_emotional_states_table(conn)
        for owner, when in (("res-a", "2026-12-26T01:00:00Z"),
                            ("res-b", "2026-12-26T02:00:00Z")):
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
        conn.commit()

    for owner, other in (("res-a", "res-b"), ("res-b", "res-a")):
        token = set_context(workspace_name=f"ws-{owner}", user_id=owner, role="member")
        try:
            surface = build_user_emotional_resonance_surface()
        finally:
            reset_context(token)
        assert surface["current"]["detected_mood"] == f"mood-{owner}"
        assert f"mood-{other}" not in str(surface)

    token = set_context(workspace_name="ws-unknown", user_id="", role="member")
    try:
        assert build_user_emotional_resonance_surface()["current"] is None
    finally:
        reset_context(token)
