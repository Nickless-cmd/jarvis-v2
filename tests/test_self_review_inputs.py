"""Self review skal læse de kolonner visible_runs faktisk har."""
from core.runtime.db import connect
from core.runtime.db_visible import ensure_visible_tables
from core.services import self_review_unified as sr


def test_review_laeser_runs_uden_at_kopiere_samtaletekst(isolated_runtime):
    with connect() as conn:
        ensure_visible_tables(conn)
        conn.execute(
            "INSERT INTO visible_runs (run_id, lane, provider, model, status, started_at, "
            "finished_at, text_preview, user_id) VALUES "
            "('r1','primary','p','m','failed','2026-12-10T10:00:00+00:00','','privat svar','anden')"
        )
        conn.commit()
    inputs = sr._gather_review_inputs()
    assert [r["run_id"] for r in inputs["recent_runs"]] == ["r1"]
    assert inputs["recent_failures"] == 1
    prompt = sr._build_review_prompt(inputs)
    assert "- [failed] 2026-12-10T10:00:00" in prompt
    assert "privat svar" not in prompt
