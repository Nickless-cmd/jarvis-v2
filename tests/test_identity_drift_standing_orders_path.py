"""side-fe8f62e827: drift-vagten målte shared/STANDING_ORDERS.md (død kopi)."""
from core.services import identity_drift_daemon as d


def test_standing_orders_drift_reads_owner_workspace(tmp_path, monkeypatch):
    shared, ws = tmp_path / "shared", tmp_path / "ws"
    shared.mkdir(); ws.mkdir()
    (ws / "STANDING_ORDERS.md").write_text("ny", encoding="utf-8")
    (shared / "STANDING_ORDERS.md").write_text("gammel", encoding="utf-8")
    import core.runtime.workspace_paths as wp
    monkeypatch.setattr(wp, "workspace_dir_or_owner", lambda: ws)
    assert d._dir_for("STANDING_ORDERS.md", shared) == ws
    assert d._dir_for("SOUL.md", shared) == shared


def test_standing_orders_never_falls_back_to_dead_shared_copy(tmp_path, monkeypatch):
    shared, ws = tmp_path / "shared", tmp_path / "ws"
    shared.mkdir(); ws.mkdir()
    (shared / "STANDING_ORDERS.md").write_text("forældet", encoding="utf-8")
    import core.runtime.workspace_paths as wp
    monkeypatch.setattr(wp, "workspace_dir_or_owner", lambda: ws)
    assert d._dir_for("STANDING_ORDERS.md", shared) == ws
