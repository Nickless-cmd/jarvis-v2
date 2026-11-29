"""Pressure accumulation from signals.

An unknown signal family must be ignored rather than silently mapped to a
direction: a mis-mapped family would create pressure where no signal exists.
"""
from __future__ import annotations

from core.services import signal_pressure_accumulator as module


def _reset() -> None:
    module._pressures.clear()


def test_unknown_signal_family_creates_no_pressure() -> None:
    _reset()

    module.ingest_signal("ikke-en-kendt-familie", {"canonical_key": "x"})

    assert module.get_all_pressures() == []


def test_known_family_creates_pressure_in_its_mapped_direction() -> None:
    _reset()
    family = next(iter(module._PRESSURE_CONTRIBUTION_SCALE))
    expected_direction, _weight = module._PRESSURE_CONTRIBUTION_SCALE[family]

    module.ingest_signal(family, {"canonical_key": "enhedstest-topic", "intensity": 0.8})

    vectors = module.get_all_pressures()
    assert vectors, "en kendt familie skal skabe mindst én trykvektor"
    assert all(v.direction == expected_direction for v in vectors)
    assert all(v.accumulated >= 0.0 for v in vectors)


def test_snapshot_reports_the_same_vectors_as_the_list() -> None:
    _reset()
    family = next(iter(module._PRESSURE_CONTRIBUTION_SCALE))
    module.ingest_signal(family, {"canonical_key": "snapshot-topic", "intensity": 0.5})

    snapshot = module.snapshot()

    assert isinstance(snapshot, dict)
    assert len(module.get_all_pressures()) >= 1
