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


def test_dead_shared_standing_orders_copy_does_not_exist():
    """Målt 15/12-2026: shared/STANDING_ORDERS.md var en forældet kopi (4/9,
    3139 B) som prompten aldrig læste — workspacets (14/12, 4162 B) er den
    eneste. En rettelse skrevet i shared/ forsvandt stille. Kopien er slettet;
    testen fejler hvis den genopstår."""
    from pathlib import Path
    shared = Path.home() / ".jarvis-v2" / "shared" / "STANDING_ORDERS.md"
    assert not shared.exists(), (
        "shared/STANDING_ORDERS.md er genopstået — den læses ikke af prompten. "
        "Ret workspacets kopi i stedet: ~/.jarvis-v2/workspaces/bjorn/STANDING_ORDERS.md"
    )
