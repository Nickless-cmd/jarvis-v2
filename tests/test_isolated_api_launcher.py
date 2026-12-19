"""The standalone live probes must never reach the production database.

``tests/conftest.py`` isolates the pytest suite. The probes that start a real
API have no fixture, so the launcher refuses the production path outright.
Measured 9/12-2026: an E2E run migrated the live database; this is the guard
that makes that impossible for the probe path.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.run_isolated_api import production_db_path, resolve_db_path


def test_default_path_is_a_throwaway_file() -> None:
    path = resolve_db_path(None)

    assert path.is_absolute()
    assert path != production_db_path()
    assert path.name == "jarvis.db"
    assert "jarvis-probe-" in str(path)


def test_production_path_is_refused() -> None:
    with pytest.raises(RuntimeError, match="production database"):
        resolve_db_path(str(production_db_path()))


def test_a_path_inside_the_production_state_dir_is_refused() -> None:
    sibling = production_db_path().parent / "not-the-prod-file.db"

    with pytest.raises(RuntimeError, match="production database"):
        resolve_db_path(str(sibling))


def test_a_relative_path_is_refused() -> None:
    with pytest.raises(RuntimeError, match="absolute"):
        resolve_db_path("tmp/jarvis.db")


def test_an_explicit_temp_path_is_used(tmp_path: Path) -> None:
    target = tmp_path / "probe.db"

    assert resolve_db_path(str(target)) == target.resolve()


def test_a_redirected_home_does_not_turn_the_isolated_database_into_production(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The probe points HOME at its throwaway directory. The guard must still
    find the live database through the account's home, not through HOME."""
    from scripts import run_flade_acceptance as probe

    home = tmp_path / "home"
    database = tmp_path / "db" / "jarvis.db"
    monkeypatch.setenv("HOME", str(home))
    probe._bind_isolated_db(home, database, tmp_path)

    assert resolve_db_path(str(database)) == database.resolve()
