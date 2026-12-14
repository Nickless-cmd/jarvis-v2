from core.services import tool_router_runtime as trr


def test_run_once_reports_embedding_warmup_without_threshold_theater(monkeypatch):
    monkeypatch.setattr("core.services.tool_embeddings.warmup_all", lambda: 42)

    out = trr.run_once()

    assert out["embeddings_warmed"] == 42
    assert set(out) == {"started_at", "embeddings_warmed", "finished_at"}
