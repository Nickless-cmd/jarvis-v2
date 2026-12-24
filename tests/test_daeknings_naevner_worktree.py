"""Nævneren i dækningsmålingen: worktree-prober og slettede stier tæller ikke.

Målt 24/12-2026: 7 af 13 målbare targets i 7 d fandtes ikke på disk
(slettede worktree-prober som /home/bs/verify-head*, probe3.py, .write_test),
og ét (/home/bs/tmp_headcheck) var en worktree der stadig findes.
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from core.services import verification_gate_telemetry as vgt


@pytest.fixture(autouse=True)
def _fake_state_store(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    store: dict[str, Any] = {}

    def fake_load(name: str, default: Any) -> Any:
        return store.get(name, default)

    def fake_save(name: str, data: Any) -> None:
        store[name] = data

    monkeypatch.setattr("core.services.verification_gate_telemetry.load_json", fake_load)
    monkeypatch.setattr("core.services.verification_gate_telemetry.save_json", fake_save)
    vgt._reset_outcome_cache()
    import core.runtime.db as _db

    monkeypatch.setattr(
        _db, "connect", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no db"))
    )
    return store


_EXISTING = "core/services/goal_reporter.py"


def _worktree(tmp_path, monkeypatch):
    """En rigtig worktree-form: mappe med `.git` som FIL (gitdir-pointer).

    tmp_path ligger under /tmp, som `_scratch_roots` ellers filtrerer — så
    scratch-rødderne tømmes for at isolere netop worktree-reglen.
    """
    monkeypatch.setattr(vgt, "_scratch_roots", lambda: ())
    wt = tmp_path / "wt-probe"
    wt.mkdir()
    (wt / ".git").write_text("gitdir: /media/projects/jarvis-v2/.git/worktrees/wt-probe\n")
    (wt / "a.py").write_text("x = 1\n")
    return wt


def test_worktree_target_is_not_measurable(tmp_path, monkeypatch) -> None:
    wt = _worktree(tmp_path, monkeypatch)
    assert vgt._measurable_targets([str(wt / "a.py")]) == []
    assert vgt._measurable_targets([str(wt)]) == []


def test_missing_probe_target_is_not_measurable(tmp_path, monkeypatch) -> None:
    gone = "/home/bs/verify-head-does-not-exist/x.py"
    assert not __import__("os").path.exists(gone)
    assert vgt._measurable_targets([str(gone)]) == []


def test_existing_repo_file_is_measurable() -> None:
    assert vgt._measurable_targets([_EXISTING]) == [_EXISTING]


def test_dedup_axis_ignores_worktree_and_missing_targets(tmp_path, monkeypatch) -> None:
    wt = _worktree(tmp_path, monkeypatch)
    vgt.record_surface(
        failed_verify_count=0, unverified_count=1, mutation_count=1,
        verify_count=0, targets=[str(wt / "a.py"), _EXISTING],
    )
    # Worktree-stien er registreret på fladen (registreringen kender ikke
    # worktrees) — den skal filtreres i nævneren, ikke kun ved skrivning.
    assert str(wt / "a.py") in vgt._load()["surfaces"][-1]["targets"]
    from core.services.goal_reporter import measure_dedup_heed_axis

    out = measure_dedup_heed_axis(days=7)
    assert out["measurable"] == 1


def test_record_verify_event_stores_heeded_run_id() -> None:
    vgt.record_surface(
        failed_verify_count=0, unverified_count=1, mutation_count=1,
        verify_count=0, targets=[_EXISTING], run_id="visible-AAA",
    )
    vgt.record_verify_event(
        tool="read_file", status="ok", verify_kind="light",
        target=_EXISTING, run_id="visible-BBB",
    )
    s = vgt._load()["surfaces"][-1]
    assert s["run_id"] == "visible-AAA"
    assert s["heeded_run_id"] == "visible-BBB"
    from core.services.goal_reporter import measure_dedup_heed_axis

    out = measure_dedup_heed_axis(days=7)
    assert out["heeded"] == 1
