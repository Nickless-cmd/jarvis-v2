"""Narrow formatting repairs for jarvis-ui blocks."""
import json

from core.services.jarvis_ui_format import _normaliser_form, _reparer_json, _ret_laengder


def test_normaliser_form_wraps_json_on_its_own_line():
    assert _normaliser_form('  {"type":"stats"}  ') == '```jarvis-ui\n{"type":"stats"}\n```'
    assert _normaliser_form("   ") == ""


def test_reparer_json_leaves_valid_json_alone():
    valid = '{"type":"stats"}'
    assert _reparer_json(valid) == valid


def test_ret_laengder_pads_missing_comparison_cells():
    from core.services.jarvis_ui_guard import _MANGLER
    data = {"type": "comparison", "columns": ["a", "b", "c"],
            "rows": [{"label": "r", "values": ["1", "2"]}]}
    parsed = json.loads(_ret_laengder(json.dumps(data)))
    assert parsed["rows"][0]["values"] == ["1", "2", _MANGLER]


def test_ret_laengder_truncates_extra_values():
    data = {"type": "comparison", "columns": ["a", "b"],
            "rows": [{"label": "r", "values": ["1", "2", "3"]}]}
    parsed = json.loads(_ret_laengder(json.dumps(data)))
    assert parsed["rows"][0]["values"] == ["1", "2"]


def test_ret_laengder_returns_invalid_json_unchanged():
    assert _ret_laengder("{not json") == "{not json"
    assert _ret_laengder('{"type":"stats"}') == '{"type":"stats"}'
