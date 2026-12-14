from __future__ import annotations

import importlib
import sys

import pytest


@pytest.fixture()
def clean_runtime_state(tmp_path, monkeypatch):
    import os

    import core.runtime.config as config
    import core.runtime.db_core as db_core
    import core.runtime.db as db
    import core.runtime.state_store as state_store

    engine_mods = (
        "core.services.contradiction_engine",
        "core.services.emergence",
    )

    def _reload_chain():
        # db_core owns DB_PATH + connect() (after the 2026-05-15 db→db_core split).
        # Reloading only `db` left connect() bound to the REAL ~/.jarvis-v2 DB, so
        # this "isolated" fixture actually read/wrote the shared DB — patterns from
        # earlier tests leaked in (candidate count 3 instead of 1). db_core must be
        # reloaded so DB_PATH recomputes from the current HOME.
        importlib.reload(config)
        importlib.reload(db_core)
        importlib.reload(db)
        importlib.reload(state_store)
        for module_name in engine_mods:
            if module_name in sys.modules:
                importlib.reload(sys.modules[module_name])

    prev_home = os.environ.get("HOME")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("JARVIS_WORKSPACES_DIR", str(tmp_path / "workspaces"))
    _reload_chain()
    db.init_db()
    try:
        yield None
    finally:
        # CRITICAL: reloading db_core rebinds DB_PATH/connect() to tmp. If not
        # undone, the tmp-DB binding leaks into later test files whose modules
        # keep referencing this connect() → "no such table" once tmp_path is gone
        # (this exact leak previously broke test_credit_assignment). Restore the
        # real HOME (fixture teardown runs before monkeypatch reverts env) and
        # reload the chain back onto the real runtime paths.
        if prev_home is not None:
            os.environ["HOME"] = prev_home
        else:
            os.environ.pop("HOME", None)
        _reload_chain()


def test_contradiction_engine_surface_is_side_effect_free(clean_runtime_state):
    from core.services import contradiction_engine as engine

    surface = engine.build_contradiction_engine_surface()

    assert surface["mode"] == "semantic-decision-review-contradictions"
    assert surface["summary"]["finding_count"] == 0
    assert "do_not_auto_mutate_decisions" in surface["allowed_effects"]


def test_emergence_surface_reads_persisted_patterns(clean_runtime_state):
    from core.services import emergence

    emergence._create_or_update_pattern(
        pattern_key="pattern:test",
        title="Test pattern",
        summary="Evidence-backed test pattern.",
        confidence=0.72,
        evidence_count=7,
        competing_explanations=["noise"],
        confounders=["small_sample"],
        status="candidate",
    )

    surface = emergence.build_emergence_surface()

    assert surface["active"] is False
    assert surface["summary"]["candidate"] == 0
    assert surface["summary"]["known_test_fixtures"] == 1
    assert surface["items"][0]["pattern_key"] == "pattern:test"
    assert surface["items"][0]["band"] == "test_fixture"
    assert surface["brewing"] == []
    assert surface["summary"]["current_pattern"] == "No persisted emergence pattern"
    assert "do_not_treat_candidate_as_identity_truth" in surface["allowed_effects"]


def test_jarvis_brain_reflection_surface_has_bounded_preview(monkeypatch):
    from core.services import jarvis_brain_reflection as reflection

    monkeypatch.setattr(reflection, "_was_active_today", lambda: True)
    monkeypatch.setattr(
        reflection,
        "_build_today_chronicle_summary",
        lambda: "One grounded chronicle item.",
    )

    surface = reflection.build_jarvis_brain_reflection_surface()

    assert surface["active"] is True
    assert surface["mode"] == "daily-visible-reflection-slot"
    assert surface["items"][0]["chronicle_summary"] == "One grounded chronicle item."
    assert "do_not_write_memory_without_remember_this" in surface["allowed_effects"]


def test_latent_surfaces_registered_in_signal_surface_router():
    from core.services.signal_surface_router import get_surface_names

    names = set(get_surface_names())

    assert "contradiction_engine" in names
    assert "emergence" in names
    assert "jarvis_brain_reflection" in names
    assert "prospective_memory" not in names  # 2026-09-04: død parallel-implementering fjernet
