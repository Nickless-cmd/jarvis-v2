"""Outcome blocks: text sanitizing across boundaries, file anchoring."""
import pytest

from core.services import visible_outcome_blocks as b


def test_sanitize_passes_plain_text_through():
    out = b.sanitize_text_blocks([{"type": "text", "text": "hej"}], run_id="visible-" + "a" * 32)
    assert out[0]["text"] == "hej"


def test_sanitize_keeps_non_text_blocks():
    blocks = [{"type": "image", "url": "x"}]
    assert b.sanitize_text_blocks(blocks, run_id="visible-" + "a" * 32) == blocks


def test_indsat_ved_anker_places_file_after_its_tool():
    blocks = [{"type": "progress", "tool_use_id": "t1"}, {"type": "text", "text": "x"}]
    filer = [{"type": "image", "tool_use_id": "t1"}]
    out = b._indsat_ved_anker(blocks, filer)
    assert out[1]["type"] == "image" and out[2]["type"] == "text"


def test_indsat_ved_anker_appends_orphan_file_last():
    blocks = [{"type": "text", "text": "x"}]
    filer = [{"type": "image", "tool_use_id": "missing"}]
    out = b._indsat_ved_anker(blocks, filer)
    assert out[-1]["type"] == "image"


def test_indsat_ved_anker_no_files_returns_same():
    blocks = [{"type": "text", "text": "x"}]
    assert b._indsat_ved_anker(blocks, []) is blocks


def test_ws_collapses_whitespace():
    assert b._ws("  a \n b  ") == "a b"
