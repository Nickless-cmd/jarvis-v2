"""Dedikerede enhedstests for core/services/flade_ui_kill_switch.py (række 85)."""
from __future__ import annotations

import pytest

from core.services import flade_ui_kill_switch as ks


@pytest.mark.parametrize("raw", [None, False, 0, "off", "0", "false", "no", "", " OFF "])
def test_parse_value_inactive(raw):
    assert ks.parse_value(raw) is False
    assert ks.parse_value(raw, strict=True) is False


@pytest.mark.parametrize("raw", [True, 1, "on", "1", "true", "yes", " ON "])
def test_parse_value_active(raw):
    assert ks.parse_value(raw) is True
    assert ks.parse_value(raw, strict=True) is True


@pytest.mark.parametrize("raw", ["garbage", "maaske", 2, -1, ["on"], {"on": True}, 1.5])
def test_parse_value_invalid_is_fail_closed_or_raises_strict(raw):
    assert ks.parse_value(raw) is True
    with pytest.raises(ValueError):
        ks.parse_value(raw, strict=True)


def test_parse_row_handles_missing_valid_and_corrupt_json():
    assert ks.parse_row(None) is False
    assert ks.parse_row(("false",)) is False
    assert ks.parse_row(("true",)) is True
    assert ks.parse_row(("{not-json",)) is True
    with pytest.raises(ValueError):
        ks.parse_row(("{not-json",), strict=True)


def test_is_active_and_strict_roundtrip_in_db(isolated_runtime):
    from core.runtime.db import set_runtime_state_value

    assert ks.is_active() is False
    assert ks.is_active_strict() is False

    set_runtime_state_value(ks.KEY, True)
    assert ks.is_active() is True
    assert ks.is_active_strict() is True

    set_runtime_state_value(ks.KEY, False)
    assert ks.is_active() is False
    assert ks.is_active_strict() is False


def test_is_active_fail_closed_on_db_error(isolated_runtime, monkeypatch):
    monkeypatch.setattr(
        "core.runtime.db_core.connect",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db nede")),
    )
    assert ks.is_active() is True
    with pytest.raises(RuntimeError):
        ks.is_active_strict()
